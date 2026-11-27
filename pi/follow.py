"""One smooth motion for hand control: the PC names a target and the Pi makes a single continuous glide to it,
in the servo board's smallest steps, 50 times a second.

The PC repeats the target while it wants the glide to carry on. If it goes quiet, the glide slows to a stop.
Stop, a routine or a slider takes over at once. Every pulse is kept inside the joint limits.
"""
import math
import threading
import time

from arm import DEFAULT_PULSE_RANGE, JOINTS, PULSE_RANGE, check_angle

TICK = 0.02              # the servos listen 50 times a second
GLIDE_JOINTS = {"base": (70.0, 60.0)}   # fastest (degrees a second), hardest push (degrees a second, each second)
SILENCE = 0.6            # with no message for this long, it slows to a stop
REST_SECONDS = 60        # it relaxes this long after the last message


def _range(joint):
    low, high = PULSE_RANGE.get(joint, DEFAULT_PULSE_RANGE)
    return low, (high - low) / 180


def glide_time(joint, degrees):
    top, push = GLIDE_JOINTS[joint]
    return max(1.875 * degrees / top, math.sqrt(5.7735 * degrees / push), 0.4)


class Glide:
    """A path from here to the target that starts at the present speed and ends at rest, with no sudden change."""

    def __init__(self, target, here, speed, push, seconds, now):
        self.target, self.start, self.seconds, self.seen, self.pulse = target, now, seconds, now, None
        h, t = target - here, seconds
        self.c = (here, speed, push / 2,
                  (20 * h - 12 * speed * t - 3 * push * t * t) / (2 * t ** 3),
                  (-30 * h + 16 * speed * t + 3 * push * t * t) / (2 * t ** 4),
                  (12 * h - 6 * speed * t - push * t * t) / (2 * t ** 5))

    def at(self, now):
        """(angle, speed, push, finished)"""
        t = now - self.start
        if t >= self.seconds:
            return self.target, 0.0, 0.0, True
        c = self.c
        return (c[0] + t * (c[1] + t * (c[2] + t * (c[3] + t * (c[4] + t * c[5])))),
                c[1] + t * (2 * c[2] + t * (3 * c[3] + t * (4 * c[4] + t * 5 * c[5]))),
                2 * c[2] + t * (6 * c[3] + t * (12 * c[4] + t * 20 * c[5])), False)


class Follower:
    def __init__(self, jarvis, busy, hold_seconds):
        self.jarvis = jarvis
        self.busy = busy
        self.hold_seconds = hold_seconds
        self.glides = {}         # joint: Glide
        self.thread = None

    def glide(self, joint, angle):
        """Start, carry on or redirect a glide. Returns where the joint is now."""
        if joint not in GLIDE_JOINTS:
            raise ValueError("That joint can't glide.")
        if type(angle) not in (int, float) or not math.isfinite(angle):
            raise ValueError("Choose an angle.")
        check_angle(joint, angle)
        jarvis = self.jarvis
        with jarvis.lock:
            if jarvis.running:
                raise self.busy(f"Jarvis is running {jarvis.running}. Wait for it, or press Stop.")
            known = jarvis.last_angles.get(joint)
            if known is None:
                jarvis._move(joint, round(angle))            # where it is isn't known, so this first move can jump
            elif jarvis.arm is None or joint not in jarvis.arm.pulse_now:
                jarvis._move(joint, known)                   # it was relaxed: take hold where it was left
            now = time.monotonic()
            jarvis.held[joint] = now + REST_SECONDS - self.hold_seconds
            low, per_degree = _range(joint)
            pulse = jarvis.arm.pulse_now[joint]
            here = (pulse - low) / per_degree
            old = self.glides.get(joint)
            if old and old.pulse == pulse and old.target == angle:
                old.seen = now
                return here
            if not old and abs(angle - here) < 0.05:
                return here
            speed = push = 0.0
            if old and old.pulse == pulse:
                _, speed, push, _ = old.at(now)
            self._start(joint, angle, here, speed, push, glide_time(joint, abs(angle - here)) + abs(speed) / GLIDE_JOINTS[joint][1], now, pulse)
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()
            return here

    def _start(self, joint, target, here, speed, push, seconds, now, pulse):
        glide = Glide(target, here, speed, push, seconds, now)
        glide.pulse = pulse
        self.glides[joint] = glide

    def _run(self):
        due = time.monotonic()
        while True:
            due = max(due + TICK, time.monotonic())          # after a pause, don't rush to catch up
            time.sleep(max(0.0, due - time.monotonic()))
            with self.jarvis.lock:
                for joint in list(self.glides):
                    if not self._step(joint, time.monotonic()):
                        self.glides.pop(joint, None)
                if not self.glides:
                    self.thread = None
                    return

    def _step(self, joint, now):
        """One small step. Returns False when this joint has finished or something else took over."""
        jarvis, arm, glide = self.jarvis, self.jarvis.arm, self.glides[joint]
        if jarvis.running or arm is None or arm.pulse_now.get(joint) != glide.pulse:
            return False
        here, speed, push, finished = glide.at(now)
        _, low_limit, high_limit = JOINTS[joint]
        here = min(high_limit, max(low_limit, here))
        low, per_degree = _range(joint)
        new = low + here * per_degree
        try:
            if int(new * 4096 / 20000) != int(glide.pulse * 4096 / 20000):
                jarvis._with_arm(lambda a: a._write_pulse(joint, new))
        except Exception:                                    # the board can't be reached: give up quietly
            return False
        arm.pulse_now[joint] = glide.pulse = new
        jarvis.last_angles[joint] = round(here)
        if finished:
            return False
        if now - glide.seen > SILENCE:                       # the PC went quiet: one gentle slow-down
            stop = min(high_limit, max(low_limit, here + speed * 0.25))
            if abs(speed) < 1:
                return False
            self._start(joint, stop, here, speed, push, 0.5, now, new)
            self.glides[joint].seen = float("inf")
        return True
