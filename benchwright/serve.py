"""`benchwright serve`: Benchwright as a model inside Lemonade.

Starts a small OpenAI-compatible server and registers it with Lemonade as a provider (`lemonade cloud install`),
so "benchwright.Benchwright" shows up in Lemonade's model list and its chat app next to the local models. Pick it
and type:

    "a 3D scanner for small objects under 100 dollars"   -> the full design pipeline runs; its live view streams
                                                            into the chat, and the answer is the finished package:
                                                            cost, requirements, renders, build book, files
    "what's the difference between PLA and PETG?"        -> plain chat, answered by the profile's general model

Every model call the pipeline makes still goes to the same Lemonade server, with the profile's context size.

    GET  /v1/models                 one model, "Benchwright"
    POST /v1/chat/completions       OpenAI chat; stream or not
    GET  /runs/<run>/<file>         a finished run's files (renders, PDFs, the zip), for the links in the answer
    GET  /health

Registration is checked every 30 s and redone when Lemonade restarts. Only 127.0.0.1 is served; Lemonade must
send the token this process gave it (a fresh one each start), so no other program can start runs through it.
"""
from __future__ import annotations

import hmac
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import Profile, load_profile, resolve_backend
from .lemonade import Lemonade, LemonadeError

PROVIDER = "benchwright"
MODEL_ID = "Benchwright"
DEFAULT_PORT = 13306
KEEPALIVE_S = 10
EVIDENCE = False                 # serve --evidence: each run also records the machine and timings
NO_WINDOW = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW: a console tool opens no window


def _background(log: str | None) -> None:
    """Running at log-in with no console (pythonw on Windows, a service elsewhere): the console goes to the log file,
    and on Windows every console program a design starts (the lemonade CLI, the browser driver, git) gets no window
    of its own, so nothing flashes on the desktop. Windowed programs, such as the browser shown for a robot check,
    still open."""
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        f = open(log, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    if os.name == "nt" and (sys.stdout is None or log):
        orig = subprocess.Popen.__init__

        def quiet(self, *a, **kw):
            kw["creationflags"] = kw.get("creationflags", 0) | NO_WINDOW
            orig(self, *a, **kw)
        subprocess.Popen.__init__ = quiet
    if sys.stdout is None:                                    # no console and no log: drop the output
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")

CHAT_SYSTEM = ("You are Benchwright, a hardware-project designer running on the user's own machine through Lemonade. "
               "When the user describes something physical they want built (\"a camera slider under $80\", "
               "\"a WiFi weather station\"), Benchwright designs it: CAD, a priced parts list, wiring, firmware and a "
               "build book. For anything else, answer helpfully and briefly, and mention that they can ask you to "
               "design something.")


def runs_root() -> Path:
    return Path(os.environ.get("BENCHWRIGHT_RUNS", Path.home() / "benchwright-runs"))


def run_name(request: str) -> str:
    """Date, the request, and a random tail: run files are served by URL, so their names must not be guessable."""
    slug = re.sub(r"[^a-z0-9]+", "-", request.lower())[:40].strip("-")
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{slug}-{secrets.token_hex(8)}"


def last_user_text(messages: list[dict]) -> str:
    for m in reversed(messages or []):
        if m.get("role") != "user":
            continue
        c = m.get("content")
        if isinstance(c, str):
            return c.strip()
        if isinstance(c, list):
            return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text").strip()
    return ""


# ---- Lemonade registration ------------------------------------------------------------------------------------
def lemonade_exe() -> str | None:
    found = shutil.which("lemonade")
    if found:
        return found
    for cand in (Path(os.environ.get("LOCALAPPDATA", "")) / "lemonade_server" / "bin" / "lemonade.exe",
                 Path("/opt/lemonade/bin/lemonade"), Path("/usr/local/bin/lemonade")):
        if cand.is_file():
            return str(cand)
    return None


def _cli(exe: str, profile: Profile, *args: str) -> subprocess.CompletedProcess:
    """Run the lemonade CLI. Lemonade's own API key goes in the environment (LEMONADE_API_KEY), never on the command
    line, where any local process could read it."""
    u = urllib.parse.urlparse(profile.base)
    cmd = [exe, "--host", u.hostname or "localhost", "--port", str(u.port or 13305), *args]
    env = dict(os.environ)
    if profile.api_key():
        env["LEMONADE_API_KEY"] = profile.api_key()
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env,
                          creationflags=NO_WINDOW)


def register(profile: Profile, base_url: str, token: str) -> str:
    """Add (or refresh) the provider in Lemonade. Returns what happened, for the console."""
    exe = lemonade_exe()
    if not exe:
        return ("lemonade CLI not found; register by hand (restart with --no-register to see the token):\n"
                f"  lemonade cloud install {PROVIDER} --base-url {base_url} --allow-insecure-http\n"
                f"  lemonade cloud auth {PROVIDER} --allow-insecure-http   (it asks for the token)")
    _cli(exe, profile, "cloud", "uninstall", PROVIDER)            # a stale base URL or port from an earlier start
    r = _cli(exe, profile, "cloud", "install", PROVIDER, "--base-url", base_url, "--allow-insecure-http")
    if r.returncode != 0:
        return f"lemonade cloud install failed: {(r.stderr or r.stdout).strip()[:300]}"
    # The token goes in a request body (POST /api/v1/cloud/auth, what `lemonade cloud auth` calls), never on argv.
    try:
        Lemonade(profile.base, profile.api_key()).post(
            "/cloud/auth", {"provider": PROVIDER, "api_key": token, "allow_insecure_http": True})
    except LemonadeError as e:
        return f"lemonade cloud auth failed: {e}"
    return f"registered in Lemonade as {PROVIDER}.{MODEL_ID}"


def listed(client: Lemonade) -> bool:
    try:
        return f"{PROVIDER}.{MODEL_ID}" in client.model_names()
    except LemonadeError:
        return False


# ---- one OpenAI chunk -----------------------------------------------------------------------------------------
def chunk(cid: str, delta: dict, finish: str | None = None) -> bytes:
    body = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL_ID,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(body)}\n\n".encode()


class _Lines:
    """A file-like sink for console.Live: every printed line goes on the queue."""

    def __init__(self, q: queue.Queue):
        self.q, self.buf = q, ""

    def write(self, s: str) -> int:
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self.q.put(("log", line))
        return len(s)

    def flush(self) -> None:
        pass


# ---- the design run -------------------------------------------------------------------------------------------
def design(profile: Profile, request: str, q: queue.Queue, public: str) -> None:
    """Run the pipeline; put ("log", line) per live-view line, then ("answer", markdown) or ("error", text)."""
    from .design import pipeline
    from .design.console import Live
    from .design.llm import LemonadeDesignLLM
    name = run_name(request)
    out = runs_root() / name
    out.mkdir(parents=True, exist_ok=True)
    try:
        (out / "cassette.jsonl").write_text("", encoding="utf-8")
        llm = LemonadeDesignLLM(profile, cassette=out / "cassette.jsonl")
        live = Live(out=_Lines(q), color=False, calcs=True)
        ev = None
        if EVIDENCE:
            from .evidence import Evidence
            ev = Evidence(out, profile, llm.client, request).start()
        t0 = time.time()
        d, ledger, _ = pipeline.run(request, out, llm=llm, sink=live)
        if ev:
            ev.finish(llm, d)
        q.put(("answer", summary(d, ledger, out, name, public, time.time() - t0, profile, request)))
    except Exception as e:                                       # the chat gets the reason; the server keeps running
        import traceback
        tb = traceback.format_exc()
        (out / "error.txt").write_text(tb, encoding="utf-8")     # and the run folder and the log keep the details
        sys.stderr.write(f"  design failed ({name}): {type(e).__name__}: {e}\n{tb}")
        q.put(("error", f"{type(e).__name__}: {e}"))


def _rel(p: str | Path, out: Path) -> str | None:
    p = Path(p)
    if not p.is_absolute():
        p = Path.cwd() / p
    try:
        return p.resolve().relative_to(out.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def summary(d, ledger, out: Path, name: str, public: str, seconds: float, profile: Profile,
            request: str = "") -> str:
    def link(rel: str) -> str:
        return f"{public}/runs/{urllib.parse.quote(name)}/{urllib.parse.quote(rel)}"

    files = {k: _rel(v, out) for k, v in (d.files or {}).items() if isinstance(v, (str, Path))}
    files = {k: v for k, v in files.items() if v}
    calcs = sum(1 for e in ledger.events if e.get("kind") == "calc")
    reqs = d.numbers.get("requirements") or []
    unmet = [r for r in reqs if not r.get("ok")]
    title = request.strip().rstrip(".") or "your design"
    lines = [f"## Benchwright: {title}", "",
             f"**${d.cost():.2f}** · {calcs} engcalc calculations · "
             f"{'all checks pass' if not d.failed else f'{len(d.failed)} checks to review'} · "
             f"designed in {seconds:.0f} s on {profile.model_for('general')} through Lemonade", ""]
    if not unmet and reqs:
        lines.append("Every stated requirement is met.")
    elif unmet:
        lines.append("The closest design, with the gap for each requirement:")
    if reqs:
        lines += ["", "| Requirement | Result |", "|---|---|"]
        for r in reqs:
            res = "pass" if r.get("ok") else (f"gap: {r['gap']}" if r.get("gap") else
                                              f"{r.get('measured')} (asked {r.get('want') or r.get('limit')})")
            lines.append(f"| {str(r.get('label') or r.get('id')).replace('|', '/')[:90]} | {res} |")
    render = next((files[k] for k in ("render_iso", "render_front", "render_exploded") if k in files), None)
    if render:                                       # one picture: the chat shows it full width
        lines += ["", f"![assembly]({link(render)})"]
    more = [k for k in ("render_exploded", "render_front", "render_top") if k in files and files[k] != render]
    lines += ["", "**Files**"]
    if more:
        lines.append("- Renders: " + ", ".join(f"[{k.replace('render_', '')}]({link(files[k])})" for k in more))
    named = [("Build book (PDF)", "build_book"), ("Project report (PDF)", "report"), ("Firmware", "firmware")]
    for label, key in named:
        if key in files:
            lines.append(f"- [{label}]({link(files[key])})")
    zips = sorted(out.glob("*.zip"))
    if zips:
        lines.append(f"- [Everything, zipped]({link(zips[0].name)})")
    for doc in ("report.md", "wiring.md", "calculations.md"):
        if (out / doc).exists():
            lines.append(f"- [{doc}]({link(doc)})")
    lines += ["", f"Saved on this machine in `{out}`.",
              "", "To change it, send the whole request again with the change, for example with a budget, a size or a "
                  "material added."]
    if d.failed:
        lines += ["", "**Checks that failed:** " + "; ".join(f"{c.id}: {c.message}" for c in d.failed[:6])]
    return "\n".join(lines)


# ---- plain chat -----------------------------------------------------------------------------------------------
def chat_passthrough(profile: Profile, body: dict):
    """Forward to the profile's general model on Lemonade, yielding raw SSE bytes (stream) or one JSON dict."""
    client = Lemonade(profile.base, profile.api_key())
    model = profile.model_for("general")
    client.ensure_loaded(model, ctx_size=profile.ctx_size, llamacpp_backend=resolve_backend(profile))
    fwd = dict(body, model=model)
    # Short chat answers: Qwen3.x would otherwise spend the whole token budget thinking (BENCHWRIGHT_THINK=1 keeps it)
    fwd.setdefault("chat_template_kwargs",
                   {"enable_thinking": os.environ.get("BENCHWRIGHT_THINK", "") in ("1", "true")})
    fwd["messages"] = [{"role": "system", "content": CHAT_SYSTEM}] + \
                      [m for m in body.get("messages", []) if m.get("role") != "system"]
    req = urllib.request.Request(profile.base + "/api/v1/chat/completions", data=json.dumps(fwd).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    if profile.api_key():
        req.add_header("Authorization", f"Bearer {profile.api_key()}")
    return urllib.request.urlopen(req, timeout=600)


# ---- HTTP -----------------------------------------------------------------------------------------------------
class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, addr, profile: Profile, token: str, public: str):
        super().__init__(addr, Handler)
        self.profile, self.token, self.public = profile, token, public
        self.busy = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):                          # one short line per request on the console
        sys.stderr.write(f"  {self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}\n")

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _sse_headers(self) -> None:
        """A stream has no length, so it ends when the connection closes (HTTP/1.1 would otherwise keep the
        client waiting for more)."""
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.close_connection = True

    def _authed(self) -> bool:
        got = self.headers.get("Authorization", "").encode()
        if hmac.compare_digest(got, f"Bearer {self.server.token}".encode()):
            return True
        self._json(401, {"error": {"message": "unknown caller", "type": "invalid_request_error"}})
        return False

    def _local_host(self) -> bool:
        """Only answer requests addressed to this machine by a loopback name. A web page on another site that points
        its own hostname at 127.0.0.1 (DNS rebinding) sends that name in Host, and gets nothing."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host in ("127.0.0.1", "localhost", "::1"):
            return True
        self._json(421, {"error": {"message": "this server only answers on 127.0.0.1"}})
        return False

    def do_GET(self):
        if not self._local_host():
            return
        path = urllib.parse.unquote(self.path.split("?")[0])
        if path in ("/health", "/v1/health"):
            return self._json(200, {"status": "ok", "service": "benchwright", "model": MODEL_ID,
                                    "busy": self.server.busy.locked()})
        if path.rstrip("/") == "/v1/models":
            if not self._authed():
                return
            return self._json(200, {"object": "list", "data": [
                {"id": MODEL_ID, "object": "model", "created": 0, "owned_by": "benchwright"}]})
        if path.startswith("/runs/"):
            return self._file(path[len("/runs/"):])
        self._json(404, {"error": {"message": f"no route {path}"}})

    def _file(self, rel: str) -> None:
        root = runs_root().resolve()
        p = (root / rel).resolve()
        if root not in p.parents or not p.is_file():
            return self._json(404, {"error": {"message": "no such file"}})
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self._local_host():
            return
        if self.path.split("?")[0].rstrip("/") != "/v1/chat/completions":
            return self._json(404, {"error": {"message": f"no route {self.path}"}})
        if not self._authed():
            return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        from . import intent
        text = last_user_text(body.get("messages", []))
        ok, why = intent.is_design_request(text)
        sys.stderr.write(f"  -> {'design' if ok else 'chat'} ({why}): {text[:80]!r}\n")
        if ok:
            return self._design(text, bool(body.get("stream")))
        return self._chat(body)

    # plain chat: relay Lemonade's answer unchanged
    def _chat(self, body: dict) -> None:
        try:
            resp = chat_passthrough(self.server.profile, body)
        except (LemonadeError, urllib.error.URLError, urllib.error.HTTPError) as e:
            return self._json(502, {"error": {"message": f"general model: {e}"}})
        self.send_response(200)
        if body.get("stream"):
            self._sse_headers()
            self.end_headers()
            for line in resp:
                self.wfile.write(line)
                self.wfile.flush()
        else:
            data = resp.read()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    # a design: stream the live view as reasoning, then the package as the answer
    def _design(self, text: str, stream: bool) -> None:
        cid = "bw-" + secrets.token_hex(6)
        if not self.server.busy.acquire(blocking=False):
            msg = "Benchwright is already designing something; ask again when that run finishes."
            return self._reply(cid, msg, stream)
        try:
            q: queue.Queue = queue.Queue()
            threading.Thread(target=design, args=(self.server.profile, text, q, self.server.public),
                             daemon=True).start()
            if not stream:
                log, final = [], None
                while final is None:
                    kind, val = q.get()
                    if kind == "log":
                        log.append(val)
                    else:
                        final = val if kind == "answer" else f"The design run stopped: {val}"
                return self._reply(cid, final, False, reasoning="\n".join(log))
            self.send_response(200)
            self._sse_headers()
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(chunk(cid, {"role": "assistant", "content": ""}))
            self.wfile.write(chunk(cid, {"reasoning_content": f"Designing: {text}\n"}))
            self.wfile.flush()
            while True:
                try:
                    kind, val = q.get(timeout=KEEPALIVE_S)
                except queue.Empty:                                # a model load or a long CAD step: keep the
                    self.wfile.write(chunk(cid, {"reasoning_content": ""}))   # proxy and the browser connected
                    self.wfile.flush()
                    continue
                if kind == "log":
                    self.wfile.write(chunk(cid, {"reasoning_content": val + "\n"}))
                else:
                    msg = val if kind == "answer" else f"The design run stopped: {val}"
                    self.wfile.write(chunk(cid, {"content": msg}))
                    self.wfile.write(chunk(cid, {}, "stop"))
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    return
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            sys.stderr.write("  client went away; the run finishes in the background\n")
        finally:
            self.server.busy.release()

    def _reply(self, cid: str, content: str, stream: bool, reasoning: str = "") -> None:
        if stream:
            self.send_response(200)
            self._sse_headers()
            self.end_headers()
            self.wfile.write(chunk(cid, {"role": "assistant", "content": content}))
            self.wfile.write(chunk(cid, {}, "stop"))
            self.wfile.write(b"data: [DONE]\n\n")
            return
        msg = {"role": "assistant", "content": content}
        if reasoning:
            msg["reasoning_content"] = reasoning
        self._json(200, {"id": cid, "object": "chat.completion", "created": int(time.time()), "model": MODEL_ID,
                         "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
                         "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})


def _watch(profile: Profile, base_url: str, token: str, stop: threading.Event) -> None:
    client = Lemonade(profile.base, profile.api_key())
    while not stop.wait(30):
        if not listed(client):
            try:
                client.health()
            except LemonadeError:
                continue                                      # Lemonade is down; try again when it is back
            sys.stderr.write("  Lemonade lost the Benchwright entry (restarted?); " +
                             register(profile, base_url, token) + "\n")


def serve(profile_name: str | None = None, host: str = "127.0.0.1", port: int = DEFAULT_PORT,
          do_register: bool = True, evidence: bool = False, log: str | None = None) -> int:
    global EVIDENCE
    EVIDENCE = evidence
    _background(log)
    if log:
        print(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} starting")
    profile = load_profile(profile_name)
    token = secrets.token_urlsafe(24)
    public = f"http://{host}:{port}"
    from .autostart import running
    if running(port):                 # checked before binding: on Windows a second bind to the port would succeed
        print(f"Benchwright is already running on {host}:{port}, so benchwright.Benchwright is in Lemonade's "
              "model list. `benchwright uninstall` stops it and takes it off the list.")
        return 0
    try:
        srv = Server((host, port), profile, token, public)
    except OSError as e:
        print(f"port {port} is taken by another program ({e}); start with --port N")
        return 1
    from .autostart import pid_file
    if log:                                       # the background server: `benchwright uninstall` stops this process
        pid_file().write_text(str(os.getpid()), encoding="utf-8")
    base_url = public + "/v1"
    print(f"Benchwright serving {MODEL_ID} at {base_url} (profile {profile.name}, "
          f"model {profile.model_for('general')}, context {profile.ctx_size or 'Lemonade default'})")
    print(f"runs saved in {runs_root()}")
    stop = threading.Event()
    # Serve before registering: `lemonade cloud auth` asks this server for /v1/models while it registers.
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if do_register:
        client = Lemonade(profile.base, profile.api_key())
        try:
            client.health()
        except LemonadeError as e:
            print(f"warning: {e}\n  start Lemonade; Benchwright registers itself once it is up.")
        else:
            print(register(profile, base_url, token))
        threading.Thread(target=_watch, args=(profile, base_url, token, stop), daemon=True).start()
    else:
        print(f"not registering; token for this run: {token}")
    print("Open Lemonade's chat, pick benchwright.Benchwright, and describe something to build. Ctrl+C stops.")
    try:
        while not stop.wait(1):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.shutdown()
        srv.server_close()
        if log and pid_file().exists() and pid_file().read_text(encoding="utf-8").strip() == str(os.getpid()):
            pid_file().unlink(missing_ok=True)
    return 0
