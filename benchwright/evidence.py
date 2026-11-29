"""End-to-end evidence for one `benchwright design --evidence` run: the whole pipeline and the models on one machine.

What it records, in <out>/evidence/:
    host.json        the machine: OS, CPU, cores, total RAM, Python, Benchwright commit; Lemonade's /health and
                     /system-stats before and after the run
    ram.csv          one sample a second: system RAM in use, this process's memory, and the memory of every
                     Lemonade or llama.cpp process on the machine (llama-server, lemonade, lemond)
    calls.csv        every model call: name, role, model, seconds Lemonade took, whether it loaded the model cold
    README.md        the summary: wall time, peak RAM (system, pipeline, Lemonade), calls and their total time,
                     and a plain statement of what ran where

Everything is measured on the machine the command runs on. The run is end to end only when Lemonade's base URL is
this machine (localhost); README.md says which it was, so a run against a remote Lemonade is never shown as local.
psutil is used when it is installed (pip install psutil, or the `evidence` extra); on Linux /proc is read without
it. Without either, RAM is left out and README.md says so.
"""
from __future__ import annotations

import csv
import json
import os
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

MODEL_PROCS = ("llama-server", "lemonade", "lemond", "llama_server", "flm")


def _psutil():
    try:
        import psutil  # type: ignore
        return psutil
    except ImportError:
        return None


def _cpu_name() -> str:
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    if sys.platform == "win32":
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Processor).Name"], capture_output=True, text=True,
                                 timeout=20).stdout.strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            pass
    if sys.platform == "darwin":
        try:
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return platform.processor() or platform.machine()


def _total_ram_mb() -> float | None:
    ps = _psutil()
    if ps:
        return round(ps.virtual_memory().total / 2 ** 20)
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) / 1024)
    except OSError:
        pass
    return None


def _sample() -> dict | None:
    """System RAM in use, this process's RSS, and the summed RSS of the model-server processes, in MiB."""
    ps = _psutil()
    if ps:
        vm = ps.virtual_memory()
        me = ps.Process().memory_info().rss
        models, names = 0, set()
        for p in ps.process_iter(["name", "memory_info"]):
            n = (p.info.get("name") or "").lower()
            if any(k in n for k in MODEL_PROCS) and p.info.get("memory_info"):
                models += p.info["memory_info"].rss
                names.add(n)
        return {"system_used_mb": round((vm.total - vm.available) / 2 ** 20), "pipeline_mb": round(me / 2 ** 20),
                "model_server_mb": round(models / 2 ** 20), "model_procs": "+".join(sorted(names))}
    if not sys.platform.startswith("linux"):
        return None
    try:
        info = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines()}
        used = (info["MemTotal"] - info.get("MemAvailable", info.get("MemFree", 0))) / 1024

        def rss(pid: str) -> float:
            for line in Path(f"/proc/{pid}/status").read_text().splitlines():
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
            return 0.0
        models, names = 0.0, set()
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                n = Path(f"/proc/{pid}/comm").read_text().strip().lower()
                if any(k in n for k in MODEL_PROCS):
                    models += rss(pid)
                    names.add(n)
            except OSError:
                continue
        return {"system_used_mb": round(used), "pipeline_mb": round(rss(str(os.getpid()))),
                "model_server_mb": round(models), "model_procs": "+".join(sorted(names))}
    except (OSError, KeyError, ValueError):
        return None


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10,
                              cwd=Path(__file__).resolve().parent.parent).stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


class Evidence:
    def __init__(self, out: Path, profile, client=None, request: str = ""):
        self.dir = Path(out) / "evidence"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.profile, self.client, self.request = profile, client, request
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)
        self.t0 = self.t1 = 0.0
        self.host = {"os": f"{platform.system()} {platform.release()}", "machine": platform.machine(),
                     "cpu": _cpu_name(), "logical_cores": os.cpu_count(), "ram_total_mb": _total_ram_mb(),
                     "python": platform.python_version(), "benchwright_commit": _git_commit(),
                     "profile": getattr(profile, "name", str(profile)),
                     "lemonade_base": getattr(profile, "base", None),
                     "ram_source": "psutil" if _psutil() else ("/proc" if sys.platform.startswith("linux") else None)}

    def _lemonade(self) -> dict:
        out = {}
        if not self.client:
            return out
        for k, f in (("health", self.client.health), ("system_stats", self.client.system_stats)):
            try:
                out[k] = f()
            except Exception as e:          # the record says what failed rather than stopping the run
                out[k] = {"error": str(e)}
        return out

    def _loop(self):
        while not self._stop.is_set():
            s = _sample()
            if s:
                s["t_s"] = round(time.perf_counter() - self.t0, 1)
                self.samples.append(s)
            self._stop.wait(1.0)

    def start(self):
        self.host["lemonade_before"] = self._lemonade()
        self.t0 = time.perf_counter()
        self.host["started_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self._t.start()
        return self

    def finish(self, llm=None, design=None) -> Path:
        self.t1 = time.perf_counter()
        self._stop.set()
        self._t.join(timeout=5)
        self.host["lemonade_after"] = self._lemonade()
        self.host["wall_s"] = round(self.t1 - self.t0, 1)
        (self.dir / "host.json").write_text(json.dumps(self.host, indent=1, default=str), encoding="utf-8")
        with (self.dir / "ram.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, ["t_s", "system_used_mb", "pipeline_mb", "model_server_mb", "model_procs"])
            w.writeheader()
            w.writerows(self.samples)
        calls = list(getattr(llm, "calls", []) or [])
        with (self.dir / "calls.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["n", "name", "role", "model", "seconds", "loaded", "load_seconds", "error"])
            for i, c in enumerate(calls, 1):
                w.writerow([i, c.get("name"), c.get("role"), c.get("model"), c.get("seconds"), c.get("loaded"),
                            c.get("load_seconds"), c.get("error") or ""])
        (self.dir / "README.md").write_text(self._readme(calls, design), encoding="utf-8")
        return self.dir

    def _readme(self, calls: list[dict], design) -> str:
        h = self.host
        host = (urlparse(h.get("lemonade_base") or "").hostname or "").lower()
        local = host in ("localhost", "127.0.0.1", "::1", "0.0.0.0")
        peak = lambda k: max((s[k] for s in self.samples), default=None)
        ans = [c for c in calls if c.get("answer") is not None and not c.get("error")]
        secs = sum(float(c.get("seconds") or 0) for c in calls)
        loads = sum(float(c.get("load_seconds") or 0) for c in calls if c.get("loaded") == "cold")
        models = sorted({str(c.get("model")) for c in ans})
        offline = not h.get("lemonade_base") and not calls
        L = ["# End-to-end evidence", "",
             f"Request: \"{self.request}\"", "",
             (f"**Where it ran:** offline, with no model: the pipeline ran on this machine ({h['cpu']}, {h['os']}) and "
              "the rule fallbacks answered every model question. It shows the pipeline's own time and memory, not a "
              "model's." if offline else
              "**Where it ran:** the whole pipeline (requirements, calculators, CAD, boards, wiring, build book) and "
              f"Lemonade with every model ran on this one machine ({h['cpu']}, {h['logical_cores']} logical cores, "
              f"{h['ram_total_mb']} MiB RAM, {h['os']}). Lemonade's base URL was {h.get('lemonade_base')}."
              if local else
              f"**Where it ran:** the pipeline ran on this machine ({h['cpu']}, {h['os']}), but Lemonade's base URL "
              f"was {h.get('lemonade_base')}, which is not this machine. This is not an end-to-end run on one "
              "machine, and the model server's memory below is only what this machine could see."), "",
             "| | |", "|---|---|",
             f"| Profile | {h['profile']} |",
             f"| Benchwright commit | {h['benchwright_commit']} |",
             f"| Wall time, whole run | {h['wall_s']} s |",
             f"| Model calls | {len(calls)} made, {len(ans)} answered, by {', '.join(models) or 'none'} |",
             f"| Time in model calls | {secs:.1f} s, of which {loads:.1f} s loading models from cold |"]
        if self.samples:
            L += [f"| Peak system RAM in use | {peak('system_used_mb')} MiB of {h['ram_total_mb']} MiB |",
                  f"| Peak pipeline process | {peak('pipeline_mb')} MiB |",
                  f"| Peak model server (Lemonade, llama.cpp) | {peak('model_server_mb')} MiB |",
                  f"| RAM samples | {len(self.samples)}, one a second ({h['ram_source']}) |"]
        else:
            L.append("| RAM | not recorded: install psutil (`pip install psutil`) and run again |")
        if design is not None:
            try:
                from .design import requirements as RQ
                unmet = [r["id"] for r in RQ.unmet(design)]
            except Exception:
                unmet = []
            L.append(f"| Result | ${design.cost():.2f}, {design.mass_g():.0f} g, "
                     + ("every requirement met" if not unmet else "not met: " + ", ".join(unmet)) + " |")
        if calls and not ans:
            L += ["", "**No model answered in this run**, so the rule fallbacks decided everything. It shows the pipeline "
                  "runs here, not the models: check `calls.csv` for the error, then `benchwright doctor --fix`."]
        L += ["", "Files: `host.json` (the machine and Lemonade's own /health and /system-stats before and after), "
              "`ram.csv` (the samples), `calls.csv` (every model call with Lemonade's timing).", ""]
        return "\n".join(L)
