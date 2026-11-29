"""Run untrusted code at Windows' Low integrity level, so the filesystem is read-only to it (SECURITY_FIXES 1b).

Why: the Phase-1 sandbox (sandbox_compat) runs LLM-written part code as the owner's own user. Without this, that code
can write anything the owner can, for example:
  - FORGE_HOME/jobs.db, which holds forge's cad_waive ledger (job.meta['waivers']), the one thing cadforge trusts
    to apply a waiver;
  - node.yaml, pipeline/state.json, freeze.json and checks.json, which _resumable trusts to skip a stage;
  - the repo's own source.

What Low integrity gives:
  - Windows' no-write-up policy refuses every write to an object labelled above Low. A file or directory without a
    label counts as Medium. FORGE_HOME, the repo, the venv and the profile are therefore read-only to the code. It
    cannot create, overwrite, delete, rename or re-ACL a file there, and it cannot make a junction or hard link
    that points there.
  - The same policy covers the registry outside HKCU\\Software\\AppDataLow and every Medium process: no OpenProcess
    for memory read/write, no window messages to them.
  - The workdir is labelled Low (inheritable) before anything is written into it. So the code can write in its
    workdir, and only where some Low label already allows writing (for example %USERPROFILE%\\AppData\\LocalLow).
  - Limits: the code can still READ what the owner can read, and it still has the network.

How the code is started: `python -I -m cadforge.loop.lowintegrity <argv...>`. This launcher is trusted code. It
does these steps in order:
  1. it lowers its own token to Low, before anything else;
  2. it checks that the token is now Low;
  3. it runs argv, which inherits the Low token;
  4. it exits with argv's exit code.
If it cannot drop to Low, it runs nothing and exits with LAUNCH_REFUSED.

The functions are plain stdlib (ctypes) and keep no state, so they can be ported to hx unchanged. main() lowers the
process that calls it. Only the launcher process may call it, never a test or the daemon."""
from __future__ import annotations

import os
import subprocess
import sys

LOW_LABEL_SDDL = "S:(ML;OICI;NW;;;LW)"      # Low, inherited by files (OI) and dirs (CI), no-write-up
LOW_SID = "S-1-16-4096"
LOW_RID = 0x1000
MEDIUM_RID = 0x2000
LAUNCH_REFUSED = 125                        # the launcher ran nothing (it could not drop to Low, or no argv)

_TOKEN_QUERY = 0x0008
_TOKEN_ADJUST_DEFAULT = 0x0080
_TOKEN_INTEGRITY_LEVEL = 25                 # TOKEN_INFORMATION_CLASS.TokenIntegrityLevel
_SE_GROUP_INTEGRITY = 0x00000020
_LABEL_SECURITY_INFORMATION = 0x00000010
_SDDL_REVISION_1 = 1


def supported() -> bool:
    """True where this mechanism exists (Windows)."""
    return os.name == "nt"


def _api():
    import ctypes
    from ctypes import wintypes as w

    class SidAndAttributes(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", w.DWORD)]

    class TokenMandatoryLabel(ctypes.Structure):
        _fields_ = [("Label", SidAndAttributes)]

    a = ctypes.WinDLL("advapi32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    vp, pvp = ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    a.OpenProcessToken.argtypes = (w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE))
    a.OpenProcessToken.restype = w.BOOL
    a.ConvertStringSidToSidW.argtypes = (w.LPCWSTR, pvp)
    a.ConvertStringSidToSidW.restype = w.BOOL
    a.GetLengthSid.argtypes = (vp,)
    a.GetLengthSid.restype = w.DWORD
    a.SetTokenInformation.argtypes = (w.HANDLE, ctypes.c_int, vp, w.DWORD)
    a.SetTokenInformation.restype = w.BOOL
    a.GetTokenInformation.argtypes = (w.HANDLE, ctypes.c_int, vp, w.DWORD, ctypes.POINTER(w.DWORD))
    a.GetTokenInformation.restype = w.BOOL
    a.GetSidSubAuthorityCount.argtypes = (vp,)
    a.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    a.GetSidSubAuthority.argtypes = (vp, w.DWORD)
    a.GetSidSubAuthority.restype = ctypes.POINTER(w.DWORD)
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = (w.LPCWSTR, w.DWORD, pvp,
                                                                        ctypes.POINTER(w.DWORD))
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = w.BOOL
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = (vp, w.DWORD, w.DWORD, pvp,
                                                                        ctypes.POINTER(w.ULONG))
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = w.BOOL
    a.SetFileSecurityW.argtypes = (w.LPCWSTR, w.DWORD, vp)
    a.SetFileSecurityW.restype = w.BOOL
    a.GetFileSecurityW.argtypes = (w.LPCWSTR, w.DWORD, vp, w.DWORD, ctypes.POINTER(w.DWORD))
    a.GetFileSecurityW.restype = w.BOOL
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = (w.HANDLE,)
    k.LocalFree.argtypes = (vp,)
    k.LocalFree.restype = vp
    return ctypes, w, a, k, TokenMandatoryLabel


def _own_token(access: int):
    ctypes, w, a, k, _ = _api()
    h = w.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), access, ctypes.byref(h)):
        raise ctypes.WinError(ctypes.get_last_error())
    return h


def token_integrity() -> int:
    """The integrity RID of this process's token (LOW_RID 0x1000, MEDIUM_RID 0x2000, high 0x3000, ...)."""
    ctypes, w, a, k, Tml = _api()
    h = _own_token(_TOKEN_QUERY)
    try:
        n = w.DWORD()
        a.GetTokenInformation(h, _TOKEN_INTEGRITY_LEVEL, None, 0, ctypes.byref(n))
        buf = ctypes.create_string_buffer(max(n.value, ctypes.sizeof(Tml)))
        if not a.GetTokenInformation(h, _TOKEN_INTEGRITY_LEVEL, buf, len(buf), ctypes.byref(n)):
            raise ctypes.WinError(ctypes.get_last_error())
        sid = Tml.from_buffer(buf).Label.Sid
        count = a.GetSidSubAuthorityCount(sid)[0]
        return int(a.GetSidSubAuthority(sid, count - 1)[0])
    finally:
        k.CloseHandle(h)


def lower_integrity() -> int:
    """Lower THIS process's token to Low (a process may lower, never raise, its own level). Returns the level now
    in effect. Every process it starts afterwards inherits the Low token."""
    ctypes, w, a, k, Tml = _api()
    h = _own_token(_TOKEN_QUERY | _TOKEN_ADJUST_DEFAULT)
    sid = ctypes.c_void_p()
    try:
        if not a.ConvertStringSidToSidW(LOW_SID, ctypes.byref(sid)):
            raise ctypes.WinError(ctypes.get_last_error())
        tml = Tml()
        tml.Label.Sid = sid
        tml.Label.Attributes = _SE_GROUP_INTEGRITY
        if not a.SetTokenInformation(h, _TOKEN_INTEGRITY_LEVEL, ctypes.byref(tml),
                                     ctypes.sizeof(tml) + a.GetLengthSid(sid)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if sid:
            k.LocalFree(sid)
        k.CloseHandle(h)
    return token_integrity()


def label_low(path: str | os.PathLike) -> None:
    """Give `path` (the sandbox workdir) a Low mandatory label that files and subdirectories created in it later
    inherit. Only the object itself is changed: nothing already inside it is walked or relabelled."""
    ctypes, w, a, k, _ = _api()
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(LOW_LABEL_SDDL, _SDDL_REVISION_1,
                                                                   ctypes.byref(sd), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not a.SetFileSecurityW(os.fspath(path), _LABEL_SECURITY_INFORMATION, sd):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k.LocalFree(sd)


def label_of(path: str | os.PathLike) -> str:
    """The mandatory label of `path` as SDDL ('' when it has none, which Windows treats as Medium)."""
    ctypes, w, a, k, _ = _api()
    n = w.DWORD()
    a.GetFileSecurityW(os.fspath(path), _LABEL_SECURITY_INFORMATION, None, 0, ctypes.byref(n))
    buf = ctypes.create_string_buffer(max(n.value, 64))
    if not a.GetFileSecurityW(os.fspath(path), _LABEL_SECURITY_INFORMATION, buf, len(buf), ctypes.byref(n)):
        raise ctypes.WinError(ctypes.get_last_error())
    out = ctypes.c_void_p()
    if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(buf, _SDDL_REVISION_1,
                                                                   _LABEL_SECURITY_INFORMATION,
                                                                   ctypes.byref(out), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.wstring_at(out.value) if out.value else ""
    finally:
        k.LocalFree(out)


def launcher_argv(argv: list[str], python: str | None = None) -> list[str]:
    """`argv` wrapped in the launcher: the trusted interpreter (`python -I`, so neither the workdir nor PYTHON* vars
    are on its path) drops to Low and then runs argv."""
    return [python or sys.executable, "-I", "-m", "cadforge.loop.lowintegrity", *argv]


def main(argv: list[str] | None = None) -> int:
    """The launcher. It lowers the CALLING process, so only `python -m cadforge.loop.lowintegrity` may call it."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not supported():
        print("[sandbox] lowintegrity: Windows only; nothing was run", file=sys.stderr)
        return LAUNCH_REFUSED
    if not argv:
        print("[sandbox] lowintegrity: no command given; nothing was run", file=sys.stderr)
        return LAUNCH_REFUSED
    try:
        level = lower_integrity()
    except OSError as e:
        print(f"[sandbox] could not drop to low integrity ({e}); nothing was run", file=sys.stderr)
        return LAUNCH_REFUSED
    if level > LOW_RID:
        print(f"[sandbox] the token is still at integrity {level:#x}, not Low; nothing was run", file=sys.stderr)
        return LAUNCH_REFUSED
    try:
        return subprocess.call(argv, stdin=subprocess.DEVNULL, stdout=1, stderr=2)
    except OSError as e:
        print(f"[sandbox] could not start {argv[0]!r}: {e}", file=sys.stderr)
        return LAUNCH_REFUSED


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    sys.stderr.flush()
    if not supported():
        sys.exit(rc)
    import ctypes
    _k32 = ctypes.WinDLL("kernel32")
    _k32.ExitProcess.argtypes = (ctypes.c_uint,)
    _k32.ExitProcess(rc & 0xFFFFFFFF)                           # an NTSTATUS exit code (0xC0000005) stays intact
