"""Shows Jarvis with hand control built in, only to this PC (http://localhost:8765).

The Jarvis page and its commands are passed on to the Pi. Browsers only allow the camera on a secure address,
and this PC's own address counts as one. Hand control alone is at /hand; its link to the arm is arm_link.py.

With HAND_TLS=1 it runs on the Pi instead (jarvis-hand.service), on https port 8443, for the iPad on the same Wi-Fi.
The address is home-made secure: the browser warns once, then allows its camera. Like Jarvis itself it has no
password, so keep it on the home Wi-Fi only.
"""
import json
import base64
import os
import re
import socket
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from arm_link import Link, LinkError, jarvis_url

TLS = os.environ.get("HAND_TLS") == "1"
CA_FILE = None                   # the Pi's home authority, once made (see certificate())
PORT = int(os.environ.get("HAND_PORT", "8443" if TLS else "8765"))
HOSTS = (f"localhost:{PORT}", f"127.0.0.1:{PORT}")
FILES = {"/hand": ("hand.html", "text/html")}
FILES.update({f"/{n}.js": (f"{n}.js", "text/javascript") for n in ("decide", "flick", "control", "link", "merge")})
# Jarvis's app icon (his orange orb), used when he's added to an iPad's home screen.
FILES.update({"/apple-touch-icon.png": ("jarvis-icon-180.png", "image/png"), "/jarvis-icon-180.png": ("jarvis-icon-180.png", "image/png"),
              "/jarvis-icon-512.png": ("jarvis-icon-512.png", "image/png"), "/jarvis-orb-icon.png": ("jarvis-icon-180.png", "image/png")})
# The iPad's icon picture is put inside the page itself: the iPad fetches a linked icon separately and can fail
# (it then shows a plain "J"), but a picture inside the page always works.
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis-icon-180.png"), "rb") as _icon:
    ICON_DATA = "data:image/png;base64," + base64.b64encode(_icon.read()).decode()
ICON_TAGS = ('<link rel="apple-touch-icon" sizes="180x180" href="' + ICON_DATA + '">\n<link rel="icon" type="image/png" href="/jarvis-icon-512.png">\n'
             '<meta name="apple-mobile-web-app-title" content="Jarvis">\n')
HERE = os.path.dirname(os.path.abspath(__file__))
link = Link()
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
AWAY = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Jarvis</title>
<body style="background:#0c1220;color:#e6e9f2;font:18px/1.6 system-ui;text-align:center;padding:15vh 20px">
<h1>Jarvis isn't answering</h1><p>Is the Pi on, and on the same Wi-Fi? This page tries again every 5 seconds.</p>
<p><a href="/hand" style="color:#f2a541">Open hand control by itself</a></p>
<script>setTimeout(() => location.reload(), 5000)</script>"""


def diary(*words):
    """A short diary of camera and connection events, in this folder only."""
    path = os.path.join(HERE, "page.log")
    if os.path.exists(path) and os.path.getsize(path) > 200_000:
        os.replace(path, path + ".old")
    with open(path, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + " | ".join(" ".join(str(w).split())[:200] for w in words) + "\n")


last_take_over = 0.0


def take_over(fullscreen):
    """'Look alive, daddy's home': bring the Jarvis Chrome window to the front (PC only, see take_over.ps1).

    Only the window titled "Jarvis..." is touched. At most once every 5 seconds, so it can't fight you for the screen.
    """
    global last_take_over
    if TLS or os.name != "nt":
        return "only on the PC"
    if time.monotonic() - last_take_over < 5:
        return "skipped, too soon"
    last_take_over = time.monotonic()
    args = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "take_over.ps1")]
    try:
        result = subprocess.run(args + (["-Fullscreen"] if fullscreen else []), capture_output=True, text=True, timeout=20,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        said = (result.stdout.strip().splitlines() or [result.stderr.strip()[:100] or "no answer"])[-1]
    except (OSError, subprocess.TimeoutExpired) as problem:
        said = f"failed: {problem}"
    diary("take over", said)
    return said


def our_host(host):
    """On the PC only this PC; on the Pi a home network address or name. A website's name is never accepted."""
    if not TLS:
        return host in HOSTS
    return bool(re.fullmatch(r"(\d{1,3}(\.\d{1,3}){3}|[A-Za-z0-9-]+\.local|localhost):%d" % PORT, host or ""))


class Handler(BaseHTTPRequestHandler):
    disable_nagle_algorithm = True   # send small answers at once instead of waiting for more
    if TLS:                      # keep connections open: a new secure one for every tiny step would be slow
        protocol_version = "HTTP/1.1"
        timeout = 60

    def _reply(self, code, body=b"", kind="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", kind if kind.startswith("image/") else kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, data):
        self._reply(code, json.dumps(data).encode())

    def do_GET(self):
        path = self.path.split("?")[0]
        found = FILES.get(path)
        if not our_host(self.headers.get("Host")):
            self.send_error(404)
            return
        if path == "/":
            self._jarvis_page()
            return
        if path.startswith("/api/"):
            self._pass_on()
            return
        if not found:
            self.send_error(404)
            return
        with open(os.path.join(HERE, found[0]), "rb") as f:
            self._reply(200, f.read(), found[1])

    def _jarvis_page(self):
        try:
            with opener.open(jarvis_url() + "/", timeout=5) as reply:
                page = reply.read(3_000_000).decode("utf-8")
        except (OSError, ValueError, LinkError):
            self._reply(200, AWAY.encode(), "text/html")
            return
        top, found_head, rest = page.partition("</head>")
        if found_head:
            page = top + ICON_TAGS + found_head + rest
        head, found, tail = page.rpartition("</body>")
        if found:
            page = head + '<script src="/merge.js"></script>\n</body>' + tail
        else:
            page += '<script src="/merge.js"></script>'
        self._reply(200, page.encode(), "text/html")

    def _pass_on(self, body=None):
        """Pass one Jarvis request to the Pi and its answer back."""
        request = urllib.request.Request(jarvis_url() + self.path, body, {"Content-Type": "application/json"} if body is not None else {})
        try:
            reply = opener.open(request, timeout=180 if body is not None else 20)
        except urllib.error.HTTPError as problem:
            reply = problem                    # Jarvis's own error message, passed back as it is
        except (OSError, ValueError):
            self._json(502, {"error": "Jarvis isn't answering. Is the Pi on?"})
            return
        with reply:
            self.send_response(reply.status if hasattr(reply, "status") else reply.code)
            self.send_header("Content-Type", reply.headers.get("Content-Type", "application/octet-stream"))
            if reply.headers.get("Content-Length"):
                self.send_header("Content-Length", reply.headers["Content-Length"])
            else:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while chunk := reply.read1(65536):
                    self.wfile.write(chunk)
            except OSError:
                pass                           # the page closed, or the Pi went away

    def do_POST(self):
        """Only this page may ask: other websites open in the browser are refused."""
        host = self.headers.get("Host")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        biggest = 2_000_000 if self.path == "/record" else 8192 if self.path.startswith("/api/") else 1000
        if (not our_host(host) or self.headers.get("Origin") != ("https://" if TLS else "http://") + host
                or self.headers.get_content_type() != "application/json" or not 0 < length <= biggest):
            self.close_connection = True       # the body wasn't read
            self._json(403, {"error": "Not allowed."})
            return
        body = self.rfile.read(length)
        if self.path.startswith("/api/"):
            self._pass_on(body)
            return
        try:
            data = json.loads(body)
        except ValueError:
            self._json(400, {"error": "That request wasn't valid."})
            return
        try:
            if self.path == "/record":
                self._record(data)
            elif not isinstance(data, dict):
                self._json(400, {"error": "That request wasn't valid."})
            elif self.path == "/log":
                self._log(data)
                self._json(200, {})
            elif self.path == "/arm/start":
                self._json(200, link.start())
            elif self.path == "/arm/beat":
                link.beat(data.get("token"))
                self._json(200, {})
            elif self.path == "/arm/joint":
                self._json(200, {"sent": link.send(data.get("token"), data.get("joint"), data.get("angle"))})
            elif self.path == "/arm/stop":
                link.stop()
                self._json(200, {})
            elif self.path == "/take-over":
                self._json(200, {"done": take_over(data.get("fullscreen") is True)})
            else:
                self._json(404, {"error": "Not found."})
        except (LinkError, OSError) as problem:
            self._json(409, {"error": str(problem)})

    def _log(self, data):
        diary(*(data.get(k, "") for k in ("tab", "what", "why")))

    def _record(self, frames):
        """Save one recording of hand dots (no video)."""
        folder = os.path.join(HERE, "recordings")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"flick_{time.strftime('%H%M%S')}.json"), "w") as f:
            json.dump(frames, f)
        self._json(200, {})

    def log_message(self, *args):
        pass


class TlsServer(ThreadingHTTPServer):
    daemon_threads = True
    context = None

    def finish_request(self, request, client_address):
        """Secure visitors get the page. Anyone who typed http:// is sent to https://."""
        request.settimeout(15)
        if request.recv(1, socket.MSG_PEEK) != b"\x16":
            self._send_to_https(request, client_address)
            return
        try:
            secure = self.context.wrap_socket(request, server_side=True)
        except (OSError, ssl.SSLError) as problem:
            diary("secure connection failed", f"{client_address[0]} {problem}")
            raise
        try:
            self.RequestHandlerClass(secure, client_address, self)
        finally:
            secure.close()

    def _send_to_https(self, request, client_address):
        lines = request.recv(4096).decode("latin-1").split("\r\n")
        host = next((x[5:].strip() for x in lines if x.lower().startswith("host:")), "")
        diary("plain http", client_address[0])
        path = lines[0].split(" ")[1] if lines and len(lines[0].split(" ")) > 1 else "/"
        if our_host(host) and path.split("?")[0] == "/jarvis-home.crt" and CA_FILE:
            # The home authority, for the iPad to trust once in Settings. It's public: it has no key in it.
            body = subprocess.run(["openssl", "x509", "-in", CA_FILE, "-outform", "DER"], capture_output=True, check=True).stdout
            diary("authority downloaded", client_address[0])
            request.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-x509-ca-cert\r\nContent-Disposition: attachment; filename=jarvis-home.crt\r\n"
                            + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
            return
        if our_host(host):
            request.sendall(f"HTTP/1.1 302 Found\r\nLocation: https://{host}/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())

    def handle_error(self, request, client_address):
        pass                             # a browser that doesn't trust the certificate yet, or that went away


def certificate():
    """This Pi's own certificates, made here the first time. No key ever leaves the Pi.

    Apple devices only open a secure page whose certificate comes from an authority they trust. So the Pi makes a
    tiny home authority (ca.pem), which the iPad can trust once in Settings, and a separate page certificate
    signed by it (page.pem). The authority is limited to home addresses and this Pi's own name, so it can't vouch
    for any other website. The page certificate is remade if the Pi's address changes, and before it runs out.
    """
    folder = os.path.join(os.path.expanduser("~"), ".local", "share", "jarvis", "tls")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    ca, ca_key = os.path.join(folder, "ca.pem"), os.path.join(folder, "ca-key.pem")
    page, page_key, chain = os.path.join(folder, "page.pem"), os.path.join(folder, "page-key.pem"), os.path.join(folder, "chain.pem")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.168.0.1", 9))          # sends nothing; it only finds this Pi's own address
        address = s.getsockname()[0]
    name = socket.gethostname() + ".local"
    run = lambda *args: subprocess.run(["openssl", *args], check=True, capture_output=True, text=True).stdout
    old = os.umask(0o077)
    try:
        if not (os.path.exists(ca) and os.path.exists(ca_key)):
            run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "3650", "-subj", "/CN=Jarvis home (this Pi only)",
                "-keyout", ca_key, "-out", ca,
                "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign",
                "-addext", f"nameConstraints=critical,permitted;IP:192.168.0.0/255.255.0.0,permitted;IP:10.0.0.0/255.0.0.0,permitted;DNS:{name}")
        fresh = os.path.exists(page) and address in run("x509", "-in", page, "-noout", "-ext", "subjectAltName") and \
            subprocess.run(["openssl", "x509", "-in", page, "-noout", "-checkend", str(30 * 86400)], capture_output=True).returncode == 0
        if not fresh:
            request = os.path.join(folder, "page.csr"), os.path.join(folder, "page.ext")
            run("req", "-newkey", "rsa:2048", "-nodes", "-sha256", "-subj", "/CN=Jarvis", "-keyout", page_key, "-out", request[0])
            with open(request[1], "w") as f:
                f.write("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                        f"extendedKeyUsage=serverAuth\nsubjectAltName=IP:{address},DNS:{name}\n")
            run("x509", "-req", "-in", request[0], "-CA", ca, "-CAkey", ca_key, "-CAcreateserial", "-days", "397", "-sha256",
                "-extfile", request[1], "-out", page)
            with open(chain, "w") as f:
                f.write(open(page).read() + open(ca).read())
            for x in request:
                os.remove(x)
    finally:
        os.umask(old)
    return chain, page_key, ca


def serve_tls():
    global CA_FILE
    chain, key, CA_FILE = certificate()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(chain, key)
    server = TlsServer((os.environ.get("HAND_BIND", "0.0.0.0"), PORT), Handler)
    server.context = context
    print(f"Jarvis with hand control: secure port {PORT}", flush=True)
    server.serve_forever()


class Server6(ThreadingHTTPServer):
    address_family = socket.AF_INET6     # Windows tries this one first for "localhost"


if __name__ == "__main__" and TLS:
    serve_tls()
elif __name__ == "__main__":
    try:
        threading.Thread(target=Server6(("::1", PORT), Handler).serve_forever, daemon=True).start()
    except OSError:
        pass                             # no IPv6 on this PC: the ordinary address still works
    print(f"Jarvis with hand control: http://localhost:{PORT}   Press Ctrl+C here to close it.", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
