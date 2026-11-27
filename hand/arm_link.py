"""Passes hand-control angles to Jarvis. Nothing is sent until the user presses Start arm."""
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# Only these joints can be moved by hand.
# The limits match pi/arm.py. The elbow's 50-130 is what the user asked for after refitting it (2026-11-24).
ALLOWED = {"claw": (0, 180), "base": (0, 180), "shoulder": (0, 60), "elbow": (50, 130), "platform": (5, 165)}

GLIDE = {"base"}         # the Pi glides these to their target itself, and targets may have tenths of a degree
BEAT_SECONDS = 5.0      # the page must keep checking in, or the link switches itself off (a paused page sends nothing anyway)
PATIENCE = 5.0          # a Wi-Fi hiccup shorter than this only skips messages; longer switches the link off
MIN_GAP_SECONDS = 0.02   # at most about 30 tiny steps a second, so it moves smoothly


class LinkError(Exception):
    pass


def jarvis_url():
    """Jarvis's address. JARVIS_URL is set on the Pi itself; JARVIS_TEST_URL is for testing with a pretend Jarvis."""
    given = os.environ.get("JARVIS_TEST_URL") or os.environ.get("JARVIS_URL")
    if given:
        return given
    with open(os.path.join(HERE, "..", "pi_address.txt"), encoding="utf-8-sig") as f:
        address = f.read().strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", address):
        raise LinkError("pi_address.txt doesn't hold a plain address.")
    return f"http://{address}:8000"


class Link:
    def __init__(self):
        self.lock = threading.Lock()        # guards token and the times
        self.sending = threading.Lock()     # one command at a time
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.token = None
        self.seen = 0.0
        self.last_send = 0.0
        self.failing_since = None           # when the present run of hiccups began

    def _ask(self, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        request = urllib.request.Request(jarvis_url() + path, body, {"Content-Type": "application/json"})
        try:
            with self.opener.open(request, timeout=1 if data is not None else 3) as reply:
                return json.loads(reply.read())
        except urllib.error.HTTPError as problem:
            try:
                text = json.loads(problem.read()).get("error")
            except (ValueError, AttributeError, OSError):
                text = None
            error = LinkError(text or f"Jarvis said no ({problem.code}).")
            error.code = problem.code
            raise error from None
        except (OSError, ValueError):
            error = LinkError("Jarvis isn't answering. Is the Pi on?")
            error.hiccup = True
            raise error from None

    def _check(self, token):
        with self.lock:
            good = (self.token and isinstance(token, str) and hmac.compare_digest(self.token.encode(), token.encode()))
            if good and time.monotonic() - self.seen > BEAT_SECONDS:
                self.token = None
                raise LinkError("The page paused, so the arm switched off. Press Start arm.")
            if not good:
                raise LinkError("The arm is off. Press Start arm.")

    def start(self):
        state = self._ask("/api/state")
        if state.get("running"):
            raise LinkError("Jarvis is already doing a move. Wait for it to finish.")
        angles = {j["name"]: j.get("last_angle") for j in state.get("joints", []) if j.get("name") in ALLOWED}
        with self.lock:
            self.token = secrets.token_urlsafe(24)
            self.seen = time.monotonic()
            self.failing_since = None
            # A joint that Jarvis knows is outside our range stays off, so it isn't dragged back into it.
            joints = [j for j, (low, high) in ALLOWED.items() if angles.get(j) is None or low <= angles[j] <= high]
            return {"token": self.token, "joints": joints, "angles": angles}

    def beat(self, token):
        self._check(token)
        with self.lock:
            self.seen = time.monotonic()

    def send(self, token, joint, angle):
        self._check(token)
        if not isinstance(joint, str) or joint not in ALLOWED:
            raise LinkError(f"The {joint} is locked for hand control.")
        low, high = ALLOWED[joint]
        if type(angle) not in ((int, float) if joint in GLIDE else (int,)) or not low <= angle <= high:
            raise LinkError(f"That angle isn't allowed for the {joint}.")
        if not self.sending.acquire(blocking=False):
            return False                                  # still sending the last one: skip this one
        try:
            if time.monotonic() - self.last_send < MIN_GAP_SECONDS:
                return False
            self._check(token)                            # Stop may have been pressed meanwhile
            self.last_send = time.monotonic()
            self._pass_on(joint, angle)
            self.failing_since = None
            return True
        except LinkError as problem:
            if getattr(problem, "hiccup", False):
                self.failing_since = self.failing_since or time.monotonic()
                if time.monotonic() - self.failing_since < PATIENCE:
                    return False                              # the page sends the newest angle again by itself
            self.stop()
            raise
        finally:
            self.sending.release()

    def _pass_on(self, joint, angle):
        if joint not in GLIDE:
            self._ask("/api/joint", {"joint": joint, "angle": angle})
            return
        try:
            self._ask("/api/glide", {"joint": joint, "angle": round(angle, 1)})
        except LinkError as problem:
            if getattr(problem, "code", None) == 404:
                raise LinkError("Jarvis on the Pi doesn't have the one-motion base yet. It needs a deploy.") from None
            raise

    def stop(self):
        """Send nothing more. It doesn't relax the joints, because the arm could drop."""
        with self.lock:
            self.token = None
