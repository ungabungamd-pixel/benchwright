"""Machine profiles (benchwright/configs/*.toml, or ./configs/*.toml for your own): which Lemonade model plays which role, and the memory budget.

A profile looks like:

    name = "strix-halo-128gb"
    memory_budget_gb = 96          # what the models may use; the rest is left to the OS and apps
    max_loaded_models = 4          # passed to `lemonade config set max_loaded_models=N`
    router_name = "user.Benchwright"

    [lemonade]
    base = "http://localhost:13305"   # no /v1
    api_key_env = "LEMONADE_API_KEY"  # optional bearer token
    llamacpp_backend = "auto"         # optional: auto, rocm, vulkan, metal, cpu, ... (passed on /load)

    [roles.general]                   # default route: plans, small talk, simple calcs
    model = "Qwen3.5-4B-GGUF"
    size_gb = 3.58
    pinned = true                     # never unloaded in swap mode

Roles: general (the planner), helper (small structured reads), coding (firmware), mechanical (CadQuery code),
pcb (board review), vision (scores renders). A role may reuse another role's model; a role a profile leaves out
falls back to general.

Pick a profile with -p NAME, BENCHWRIGHT_PROFILE, or -p auto, which reads the GPU's memory (the vendor tool on a
discrete card; on an APU such as Strix Halo, the driver's GTT limit or what Lemonade reports) and takes the largest
gpu-*gb profile that fits.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROLES = ("general", "helper", "coding", "mechanical", "pcb", "vision")
REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(__file__).resolve().parent / "configs"   # shipped profiles
USER_CONFIG_DIR = Path.cwd() / "configs"                     # your own profiles win over shipped ones
DEFAULT_PROFILE = "gpu-24gb"   # when no GPU memory can be read; without -p every command picks by GPU memory (auto)


@dataclass
class Role:
    name: str
    model: str
    size_gb: float = 0.0
    pinned: bool = False
    notes: str = ""
    pull: str = ""          # a Hugging Face checkpoint for a user.* model Lemonade doesn't list (lemonade pull)
    license: str = ""


@dataclass
class Profile:
    name: str
    base: str = "http://localhost:13305"
    api_key_env: str | None = "LEMONADE_API_KEY"
    memory_budget_gb: float = 0.0
    max_loaded_models: int = 1
    router_name: str = "user.Benchwright"
    llamacpp_backend: str | None = None
    # Context window sent with every /load, sized so the model and its KV cache fit in the profile's GPU memory.
    # Every published run used 16384.
    ctx_size: int | None = 16384
    roles: dict[str, Role] = field(default_factory=dict)
    path: Path | None = None
    vram_gb: float = 0.0                  # the card size the profile is for (0: not a gpu-*gb profile)
    tested: str = ""                      # "" = picked from published results, untested; else what was measured
    amd: dict = field(default_factory=dict)   # AMD paths: rocm / vulkan backend, NPU helper model

    def model_for(self, role: str) -> str:
        if role not in self.roles:
            role = "general"
        return self.roles[role].model

    def distinct_models(self) -> dict[str, float]:
        """model name -> size in GB, each model once."""
        out: dict[str, float] = {}
        for r in self.roles.values():
            out[r.model] = max(out.get(r.model, 0.0), r.size_gb)
        return out

    def total_gb(self) -> float:
        return round(sum(self.distinct_models().values()), 2)

    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env) if self.api_key_env else None


VRAM_PROFILES = (8, 16, 24, 32, 64, 96)


def lemonade_system_info(base: str | None = None, timeout: float = 3.0) -> dict | None:
    """Lemonade's own report of this machine: its devices (with each GPU's usable memory) and, per llama.cpp
    backend, whether this machine supports it. None when Lemonade does not answer."""
    import json
    import urllib.request
    base = (base or os.environ.get("LEMONADE_BASE") or "http://localhost:13305").rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/v1/system-info", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _is_apu(info: dict | None) -> bool:
    """A GPU that shares system memory (Strix Halo and other APUs): /proc/cpuinfo, or Lemonade's processor name."""
    try:
        if "Ryzen AI Max" in Path("/proc/cpuinfo").read_text():
            return True
    except OSError:
        pass
    return "Ryzen AI Max" in str((info or {}).get("Processor", ""))


def _amdgpu_sysfs_gb(root: Path = Path("/sys/class/drm")) -> float:
    """On Linux, what the amdgpu driver lets the GPU use: its VRAM (on an APU, the BIOS carve-out) or its GTT limit
    (system memory the GPU may map, about half the RAM unless raised with amd-ttm), whichever is larger."""
    best = 0
    for dev in root.glob("card*/device"):
        for name in ("mem_info_vram_total", "mem_info_gtt_total"):
            try:
                best = max(best, int((dev / name).read_text().strip()))
            except (OSError, ValueError):
                continue
    return round(best / 2 ** 30, 1)


def _lemonade_gpu_gb(info: dict | None) -> float:
    """The largest GPU memory Lemonade reports: an integrated GPU's usable share (its dedicated memory or the shared
    memory Windows lets it map), a discrete card's VRAM."""
    best = 0.0
    for kind in ("amd_gpu", "nvidia_gpu"):
        for g in ((info or {}).get("devices") or {}).get(kind) or []:
            if not g.get("available", True):
                continue
            vram = float(g.get("vram_gb") or 0)
            best = max(best, max(vram, float(g.get("virtual_mem_gb") or 0)) if g.get("integrated") else vram)
    return round(best, 1)


def detect_vram_gb(base: str | None = None) -> tuple[float, str]:
    """(GB of GPU memory, how it was found). 0 when nothing could be read."""
    import shutil
    import subprocess

    def run(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            return ""
    if shutil.which("nvidia-smi"):
        mib = [float(x) for x in run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"])
               .split() if x.replace(".", "").isdigit()]
        if mib:
            return round(max(mib) / 1024, 1), "nvidia-smi"
    info = lemonade_system_info(base)
    if _is_apu(info):
        # Strix Halo and other APUs: the GPU's share of system memory is a driver limit, not a fixed fraction
        gb = _amdgpu_sysfs_gb()
        if gb:
            return gb, "amdgpu driver limits (GTT or VRAM carve-out; raise the GTT limit with amd-ttm)"
        gb = _lemonade_gpu_gb(info)
        if gb:
            return gb, "Lemonade's report of the GPU's usable memory"
        try:
            kb = int(Path("/proc/meminfo").read_text().split()[1])
            return round(kb / 2 ** 20 * 0.5, 1), "half the RAM (the default GPU share; raise it with amd-ttm)"
        except (OSError, ValueError, IndexError):
            pass
    if shutil.which("amd-smi"):
        import re as _re
        m = [float(x) for x in _re.findall(r"TOTAL_VRAM:\s*([0-9.]+)\s*MB", run(["amd-smi", "static", "--vram"]))]
        if m:
            return round(max(m) / 1024, 1), "amd-smi"
    if shutil.which("rocm-smi"):
        import re as _re
        b = [float(x) for x in _re.findall(r"Total Memory \(B\):\s*([0-9]+)", run(["rocm-smi", "--showmeminfo",
                                                                               "vram"]))]
        if b:
            return round(max(b) / 2 ** 30, 1), "rocm-smi"
    gb = _lemonade_gpu_gb(info)
    if gb:
        return gb, "Lemonade's report of the GPU's memory"
    return 0.0, "not found"


def auto_profile() -> tuple[str, str]:
    """(profile name, why). Largest gpu-*gb profile whose card size fits, ~0.5 GB slack for the desktop."""
    gb, how = detect_vram_gb()
    if not gb:
        return DEFAULT_PROFILE, f"GPU memory not found, using {DEFAULT_PROFILE}"
    fit = [v for v in VRAM_PROFILES if v <= gb + 0.5]
    name = f"gpu-{fit[-1]}gb" if fit else "gpu-8gb"
    return name, f"{gb:g} GB from {how}: {name}"


def profile_path(name_or_path: str | os.PathLike | None) -> Path:
    if name_or_path is None:
        name_or_path = os.environ.get("BENCHWRIGHT_PROFILE", "auto")   # no -p: the profile that fits this GPU
    if str(name_or_path) == "auto":
        name_or_path = auto_profile()[0]
    p = Path(name_or_path)
    if p.suffix == ".toml" and p.exists():
        return p
    for d in (USER_CONFIG_DIR, CONFIG_DIR):
        cand = d / f"{name_or_path}.toml"
        if cand.exists():
            return cand
    names = sorted({x.stem for d in (USER_CONFIG_DIR, CONFIG_DIR) for x in d.glob("*.toml")})
    raise FileNotFoundError(f"no profile {name_or_path!r}; available: {', '.join(names)}")


def _ctx_size(v) -> int | None:
    """0 or "server" leaves the context to Lemonade's own setting."""
    if v in (None, "", "server"):
        return None
    n = int(v)
    return n if n > 0 else None


TEXT_ROLES = ("general", "helper", "coding", "mechanical", "pcb")


def with_model_override(roles: dict[str, Role], name: str) -> tuple[dict[str, Role], str]:
    """BENCHWRIGHT_MODEL (or -m): one Lemonade model plays every text role on top of the profile, e.g. a bigger
    Qwen3.6-35B-A3B on a card the profile sized for 4B. BENCHWRIGHT_VISION_MODEL does the same for the vision role
    (the profile's vision model stays otherwise, since many large text models can't read images)."""
    text, vision = os.environ.get("BENCHWRIGHT_MODEL", "").strip(), os.environ.get("BENCHWRIGHT_VISION_MODEL", "").strip()
    if not text and not vision:
        return roles, name
    out = dict(roles)
    for r in (TEXT_ROLES if text else ()):
        out[r] = Role(r, text, 0.0, False, "BENCHWRIGHT_MODEL override")
    if vision:
        out["vision"] = Role("vision", vision, 0.0, False, "BENCHWRIGHT_VISION_MODEL override")
    elif text and "vision" not in roles:
        out["vision"] = Role("vision", roles["general"].model, roles["general"].size_gb, False,
                             "the profile's general model, kept for vision")
    return out, f"{name}+{text or vision}"


def load_profile(name_or_path: str | os.PathLike | None = None) -> Profile:
    path = profile_path(name_or_path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    lem = data.get("lemonade", {})
    roles: dict[str, Role] = {}
    for rname, r in data.get("roles", {}).items():
        if rname not in ROLES:
            raise ValueError(f"{path.name}: unknown role {rname!r} (roles: {', '.join(ROLES)})")
        roles[rname] = Role(rname, r["model"], float(r.get("size_gb", 0)), bool(r.get("pinned", False)),
                            r.get("notes", ""), r.get("pull", ""), r.get("license", ""))
    if "general" not in roles:
        raise ValueError(f"{path.name}: a 'general' role is required (it is the router's default_model)")
    roles, name = with_model_override(roles, data.get("name", path.stem))
    prof = Profile(
        name=name,
        base=os.environ.get("LEMONADE_BASE", lem.get("base", "http://localhost:13305")).rstrip("/"),
        api_key_env=lem.get("api_key_env", "LEMONADE_API_KEY"),
        memory_budget_gb=float(data.get("memory_budget_gb", 0)),
        max_loaded_models=int(data.get("max_loaded_models", 1)),
        router_name=data.get("router_name", "user.Benchwright"),
        llamacpp_backend=os.environ.get("BENCHWRIGHT_LLAMACPP_BACKEND", lem.get("llamacpp_backend")) or None,
        ctx_size=_ctx_size(os.environ.get("BENCHWRIGHT_CTX_SIZE", data.get("ctx_size", lem.get("ctx_size", 16384)))),
        roles=roles,
        path=path,
        vram_gb=float(data.get("vram_gb", 0)),
        tested=data.get("tested", ""),
        amd=data.get("amd", {}),
    )
    if prof.memory_budget_gb and prof.max_loaded_models != 1 and prof.total_gb() > prof.memory_budget_gb:
        # Not an error: swap mode unloads to stay in budget. Router mode relies on Lemonade's LRU eviction.
        pass
    return prof


BACKEND_ORDER = ("cuda", "rocm", "vulkan", "metal", "cpu")    # the first this machine supports is used


def resolve_backend(profile: "Profile", info: dict | None = None) -> str | None:
    """llama.cpp backend for /load: the profile's own unless it says auto. Otherwise Lemonade says which backends
    this machine supports (`lemonade backends`, /api/v1/system-info): the first of CUDA, ROCm, Vulkan, Metal, CPU that
    it reports installed or installable. ROCm's tools install fine next to cards ROCm does not run on (the RX 5000
    series), so their presence decides nothing. Without Lemonade's answer: CUDA on NVIDIA, Vulkan on AMD (it runs on
    every Radeon and on Strix Halo), Metal on macOS."""
    import platform
    import shutil
    b = (profile.llamacpp_backend or "auto").lower()
    if b != "auto":
        return b
    info = info if info is not None else lemonade_system_info(profile.base)
    states = ((((info or {}).get("recipes") or {}).get("llamacpp") or {}).get("backends") or {})
    if states:
        usable = [k for k in BACKEND_ORDER if (states.get(k) or {}).get("state") in ("installed", "installable")]
        if usable:
            pick = usable[0]
            if pick == "rocm":
                return profile.amd.get("backend_rocm", "rocm")
            if pick == "vulkan" and "rocm" not in usable:
                return profile.amd.get("backend_other", "vulkan")
            return pick
    if shutil.which("nvidia-smi"):
        return "cuda"
    amd = bool(shutil.which("amd-smi") or shutil.which("rocm-smi") or shutil.which("hipinfo"))
    try:
        amd = amd or "Ryzen AI" in Path("/proc/cpuinfo").read_text()
    except OSError:
        pass
    if amd or platform.system() == "Windows" and "AMD" in platform.processor():
        return profile.amd.get("backend_other", "vulkan")
    if platform.system() == "Darwin":
        return "metal"
    return None


def with_npu_helper(profile: "Profile") -> "Profile":
    """Ryzen AI NPU: the helper role moves to the NPU model the profile names, freeing GPU memory (Windows)."""
    npu = profile.amd.get("npu_helper")
    if npu:
        profile.roles["helper"] = Role("helper", npu, float(profile.amd.get("npu_helper_gb", 0)), False,
                                       "on the Ryzen AI NPU (ryzenai-llm)")
    return profile
