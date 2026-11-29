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

Pick a profile with -p NAME, BENCHWRIGHT_PROFILE, or -p auto, which reads the GPU's memory (amd-smi / rocm-smi,
the vendor tool on other GPUs, or unified memory on an APU) and takes the largest gpu-*gb profile that fits.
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
DEFAULT_PROFILE = "gpu-24gb"   # the 24 GB specialist mix: same checks passed as the single 27B, twice as fast; -p auto picks by GPU memory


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
    # Context window sent with every /load. Lemonade's own default (ctx_size = -1) loads the model's full window
    # (187,800 tokens for Qwen3.5-4B), whose KV cache spills out of an 8 GB card into system RAM and runs ~4x slower.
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


def detect_vram_gb() -> tuple[float, str]:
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
    try:                                  # Strix Halo and other APUs: the GPU shares system memory
        cpu = Path("/proc/cpuinfo").read_text()
        if "Ryzen AI Max" in cpu:
            kb = int(Path("/proc/meminfo").read_text().split()[1])
            return round(kb / 2 ** 20 * 0.75, 1), "unified memory (75 % of RAM)"
    except (OSError, ValueError, IndexError):
        pass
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
        name_or_path = os.environ.get("BENCHWRIGHT_PROFILE", DEFAULT_PROFILE)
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


def resolve_backend(profile: "Profile") -> str | None:
    """llama.cpp backend for /load: the profile's own unless it says auto; on AMD, ROCm where the ROCm tools are
    installed, else Vulkan (works on every Radeon and on Strix Halo under Windows); other GPUs get their vendor backend."""
    import platform
    import shutil
    b = (profile.llamacpp_backend or "auto").lower()
    if b != "auto":
        return b
    if shutil.which("nvidia-smi"):
        return "cuda"
    amd = bool(shutil.which("amd-smi") or shutil.which("rocm-smi") or shutil.which("hipinfo"))
    try:
        amd = amd or "Ryzen AI" in Path("/proc/cpuinfo").read_text()
    except OSError:
        pass
    if amd or platform.system() == "Windows" and "AMD" in platform.processor():
        rocm = bool(shutil.which("rocm-smi") or shutil.which("hipinfo"))
        return profile.amd.get("backend_rocm", "rocm") if rocm else profile.amd.get("backend_other", "vulkan")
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
