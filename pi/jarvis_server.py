"""Jarvis: a small web server on the Pi with buttons, sliders and a chat that can move the arm.

Starting this server never moves the arm. Only a button, slider, chat request or Stop touches the servos.
Uses Python's standard library, smbus2 through arm.py, and the anthropic library for chat.
"""
import hmac
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import ball
import jarvis_chat
import jarvis_data
import poses
from arm import Arm, JOINTS, check_angle
from camera import CameraError, camera
from follow import Follower
from moves import DELAYS, MOVES

HOST = os.environ.get("JARVIS_HOST", "0.0.0.0")
PORT = int(os.environ.get("JARVIS_PORT", "8000"))
PAGE = Path(__file__).with_name("jarvis.html")
# The page can also be opened at this private Tailscale address (secure, so the microphone works).
TAILSCALE_HOST = os.environ.get("JARVIS_TS_HOST", "the-coolest-raspberry-pi.taile11589.ts.net")

DEFAULT_DELAY = 1.0
HOLD_SECONDS = 10         # a slider or chat position relaxes after this long, so servos don't strain
# The shoulder and elbow stay powered after a move (only Stop relaxes them). Relaxing them lets the
# arm sag and makes the Pi forget where they are, so their next move would jump instead of gliding.
KEEP_POWERED = {"shoulder", "elbow", "platform"}   # the platform holds its height (user, 2026-11-14)
TESTED_JOINTS = {"claw", "base", "shoulder", "elbow"}   # the page locks any others until unlocked
MAX_BODY_BYTES = 8192

class Busy(Exception):
    pass


class HardwareError(Exception):
    pass


class Jarvis:
    def __init__(self):
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.arm = None
        self.worker = None
        self.running = None
        self.step = None
        self.last_angles = {}
        self.held = {}
        self.error = None

    def _with_arm(self, action):
        """Run a hardware action. The board is only touched once a command needs it."""
        try:
            if self.arm is None:
                self.arm = Arm()
            action(self.arm)
            self.error = None
        except OSError as problem:
            self.arm = None
            self.error = "Jarvis can't reach the servo board."
            raise HardwareError(self.error) from problem

    def _move(self, joint, angle):
        self._with_arm(lambda arm: arm.move(joint, angle))
        self.last_angles[joint] = angle

    def _release(self, joint):
        self._with_arm(lambda arm: arm.release(joint))
        self.held.pop(joint, None)

    def glide_together(self, targets, should_stop=lambda: False, step=5, pause=0.0):
        """Move several joints to their angles a few degrees at a time, taking turns, so they travel
        together along the taught path instead of one after the other. Each joint holds until Stop.
        Returns False if should_stop() became true partway."""
        position = {j: self.state_angles().get(j) for j in targets}
        while True:
            if should_stop():
                return False
            moved = False
            for joint, target in targets.items():
                now = position[joint]
                if now == target:
                    continue
                if now is None or joint == "claw" or abs(target - now) <= step:   # the claw goes in one fast move
                    nxt = target
                else:
                    nxt = now + (step if target > now else -step)
                self.set_joint(joint, nxt, keep=True)
                position[joint] = nxt
                moved = True
            if not moved:
                return True
            if pause:
                time.sleep(pause)    # a short rest between steps makes the whole move gentler

    def state_angles(self):
        with self.lock:
            return dict(self.last_angles)

    def state(self):
        with self.lock:
            return {
                "running": self.running,
                "step": self.step,
                "error": self.error,
                "chat_ready": jarvis_chat.chat_ready(),
                "voice_ready": jarvis_chat.voice_ready(),
                "hold_seconds": HOLD_SECONDS,
                "poses": poses.load(),
                "reach_examples": [{"shoulder": e["shoulder"], "elbow": e["elbow"]} for e in poses.reach_examples()],
                "ball_spots": ball.spots(),
                "moves": list(MOVES),
                "joints": [
                    {
                        "name": name,
                        "channel": channel,
                        "low": low,
                        "high": high,
                        "tested": name in TESTED_JOINTS,
                        "last_angle": self.last_angles.get(name),
                        "held": name in self.held,
                        "keep_powered": name in KEEP_POWERED,
                    }
                    for name, (channel, low, high) in JOINTS.items()
                ],
            }

    def start_move(self, name):
        if name not in MOVES:
            raise ValueError(f"There's no move called '{name}'.")
        for joint, angle in MOVES[name]:
            check_angle(joint, angle)
        with self.lock:
            if self.running:
                raise Busy(f"Jarvis is already running {self.running}.")
            self.stop_event.clear()
            self.running = name
            self.step = None
            self.worker = threading.Thread(target=self._run_move, args=(name,), daemon=True)
            self.worker.start()

    def _run_move(self, name):
        delay = DELAYS.get(name, DEFAULT_DELAY)
        used = set()
        try:
            for joint, angle in MOVES[name]:
                if self.stop_event.is_set():
                    break
                with self.lock:
                    self._move(joint, angle)
                    self.step = f"{joint} {angle}"
                    used.add(joint)
                if self.stop_event.wait(delay):
                    break
        except HardwareError:
            pass
        finally:
            with self.lock:
                try:
                    for joint in used:
                        if joint in KEEP_POWERED:
                            self.held[joint] = time.monotonic()
                        else:
                            self._release(joint)
                except HardwareError:
                    pass
                self.running = None
                self.step = None

    def set_joint(self, joint, angle, keep=False):
        """keep=True holds the joint until Stop (used while picking something up)."""
        check_angle(joint, angle)
        with self.lock:
            if self.running:
                raise Busy(f"Jarvis is running {self.running}. Wait for it, or press Stop.")
            self._move(joint, angle)
            self.held[joint] = float("inf") if keep else time.monotonic()

    def stop(self):
        """Cancel any move and relax every joint."""
        self.stop_event.set()
        worker = self.worker
        if worker and worker.is_alive():
            worker.join(timeout=2)
        with self.lock:
            if self.arm is None:
                return
            for joint in JOINTS:
                self._release(joint)

    def find_ball(self, lift=True):
        """Lift the claw out of the way (if asked), photograph, and find the green ball.
        Returns (where, estimate); either can be None."""
        if lift:
            self.glide_together({"shoulder": 0})
            time.sleep(0.8)          # let the arm stop shaking before the photo
        where = ball.find(camera.snapshot(newer_than=time.monotonic()))
        guess = None
        if where and ball.spots():
            guess = ball.estimate(where)
        return where, guess

    # Auto-aim: the camera watches the pink sticker on the claw tip and the green ball, and the arm
    # nudges the base and elbow until they meet. It learns which way each joint moves the sticker
    # with two small test nudges, so it still works after the camera is moved.
    AIM_SHOULDER = 40         # aiming height: the claw is above the ball, out of its way
    GRAB_SHOULDER = 58        # the claw down at the book (grabs on 2026-11-11 reached the ball here)
    AIM_CLOSE_ENOUGH = 0.025  # sticker within this much of the ball (fraction of the photo) is lined up
    START = {"base": 120, "elbow": 70}   # used when the Pi doesn't know where the arm is

    WIGGLE_CLAW = 110         # partly closed: enough movement for the camera to spot, without grabbing

    def _photo(self):
        time.sleep(0.5)           # let the arm stop shaking before the photo
        return camera.snapshot(newer_than=time.monotonic())

    def _look(self):
        return ball.find_both(self._photo())

    def _claw(self):
        """Where the claw tip is in the photo: the pink sticker if there is one, otherwise wiggle
        the claw and find what changed between a photo before and after."""
        before = self._photo()
        _, sticker = ball.find_both(before)
        if sticker:
            return sticker
        self.set_joint("claw", self.WIGGLE_CLAW, keep=True)
        during = self._photo()
        self.set_joint("claw", self._open_claw, keep=True)
        return ball.find_change(before, during, self._photo())

    def _nudge(self, targets, should_stop):
        clamped = {j: self._clamp(j, a) for j, a in targets.items()}
        if not self.glide_together(clamped, should_stop):
            raise ValueError("Stopped partway.")
        return clamped

    @staticmethod
    def _clamp(joint, angle):
        _, low, high = JOINTS[joint]
        return int(max(low, min(high, round(angle))))

    def _aim(self, target, rounds, biggest_step, should_stop, notes):
        """Nudge base and elbow until the sticker sits on target. Returns True when lined up."""
        import numpy as np
        angles = self.state_angles()
        pos = np.array([angles["base"], angles["elbow"]], dtype=float)
        sticker = self._claw()
        if not sticker:
            notes.append("lost sight of the claw")
            return False
        if self._jacobian is None:
            # Two test nudges: how far does the sticker move in the photo per degree of each joint?
            columns = []
            for i, joint in enumerate(("base", "elbow")):
                step = 10 if pos[i] + 10 <= JOINTS[joint][2] else -10
                moved = pos.copy()
                moved[i] += step
                self._nudge({joint: moved[i]}, should_stop)
                after = self._claw()
                if not after:
                    raise ValueError(f"The camera lost the claw when the {joint} moved. "
                                     "Check the camera can see the whole arm.")
                columns.append([(after["x"] - sticker["x"]) / step, (after["y"] - sticker["y"]) / step])
                pos, sticker = moved, after
            self._jacobian = np.array(columns).T
            if abs(np.linalg.det(self._jacobian)) < 1e-6:
                self._jacobian = None
                raise ValueError("The claw barely moved in the photo during the test nudges, "
                                 "so Jarvis can't tell which way to aim. Can the camera see the claw?")
        for _ in range(rounds):
            miss = np.array([target["x"] - sticker["x"], target["y"] - sticker["y"]])
            if np.hypot(*miss) <= self.AIM_CLOSE_ENOUGH:
                return True
            change = np.clip(np.linalg.solve(self._jacobian, miss), -biggest_step, biggest_step)
            new = self._nudge({"base": pos[0] + change[0], "elbow": pos[1] + change[1]}, should_stop)
            actual = np.array([new["base"], new["elbow"]], dtype=float) - pos
            pos = actual + pos
            before = np.array([sticker["x"], sticker["y"]])
            sticker = self._claw()
            if not sticker:
                notes.append("lost sight of the claw")
                return False
            if actual.any():
                # Learn from what really happened (the arm doesn't move the sticker in straight lines).
                seen = np.array([sticker["x"], sticker["y"]]) - before
                self._jacobian += np.outer(seen - self._jacobian @ actual, actual) / (actual @ actual)
            elif np.hypot(*miss) > self.AIM_CLOSE_ENOUGH:
                notes.append("the base or elbow reached its limit")
                return False
        miss = np.hypot(target["x"] - sticker["x"], target["y"] - sticker["y"])
        return miss <= self.AIM_CLOSE_ENOUGH * 1.5

    def auto_grab(self, should_stop=lambda: False):
        """Pick up the green ball by watching the claw sticker and the ball in the live camera."""
        taught = poses.load()
        open_ = taught.get("claw_open", {"claw": 180})
        closed = taught.get("claw_closed", {"claw": 0})
        notes = []
        self._jacobian = None
        self._open_claw = open_.get("claw", 180)
        angles = self.state_angles()
        start = {j: angles.get(j) if angles.get(j) is not None else a for j, a in self.START.items()}
        for target in ({"shoulder": 0}, open_, start):
            self._nudge(target, should_stop)
        where, _ = self._look()
        if not where:
            raise ValueError("I can't see the green ball in the camera.")
        self._nudge({"shoulder": self.AIM_SHOULDER}, should_stop)
        lined_up = self._aim(where, 10, 25, should_stop, notes)
        # Go down to the book, then fine-tune with small steps (going down shifts the claw a little).
        self._nudge({"shoulder": self.GRAB_SHOULDER}, should_stop)
        if lined_up:
            lined_up = self._aim(where, 4, 6, should_stop, notes) or lined_up
        if not lined_up and not notes:
            notes.append("it couldn't line up exactly")
        self._nudge(closed, should_stop)
        time.sleep(5)             # user: close, then wait 5 seconds for a good grip before lifting
        self._nudge({"shoulder": 0}, should_stop)
        angles = self.state_angles()
        left, _ = self._look()
        result = (f"Grabbed at base {angles['base']}, shoulder {self.GRAB_SHOULDER}, elbow {angles['elbow']}, then lifted. ")
        if left and abs(left["x"] - where["x"]) < 0.05 and abs(left["y"] - where["y"]) < 0.05:
            result += "But the ball still looks like it's on the table, so it probably missed."
        else:
            result += "The ball isn't on the table where it was, so it's probably in the claw."
        if notes:
            result += " Note: " + "; ".join(notes) + "."
        return result

    def grab_ball(self, should_stop=lambda: False):
        """Pick up the green ball with auto-aim (it finds the claw by a pink sticker, or by
        wiggling it). Returns a short description of what happened."""
        return self.auto_grab(should_stop)

    def grab_ball_from_spots(self, should_stop=lambda: False):
        """The older way: aim from taught ball spots (only right if the camera hasn't moved)."""
        where, guess = self.find_ball()
        if not where:
            raise ValueError("I can't see the green ball in the camera photo.")
        if not guess:
            raise ValueError("No ball spots taught yet. Line the claw up over the ball and press Save ball spot.")
        taught = poses.load()
        open_ = taught.get("claw_open", {"claw": 180})
        closed = taught.get("claw_closed", {"claw": 0})
        steps = [open_, {"base": guess["base"]}, {"elbow": guess["elbow"]}, {"shoulder": guess["shoulder"]}, closed, {"shoulder": 0}]
        for target in steps:
            if not self.glide_together(target, should_stop):
                raise ValueError("Stopped partway.")
            if target is closed:
                time.sleep(5)        # user: close, then wait 5 seconds for a good grip before lifting
        return (f"Found the ball at {round(where['x'] * 100)}% across and {round(where['y'] * 100)}% down the photo. "
                f"Grabbed at base {guess['base']}, shoulder {guess['shoulder']}, elbow {guess['elbow']}, then lifted.")

    # Where the arm carries the ball while teaching itself: each base angle at a near and a far reach.
    # The reaches match grabs that worked (shoulder 45 / elbow 58 on the book), so the ball stays
    # at about grabbing height without pressing into the table.
    TEACH_BASES = (110, 135, 158, 178)
    TEACH_REACHES = ({"shoulder": 40, "elbow": 58}, {"shoulder": 55, "elbow": 58})   # user: lower than 30/45

    def teach_ball_spots(self, should_stop=lambda: False):
        """The ball is in the claw. Carry it to several places, photograph it at each, and save each
        as a ball spot. Returns (saved, skipped). The claw keeps holding the ball at the end."""
        closed = poses.load().get("claw_closed", {"claw": 0})
        if not self.glide_together(closed, should_stop):
            raise ValueError("Stopped before starting.")
        saved = skipped = 0
        for base in self.TEACH_BASES:
            for reach in self.TEACH_REACHES:
                for target in ({"shoulder": 0}, {"base": base}, {"elbow": reach["elbow"]}, {"shoulder": reach["shoulder"]}):
                    if not self.glide_together(target, should_stop):
                        raise ValueError(f"Stopped partway. {saved} spots were saved.")
                time.sleep(0.8)      # let the arm stop shaking before the photo
                where = ball.find(camera.snapshot(newer_than=time.monotonic()))
                if where:
                    ball.add_spot(where, {"base": base, **reach})
                    saved += 1
                else:
                    skipped += 1     # the camera couldn't see the ball from here
        self.glide_together({"shoulder": 0}, should_stop)
        return saved, skipped

    def relax_expired_holds(self):
        with self.lock:
            now = time.monotonic()
            for joint, since in list(self.held.items()):
                if joint not in KEEP_POWERED and now - since >= HOLD_SECONDS:
                    try:
                        self._release(joint)
                    except HardwareError:
                        self.held.pop(joint, None)


jarvis = Jarvis()
follower = Follower(jarvis, Busy, HOLD_SECONDS)
store = jarvis_data.Store()
chat = jarvis_chat.Chat(jarvis, (Busy, HardwareError, CameraError), store, camera)


class Handler(BaseHTTPRequestHandler):
    server_version = "Jarvis"

    def log_message(self, format, *args):
        pass

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data):
        self._send(status, json.dumps(data).encode(), "application/json")

    def do_GET(self):
        if self.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._json(200, jarvis.state())
        elif self.path == "/api/assistant":
            self._json(200, store.snapshot())
        elif self.path == "/api/chat/history":
            self._json(200, {"messages": chat.history()})
        elif urlsplit(self.path).path == "/api/camera.mjpg":
            self._stream_camera()
        elif urlsplit(self.path).path == "/api/ball/last.jpg":
            photo = ball.last_photo()
            if photo:
                self._send(200, photo, "image/jpeg")
            else:
                self._json(404, {"error": "No ball photo yet."})
        else:
            self._json(404, {"error": "Not found."})

    def _stream_camera(self):
        """Send live webcam video as a stream of JPEG pictures, until the page stops watching."""
        frames = camera.frames()
        try:
            first = next(frames)
        except CameraError as problem:
            frames.close()
            self._json(503, {"error": str(problem)})
            return
        try:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace;boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            frame = first
            while True:
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n")
                frame = next(frames)
        except (BrokenPipeError, ConnectionResetError, CameraError):
            pass   # the page closed the view, or the webcam stopped
        finally:
            frames.close()

    def _from_this_page(self):
        """Stop other websites open in the same browser from sending arm commands."""
        if self.headers.get_content_type() != "application/json":
            return False
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        origin_host = urlsplit(origin).hostname
        return urlsplit(origin).netloc == self.headers.get("Host") or origin_host == TAILSCALE_HOST

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY_BYTES:
            raise ValueError("That request is too big.")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            raise ValueError("That request wasn't valid.") from None
        if not isinstance(data, dict):
            raise ValueError("That request wasn't valid.")
        return data

    def do_POST(self):
        if not self._from_this_page():
            self._json(403, {"error": "Commands must come from the Jarvis page."})
            return
        try:
            data = self._read_json()
            if self.path == "/api/chat":
                text = data.get("message")
                if not isinstance(text, str):
                    raise ValueError("Type a message first.")
                reply, actions, fresh = chat.send(text)
                self._json(200, {"reply": reply, "actions": actions, "fresh_start": fresh, "queued": chat.has_queued()})
            elif self.path == "/api/chat/go":
                chat.go()
                self._json(200, {"ok": True})
            elif self.path == "/api/chat/reset":
                chat.reset()
                self._json(200, {"ok": True})
            elif self.path == "/api/speak":
                text = data.get("text")
                if not isinstance(text, str):
                    raise ValueError("Nothing to say.")
                self._send(200, jarvis_chat.speak(text), "audio/mpeg")
            elif self.path == "/api/move":
                name = data.get("move")
                if not isinstance(name, str):
                    raise ValueError("Choose a move.")
                jarvis.start_move(name)
                self._json(200, jarvis.state())
            elif self.path == "/api/joint":
                joint, angle = data.get("joint"), data.get("angle")
                if type(angle) is not int or not isinstance(joint, str):
                    raise ValueError("Choose a joint and a whole-number angle.")
                jarvis.set_joint(joint, angle)
                self._json(200, jarvis.state())
            elif self.path == "/api/glide":
                joint, angle = data.get("joint"), data.get("angle")
                if not isinstance(joint, str):
                    raise ValueError("Choose a joint.")
                self._json(200, {"at": round(follower.glide(joint, angle), 1)})
            elif self.path == "/api/pose/save":
                name = data.get("name")
                if not isinstance(name, str):
                    raise ValueError("Choose a position to save.")
                photo = None
                if name == "look":
                    try:
                        photo = camera.snapshot()   # a reference picture with the object on its spot
                    except CameraError:
                        photo = None
                poses.save(name, dict(jarvis.last_angles), photo)
                self._json(200, jarvis.state())
            elif self.path == "/api/reach/add":
                # The arm is down at the object. Remember this reach, lift to Look, and photograph the object
                # from there, so Jarvis can later compare a new photo with it.
                look = poses.load().get("look")
                if not look:
                    raise ValueError("Save the Look position first.")
                angles = jarvis.state_angles()
                shoulder, elbow = angles.get("shoulder"), angles.get("elbow")
                if shoulder is None or elbow is None:
                    raise ValueError("Move the shoulder and elbow with their sliders first.")
                chat.stopped.clear()
                if not jarvis.glide_together(look, chat.stopped.is_set):
                    raise ValueError("Stopped before the photo was taken.")
                time.sleep(0.5)
                photo = camera.snapshot(newer_than=time.monotonic())
                poses.add_reach_example(shoulder, elbow, photo)
                self._json(200, jarvis.state())
            elif self.path == "/api/reach/clear":
                poses.clear_reach_examples()
                self._json(200, jarvis.state())
            elif self.path == "/api/ball/find":
                # Only photographs; the arm doesn't move.
                where, sticker = ball.find_both(camera.snapshot(newer_than=time.monotonic()))
                guess = ball.estimate(where) if where and ball.spots() else None
                self._json(200, {"where": where, "sticker": sticker, "guess": guess})
            elif self.path == "/api/ball/spot/add":
                # The claw is lined up over the ball. Remember the angles, lift the shoulder so the
                # camera can see the ball, then find it in the photo.
                angles = jarvis.state_angles()
                for joint in ball.SPOT_JOINTS:
                    if angles.get(joint) is None:
                        raise ValueError(f"Move the {joint} with its slider first, so Jarvis knows where it is.")
                where, _ = jarvis.find_ball(lift=True)
                if not where:
                    raise ValueError("The arm lifted, but the camera can't see the green ball, so nothing was saved.")
                ball.add_spot(where, angles)
                self._json(200, dict(jarvis.state(), where=where))
            elif self.path == "/api/ball/teach":
                chat.stopped.clear()
                saved, skipped = jarvis.teach_ball_spots(chat.stopped.is_set)
                done = f"Taught itself {saved} spots." + (f" The camera couldn't see the ball at {skipped} places." if skipped else "")
                if saved < 3:
                    done += " It needs at least 3, so check the camera can see the arm's reach."
                self._json(200, dict(jarvis.state(), done=done + " The claw is still holding the ball: press Open or take it out."))
            elif self.path == "/api/ball/spot/clear":
                ball.clear_spots()
                self._json(200, jarvis.state())
            elif self.path == "/api/ball/grab":
                chat.stopped.clear()
                done = jarvis.grab_ball(chat.stopped.is_set)
                self._json(200, dict(jarvis.state(), done=done))
            elif self.path == "/api/stop":
                chat.cancel_queued()
                jarvis.stop()
                self._json(200, jarvis.state())
            elif self.path in ("/api/tasks/toggle", "/api/tasks/remove", "/api/reminders/remove"):
                item = data.get("id")
                if not isinstance(item, str):
                    raise ValueError("Choose an item.")
                if self.path == "/api/tasks/toggle":
                    store.set_task_done(item, bool(data.get("done")))
                elif self.path == "/api/tasks/remove":
                    store.remove_task(item)
                else:
                    store.remove_reminder(item)
                self._json(200, store.snapshot())
            else:
                self._json(404, {"error": "Not found."})
        except ValueError as problem:
            self._json(400, {"error": str(problem)})
        except (Busy, jarvis_chat.ChatBusy) as problem:
            self._json(409, {"error": str(problem)})
        except (HardwareError, CameraError, jarvis_chat.ChatUnavailable) as problem:
            self._json(503, {"error": str(problem)})


REMOTE_PORT = int(os.environ.get("JARVIS_REMOTE_PORT", "8001"))
MIN_TOKEN_LENGTH = 20


class RemoteHandler(Handler):
    """Arm commands for claude.ai Jarvis, sent through Composio and Tailscale Funnel.

    It only listens inside the Pi (127.0.0.1), so only Tailscale can pass requests to it,
    and every request needs the secret code. Chat and voice aren't offered here.
    """

    def _token_ok(self):
        expected = os.environ.get("JARVIS_REMOTE_TOKEN", "")
        given = self.headers.get("X-Jarvis-Token", "")
        if len(expected) >= MIN_TOKEN_LENGTH and hmac.compare_digest(given.encode(), expected.encode()):
            return True
        time.sleep(1)   # slow down anyone guessing codes
        self._json(401, {"error": "Wrong or missing secret code."})
        return False

    def do_GET(self):
        if not self._token_ok():
            return
        if self.path == "/remote/state":
            self._json(200, jarvis.state())
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self):
        if not self._token_ok():
            return
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "Send JSON."})
            return
        try:
            data = self._read_json()
            if self.path == "/remote/move":
                name = data.get("move")
                if not isinstance(name, str):
                    raise ValueError("Choose a move.")
                jarvis.start_move(name)
            elif self.path == "/remote/joint":
                joint, angle = data.get("joint"), data.get("angle")
                if type(angle) is not int or not isinstance(joint, str):
                    raise ValueError("Choose a joint and a whole-number angle.")
                if joint not in TESTED_JOINTS:
                    raise ValueError(f"{joint} can't be moved remotely until it's tested.")
                jarvis.set_joint(joint, angle)
            elif self.path == "/remote/stop":
                chat.cancel_queued()
                jarvis.stop()
            else:
                self._json(404, {"error": "Not found."})
                return
            self._json(200, jarvis.state())
        except ValueError as problem:
            self._json(400, {"error": str(problem)})
        except Busy as problem:
            self._json(409, {"error": str(problem)})
        except HardwareError as problem:
            self._json(503, {"error": str(problem)})


def start_remote_server():
    token = os.environ.get("JARVIS_REMOTE_TOKEN", "")
    if len(token) < MIN_TOKEN_LENGTH:
        print("Remote entrance is off (no secret code set)")
        return
    remote = ThreadingHTTPServer(("127.0.0.1", REMOTE_PORT), RemoteHandler)
    remote.daemon_threads = True
    threading.Thread(target=remote.serve_forever, daemon=True).start()
    print(f"Remote entrance is listening inside the Pi on port {REMOTE_PORT}")


def watch_holds():
    while True:
        time.sleep(0.5)
        jarvis.relax_expired_holds()


def shut_down(signum, frame):
    try:
        jarvis.stop()
    except HardwareError:
        pass
    sys.exit(0)


def main():
    signal.signal(signal.SIGTERM, shut_down)
    threading.Thread(target=watch_holds, daemon=True).start()
    start_remote_server()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    print(f"Jarvis is listening on port {PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
