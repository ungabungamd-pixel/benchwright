"""Start `benchwright serve` at log-in, so benchwright.Benchwright is in Lemonade's model list whenever Lemonade is
open. One per-user entry, no administrator rights:

    Windows   HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run "Benchwright", started with pythonw (no window)
    Linux     ~/.config/systemd/user/benchwright.service (systemctl --user), else ~/.config/autostart/benchwright.desktop
    macOS     ~/Library/LaunchAgents/ai.benchwright.serve.plist (launchctl)

The background server writes its console to ~/.benchwright/serve.log. `enable` also starts it now; `disable` removes
the entry and stops the running server.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

NAME = "Benchwright"
UNIT = "benchwright.service"
PLIST_LABEL = "ai.benchwright.serve"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def home() -> Path:
    return Path(os.environ.get("BENCHWRIGHT_HOME") or Path.home())


def state_dir() -> Path:
    d = home() / ".benchwright"
    d.mkdir(parents=True, exist_ok=True)
    return d


def log_path() -> Path:
    return state_dir() / "serve.log"


def _python(windowless: bool) -> str:
    exe = Path(sys.executable)
    if windowless and os.name == "nt":
        w = exe.with_name("pythonw.exe")
        if w.is_file():
            return str(w)
    return str(exe)


def serve_argv(profile: str, port: int, model: str | None = None, windowless: bool = True) -> list[str]:
    m = ["-m", model] if model else []
    return [_python(windowless), "-m", "benchwright", *m, "-p", profile, "serve", "--port", str(port),
            "--log", str(log_path())]


def platform() -> str:
    """windows, macos or linux: which kind of log-in entry this machine takes."""
    return "windows" if os.name == "nt" else "macos" if sys.platform == "darwin" else "linux"


def _quote(a: str) -> str:
    return f'"{a}"' if (" " in a or not a) else a


# ---- the server that is running now ---------------------------------------------------------------------------
def running(port: int) -> dict | None:
    """The Benchwright server answering on this port, or None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
            h = json.loads(r.read().decode() or "{}")
    except (OSError, ValueError):
        return None
    return h if h.get("service") == "benchwright" else None


def pid_file() -> Path:
    """Written by the background server itself (serve --log), read by `uninstall` to stop it."""
    return state_dir() / "serve.pid"


def _command_line(pid: int) -> str:
    """The command line of a running process, or "" when there is none."""
    try:
        if os.name == "nt":
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                               capture_output=True, text=True, timeout=30, creationflags=0x08000000)
            return r.stdout.strip()
        proc = Path(f"/proc/{int(pid)}/cmdline")
        if proc.exists():
            return proc.read_bytes().replace(b"\0", b" ").decode(errors="replace")
        r = subprocess.run(["ps", "-o", "command=", "-p", str(int(pid))], capture_output=True, text=True, timeout=10)
        return r.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def is_benchwright_serve(cmdline: str) -> bool:
    words = cmdline.replace('"', " ").split()
    return "benchwright" in " ".join(words) and "serve" in words


def start_now(profile: str, port: int, model: str | None = None) -> str:
    if running(port):
        return f"already running on 127.0.0.1:{port}"
    argv = serve_argv(profile, port, model)
    kw: dict = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000
    else:
        kw["start_new_session"] = True
    p = subprocess.Popen(argv, **kw)
    for _ in range(60):
        if running(port):
            return f"started on 127.0.0.1:{port}"
        if p.poll() is not None:
            return f"did not start (exit {p.returncode}); see {log_path()}"
        time.sleep(0.5)
    return f"starting; see {log_path()}"


def stop_now(port: int) -> str:
    """Stop the background server: the process its own pid file names, and only while that process is still a
    `benchwright ... serve` (a process id is reused once its process ends)."""
    if not running(port):
        pid_file().unlink(missing_ok=True)
        return "not running"
    try:
        pid = int(pid_file().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return "running, but not started by `benchwright install`; stop it where it was started (Ctrl+C)"
    if not is_benchwright_serve(_command_line(pid)):
        return f"running, but process {pid} is not it; stop it where it was started"
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=30,
                           creationflags=0x08000000)
        else:
            os.kill(pid, 15)
    except (OSError, subprocess.SubprocessError) as e:
        return f"could not stop process {pid}: {e}"
    for _ in range(20):
        if not running(port):
            pid_file().unlink(missing_ok=True)
            return "stopped"
        time.sleep(0.25)
    return f"asked process {pid} to stop"


# ---- the log-in entry -----------------------------------------------------------------------------------------
def _systemd() -> bool:
    return platform() == "linux" and shutil.which("systemctl") is not None and \
        subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode == 0


def _unit_path() -> Path:
    return home() / ".config" / "systemd" / "user" / UNIT


def _desktop_path() -> Path:
    return home() / ".config" / "autostart" / "benchwright.desktop"


def _plist_path() -> Path:
    return home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"


def enable(profile: str, port: int, model: str | None = None, dry_run: bool = False) -> str:
    argv = serve_argv(profile, port, model)
    line = " ".join(_quote(a) for a in argv)
    if platform() == "windows":
        if not dry_run:
            import winreg
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, line)
        return f"starts at log-in (HKCU\\{RUN_KEY}\\{NAME}): {line}"
    if platform() == "macos":
        p = _plist_path()
        args = "".join(f"<string>{a}</string>" for a in argv)
        text = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>'
                f"<key>Label</key><string>{PLIST_LABEL}</string><key>ProgramArguments</key><array>{args}</array>"
                "<key>RunAtLoad</key><true/><key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>"
                "</dict></plist>\n")
        if not dry_run:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return f"starts at log-in ({p})"
    if _systemd():
        p = _unit_path()
        text = ("[Unit]\nDescription=Benchwright in Lemonade's model list\nAfter=network.target\n\n"
                f"[Service]\nExecStart={line}\nRestart=on-failure\nRestartSec=10\n\n"
                "[Install]\nWantedBy=default.target\n")
        if not dry_run:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
            subprocess.run(["systemctl", "--user", "enable", UNIT], capture_output=True)
        return f"starts at log-in ({p})"
    p = _desktop_path()
    if not dry_run:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"[Desktop Entry]\nType=Application\nName=Benchwright\nExec={line}\nNoDisplay=true\n"
                     "X-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    return f"starts at log-in ({p})"


def disable(dry_run: bool = False) -> list[str]:
    done = []
    if platform() == "windows":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_ALL_ACCESS) as k:
                winreg.QueryValueEx(k, NAME)
                if not dry_run:
                    winreg.DeleteValue(k, NAME)
                done.append(f"removed HKCU\\{RUN_KEY}\\{NAME}")
        except FileNotFoundError:
            pass
        return done
    if platform() == "macos":
        p = _plist_path()
        if p.exists():
            if not dry_run:
                subprocess.run(["launchctl", "unload", "-w", str(p)], capture_output=True)
                p.unlink()
            done.append(f"removed {p}")
        return done
    if _unit_path().exists():
        if not dry_run:
            subprocess.run(["systemctl", "--user", "disable", "--now", UNIT], capture_output=True)
            _unit_path().unlink()
            subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        done.append(f"removed {_unit_path()}")
    if _desktop_path().exists():
        if not dry_run:
            _desktop_path().unlink()
        done.append(f"removed {_desktop_path()}")
    return done


def enabled() -> str | None:
    """Where the log-in entry is, or None."""
    if platform() == "windows":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                return winreg.QueryValueEx(k, NAME)[0]
        except FileNotFoundError:
            return None
    for p in (_plist_path(), _unit_path(), _desktop_path()):
        if p.exists():
            return str(p)
    return None


def start_service(profile: str, port: int, model: str | None = None) -> str:
    """Start it now the same way log-in will: through the service manager where there is one."""
    if (running(port) or {}).get("busy"):          # never cut off a design someone is waiting for
        return "is working on a design; the new settings apply when it next starts"
    if platform() == "macos" and _plist_path().exists():
        subprocess.run(["launchctl", "load", "-w", str(_plist_path())], capture_output=True)
    elif platform() == "linux" and _unit_path().exists():
        subprocess.run(["systemctl", "--user", "restart", UNIT], capture_output=True)
    else:
        return start_now(profile, port, model)
    for _ in range(60):
        if running(port):
            return f"started on 127.0.0.1:{port}"
        time.sleep(0.5)
    return f"starting; see {log_path()}"
