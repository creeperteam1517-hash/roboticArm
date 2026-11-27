"""The USB webcam on the arm. The live view and Jarvis's "look" share it through this one reader.

ffmpeg only runs while something is using the camera, and stops a few seconds after the last user.
"""

import os
import subprocess
import threading
import time

DEVICE = os.environ.get("JARVIS_CAMERA", "/dev/video0")
SIZE = "640x480"
FPS = 15
WARM_UP_SECONDS = 1.5   # the picture is washed out for about a second while the webcam adjusts
IDLE_STOP_SECONDS = 5


class CameraError(Exception):
    pass


class Camera:
    def __init__(self):
        self.lock = threading.Condition()
        self.process = None
        self.frame = None          # latest JPEG picture
        self.frame_time = 0.0      # when it arrived (time.monotonic)
        self.started = 0.0
        self.users = 0
        self.last_used = 0.0
        threading.Thread(target=self._idle_watch, daemon=True).start()

    # --- starting and stopping ffmpeg ---

    def _start(self):
        if self.process and self.process.poll() is None:
            return
        if not os.path.exists(DEVICE):
            raise CameraError("No webcam is plugged into the Pi.")
        self.frame = None
        self.started = time.monotonic()
        self.process = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
             "-video_size", SIZE, "-framerate", str(FPS), "-i", DEVICE,
             "-c:v", "copy", "-f", "mjpeg", "pipe:1"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def _stop(self):
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def _read(self, process):
        """Split ffmpeg's output into JPEG pictures (each starts with FFD8 and ends with FFD9)."""
        buffer = b""
        while True:
            chunk = process.stdout.read1(65536)
            if not chunk:
                break
            buffer += chunk
            while True:
                start = buffer.find(b"\xff\xd8")
                end = buffer.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                if start < 0 or end < 0:
                    if start > 0:
                        buffer = buffer[start:]
                    break
                with self.lock:
                    self.frame = buffer[start:end + 2]
                    self.frame_time = time.monotonic()
                    self.lock.notify_all()
                buffer = buffer[end + 2:]
            if len(buffer) > 4_000_000:
                buffer = b""
        with self.lock:
            self.lock.notify_all()

    def _idle_watch(self):
        while True:
            time.sleep(1)
            with self.lock:
                if self.process and self.users == 0 and time.monotonic() - self.last_used > IDLE_STOP_SECONDS:
                    self._stop()

    # --- using the camera ---

    def _wait_for_frame(self, newer_than, timeout):
        """Wait (holding the lock) for a picture that arrived after newer_than."""
        deadline = time.monotonic() + timeout
        while self.frame is None or self.frame_time <= newer_than:
            left = deadline - time.monotonic()
            if left <= 0 or not (self.process and self.process.poll() is None):
                raise CameraError("The webcam didn't send a picture. Check it's plugged into the Pi.")
            self.lock.wait(left)
        return self.frame

    def snapshot(self, newer_than=None, timeout=6):
        """One fresh JPEG picture. newer_than is a time.monotonic() value the picture must come after."""
        with self.lock:
            self._start()
            self.last_used = time.monotonic()
            settle = self.started + WARM_UP_SECONDS
            frame = self._wait_for_frame(max(newer_than or 0, settle), timeout)
            self.last_used = time.monotonic()
            return frame

    def frames(self):
        """Yield pictures as they arrive, for the live view. Stops when the caller stops asking."""
        with self.lock:
            self._start()
            self.users += 1
        try:
            last = 0.0
            while True:
                with self.lock:
                    frame = self._wait_for_frame(last, 6)
                    last = self.frame_time
                yield frame
        finally:
            with self.lock:
                self.users -= 1
                self.last_used = time.monotonic()


camera = Camera()
