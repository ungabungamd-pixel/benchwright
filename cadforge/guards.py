"""Security guards for files that cross a trust boundary (SECURITY_TODO.md #4, #5, #6). Plain functions, standard
library only (no pydantic, cadquery, numpy or trimesh), so the stdlib port of forge can reuse them unchanged; the
framework code (pydantic validators, the export loop, fcrun, the 3MF reader) only calls into here.

#4 names -> paths    safe_name / safe_spec validate a name read from a file (interface.json) BEFORE it is used;
                     contained_path joins one name under a base dir and refuses anything that resolves outside it.
#5 sandbox outputs   read_regular_file / copy_out_regular_file take a file the sandboxed process wrote and refuse a
                     symlink, a junction, a hard link to another file, a non-regular file, a path that resolves
                     outside the sandbox workdir, and a destination that is a symlink. Bytes are copied into a fresh
                     file (never a rename of whatever the staged name points to). A path is first checked LEXICALLY
                     (no filesystem access, so a UNC path named by sandbox output never makes the host authenticate
                     over SMB), every directory below the root is lstat-ed (a planted link is refused, never
                     followed), and the decision is taken on the OPENED file: its real path (from the handle) must
                     be inside the root and it must be the file that was checked, so swapping out/ for a junction
                     between the checks and the open (a sandbox process still running) cannot smuggle a host file
                     out. sandbox_file validates a path that sandbox output (a manifest) names.
#6 mesh expansion    expanded_totals computes how big a component tree (3MF objects -> components -> objects ...)
                     becomes once flattened, per object ONCE (memoized), so 16 levels x 10 components costs 160
                     steps, not 10**16; check_mesh_budget refuses totals over MeshLimits.
#6 XML               parse_xml streams an untrusted XML part through expat with every DTD / entity declaration
                     refused AT THE PARSER (whatever the encoding: a byte regex is blind to UTF-16), only UTF-8 /
                     UTF-16 allowed (OPC), and the elements counted as they are parsed.
#6 check work        CheckBudget bounds what one `cadforge check` measures after loading (solids, triangles and the
                     thin-wall ray x triangle work), so a file inside the loader's budget cannot exhaust memory or
                     CPU in the measurement that follows.
"""
from __future__ import annotations

import os
import re
import secrets
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

# one path component: letters, digits, '_', '.', '-' (no separators, no drive colon, no NUL, never only dots)
SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
# BOM spec / fixed-ref id (ISO4762-M3, CNCK-M3x5.7, pcb:carrier): the same alphabet plus ':' (never a path)
SAFE_SPEC_RE = re.compile(r"^[A-Za-z0-9_.:-]+$")


class UnsafePath(ValueError):
    """A name, path or sandbox output that would leave its directory (or is not the plain file it claims to be)."""


# --------------------------------------------------------------------------------------------- #4 names -> paths
def safe_name(name: object, what: str = "name") -> str:
    """`name` if it is ONE safe path component, else UnsafePath. Rejects '', '.', '..', '...', separators ('/', '\\'),
    drive letters, absolute paths and every character outside [A-Za-z0-9_.-]."""
    if not isinstance(name, str) or not SAFE_NAME_RE.match(name) or set(name) == {"."}:
        raise UnsafePath(f"unsafe {what} {name!r}: must match {SAFE_NAME_RE.pattern} and not be only dots")
    return name


def safe_spec(spec: object, what: str = "spec") -> str:
    """`spec` if it is a plain id (SAFE_SPEC_RE, not only dots), else UnsafePath."""
    if not isinstance(spec, str) or not SAFE_SPEC_RE.match(spec) or set(spec) == {"."}:
        raise UnsafePath(f"unsafe {what} {spec!r}: must match {SAFE_SPEC_RE.pattern} and not be only dots")
    return spec


def is_inside(path: Path | str, base: Path | str) -> bool:
    """True if `path` RESOLVED (symlinks / junctions followed) is `base` resolved or below it."""
    b = Path(base).resolve()
    p = Path(path).resolve()
    return p == b or b in p.parents


def contained_path(base: Path | str, filename: str) -> Path:
    """base / filename, refused (UnsafePath) unless filename is one safe component AND the resolved result stays
    inside the resolved base (a planted symlink at base/filename that points outside is refused too). Returns the
    unresolved joined path, so callers keep their relative paths."""
    safe_name(filename, "file name")
    p = Path(base) / filename
    if not is_inside(p, base) or Path(base).resolve() == p.resolve():
        raise UnsafePath(f"{filename!r} resolves outside {base}")
    return p


# --------------------------------------------------------------------------------------------- #5 sandbox outputs
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_O_BIN = getattr(os, "O_BINARY", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)         # a FIFO swapped in after the lstat must not block the open
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
# POSIX: open every component relative to its parent's fd with O_NOFOLLOW, so no link is followed even in a race
_DIRFD_WALK = bool(_O_NOFOLLOW and _O_DIRECTORY and os.open in os.supports_dir_fd)


def _abs_norm(p: Path | str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(os.fspath(p))))


def lexically_inside(path: Path | str, root: Path | str) -> bool:
    r"""True if `path`, normalized WITHOUT touching the filesystem ('..' collapsed, a relative path taken from the
    cwd), is `root` or below it. A UNC or device path (\\host\share\x, \\?\..., \\.\...) is never inside a local
    root, and since nothing is opened or stat-ed, naming one costs no SMB authentication."""
    s = os.fspath(path)
    if not isinstance(s, str) or not s or "\x00" in s:
        return False
    p, r = _abs_norm(s), _abs_norm(root)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def _is_link(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE)


def _rel_parts(path: Path | str, root: Path | str) -> list[str]:
    """Components of `path` below `root` (lexical; `path` must be lexically inside `root`)."""
    rel = os.path.relpath(os.path.normpath(os.path.abspath(path)), os.path.normpath(os.path.abspath(root)))
    return [] if rel == os.curdir else rel.split(os.sep)


def _fd_real_path(fd: int) -> str | None:
    """The real path of the OPEN file `fd` (every link resolved, as the kernel sees the handle), or None when this
    platform cannot tell. Windows: GetFinalPathNameByHandleW; Linux: /proc/self/fd; macOS: F_GETPATH."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        fn = k32.GetFinalPathNameByHandleW
        fn.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
        fn.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(32768)
        try:
            n = fn(wintypes.HANDLE(msvcrt.get_osfhandle(fd)), buf, len(buf), 0)   # NORMALIZED | VOLUME_NAME_DOS
        except OSError:
            return None
        if not n or n >= len(buf):
            return None
        p = buf.value
        if p.startswith("\\\\?\\UNC\\"):
            return "\\\\" + p[8:]
        return p[4:] if p.startswith("\\\\?\\") else p
    if os.path.isdir("/proc/self/fd"):
        try:
            return os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            return None
    if sys.platform == "darwin":
        import fcntl
        try:
            b = fcntl.fcntl(fd, getattr(fcntl, "F_GETPATH", 50), b"\0" * 1024)
            return os.fsdecode(b.split(b"\0", 1)[0])
        except OSError:
            return None
    return None


def _plain_file_stat(path: Path, root: Path) -> os.stat_result:
    """lstat of a sandbox-written file that must be a plain regular file inside root, else UnsafePath. Nothing on
    the way is followed: the path must be LEXICALLY inside root (checked before any filesystem access), root must
    be a real directory, and so must every directory between root and the file (a symlink / junction there is
    refused, not followed)."""
    if not lexically_inside(path, root) or _abs_norm(path) == _abs_norm(root):
        raise UnsafePath(f"{Path(path).name}: {str(path)[:200]!r} is outside the sandbox workdir {root}: refused")
    try:
        rs = os.lstat(root)
    except OSError:
        raise UnsafePath(f"sandbox workdir {root} not found") from None
    if _is_link(rs) or not stat.S_ISDIR(rs.st_mode):
        raise UnsafePath(f"sandbox workdir {root} is a link or not a directory: refused")
    cur = Path(root)
    for comp in _rel_parts(path, root)[:-1]:
        cur = cur / comp
        try:
            ds = os.lstat(cur)
        except FileNotFoundError:
            raise UnsafePath(f"{path.name}: not found") from None
        if _is_link(ds) or not stat.S_ISDIR(ds.st_mode):
            raise UnsafePath(f"{path.name}: {comp}{os.sep} on the way is a link / junction or not a directory (it "
                             f"could lead outside the sandbox workdir {root}): refused")
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise UnsafePath(f"{path.name}: not found") from None
    if not stat.S_ISREG(st.st_mode):
        raise UnsafePath(f"{path.name}: not a regular file (symlink, directory or device): refused")
    if getattr(st, "st_file_attributes", 0) & _REPARSE:
        raise UnsafePath(f"{path.name}: is a reparse point (symlink / junction): refused")
    if st.st_nlink != 1:
        raise UnsafePath(f"{path.name}: has {st.st_nlink} hard links (another name for a file outside the "
                         "sandbox): refused")
    if not is_inside(path, root) or Path(path).resolve() == Path(root).resolve():
        raise UnsafePath(f"{path.name}: resolves outside the sandbox workdir {root}: refused")
    return st


def _os_open_beneath(path: Path, root: Path) -> int:
    """Open `path` read-only. POSIX (dir_fd): component by component from root with O_NOFOLLOW, so a link swapped
    in anywhere on the way is never followed. Windows: by path; _open_plain then checks the handle's real path."""
    flags = os.O_RDONLY | _O_BIN | _O_NONBLOCK | _O_NOFOLLOW
    if not _DIRFD_WALK:
        return os.open(path, flags)
    parts = _rel_parts(path, root)
    dfd = os.open(root, os.O_RDONLY | _O_DIRECTORY)
    try:
        for comp in parts[:-1]:
            nfd = os.open(comp, os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW, dir_fd=dfd)
            os.close(dfd)
            dfd = nfd
        return os.open(parts[-1], flags, dir_fd=dfd)
    finally:
        os.close(dfd)


def _open_plain(path: Path, root: Path) -> int:
    """fd of `path` opened read-only after _plain_file_stat, then judged on the OPENED file, not on the path: it
    must be the same regular, single-link file that was lstat-ed, and its real path (from the handle: the kernel
    resolved every link) must be inside root. So a swap between the checks and the open is refused - of the final
    name, AND of an intermediate directory (out/ turned into a junction to a host dir at lstat time, back into a
    real dir for the resolve check and into the junction again for the open, by a sandbox process still running:
    lstat and fstat then both see the host file, but its real path is outside root)."""
    if "\x00" in os.fspath(path):
        raise UnsafePath(f"{str(path)[:80]!r}: NUL in a path: refused")
    path = Path(os.path.normpath(os.path.abspath(path)))       # lexical only: no 'x/..' left for the OS to follow
    st = _plain_file_stat(path, root)
    try:
        fd = _os_open_beneath(path, root)
    except OSError as e:                           # ELOOP / ENOTDIR / ENOENT: something was swapped after the lstat
        raise UnsafePath(f"{path.name}: cannot be opened as a plain file ({e.strerror}): refused") from None
    try:
        fs = os.fstat(fd)
        if not stat.S_ISREG(fs.st_mode) or (fs.st_dev, fs.st_ino) != (st.st_dev, st.st_ino) or fs.st_nlink != 1:
            raise UnsafePath(f"{path.name}: changed between the check and the open: refused")
        real = _fd_real_path(fd)
        if real is None and not _DIRFD_WALK:
            raise UnsafePath(f"{path.name}: the real path of the opened file cannot be verified here: refused")
        if real is not None and not lexically_inside(real, os.path.realpath(root)):
            raise UnsafePath(f"{path.name}: the opened file is {real[:200]!r}, outside the sandbox workdir {root} "
                             "(a link or junction was swapped in on the way): refused")
    except BaseException:
        os.close(fd)
        raise
    return fd


def sandbox_file(name: object, root: Path | str) -> Path:
    """A path that sandbox OUTPUT names (e.g. the 'brep' entry of a manifest the sandboxed process wrote), as a
    Path, only if it is a string that lies lexically inside root: checked before any filesystem access, so a UNC,
    device or absolute host path is refused without being touched. Read it with read_regular_file(path, root)."""
    if not isinstance(name, str) or not name or "\x00" in name:
        raise UnsafePath(f"sandbox output names a non-path {str(name)[:80]!r}: refused")
    p = Path(name) if os.path.isabs(name) else Path(root) / name
    if not lexically_inside(p, root) or _abs_norm(p) == _abs_norm(root):
        raise UnsafePath(f"sandbox output names {name[:200]!r}, outside the sandbox workdir {root}: refused")
    return p


def read_regular_file(path: Path | str, root: Path | str, max_bytes: int = 64 * 1024 ** 2) -> bytes:
    """Bytes of a sandbox-written file (see _plain_file_stat), at most max_bytes (UnsafePath beyond)."""
    path, root = Path(path), Path(root)
    fd = _open_plain(path, root)
    try:
        chunks, n = [], 0
        while True:
            b = os.read(fd, 1 << 20)
            if not b:
                break
            n += len(b)
            if n > max_bytes:
                raise UnsafePath(f"{path.name}: larger than {max_bytes} bytes: refused")
            chunks.append(b)
        return b"".join(chunks)
    finally:
        os.close(fd)


def copy_out_regular_file(staged: Path | str, dest: Path | str, root: Path | str) -> Path:
    """Copy a file the sandbox wrote (`staged`, which must be a plain regular file inside `root`) to `dest`.
    The bytes go into a fresh temp file next to dest (O_EXCL) which then replaces dest; a dest that is a symlink
    (or not a regular file) is refused. The staged name is never renamed or followed."""
    staged, dest, root = Path(staged), Path(dest), Path(root)
    fd = _open_plain(staged, root)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(dest):
            dl = os.lstat(dest)
            if not stat.S_ISREG(dl.st_mode) or getattr(dl, "st_file_attributes", 0) & _REPARSE:
                raise UnsafePath(f"destination {dest} is a symlink or not a regular file: refused")
        tmp = dest.parent / f".{dest.name}.{secrets.token_hex(8)}.part"
        out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BIN | _O_NOFOLLOW, 0o644)
        try:
            with os.fdopen(out, "wb") as fh:
                while True:
                    b = os.read(fd, 1 << 20)
                    if not b:
                        break
                    fh.write(b)
            os.replace(tmp, dest)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    finally:
        os.close(fd)
    return dest


# --------------------------------------------------------------------------------------------- #6 mesh expansion
@dataclass(frozen=True)
class MeshLimits:
    """Budget for a component tree once it is flattened (all build items of a file together)."""
    triangles: int = 5_000_000
    vertices: int = 5_000_000
    instances: int = 10_000        # placed objects: build items + every component reference, all levels
    depth: int = 16                # component nesting below a build item


def expanded_totals(roots: Iterable[str], own: Callable[[str], tuple[int, int]],
                    components: Callable[[str], list[str]], *, max_depth: int = 16) -> dict[str, int]:
    """Totals after flattening every root: {'instances', 'vertices', 'triangles', 'depth'}.
    own(oid) -> (vertices, triangles) of the object's own mesh; components(oid) -> the object ids it references
    (one entry per reference, repeats count). Each object is visited once (memoized), and nothing is expanded, so a
    "billion laughs" tree is measured in O(objects + references). A cycle or nesting deeper than max_depth is
    UnsafePath; own/components may raise for an unknown object id."""
    memo: dict[str, tuple[int, int, int, int]] = {}      # oid -> (instances, vertices, triangles, height)
    active: set[str] = set()

    def visit(oid: str, depth: int) -> tuple[int, int, int, int]:
        if depth > max_depth:
            raise UnsafePath(f"3MF: component nesting deeper than {max_depth}")
        if oid in memo:
            r = memo[oid]
            if depth + r[3] > max_depth:
                raise UnsafePath(f"3MF: component nesting deeper than {max_depth}")
            return r
        if oid in active:
            raise UnsafePath(f"3MF: component cycle through object {oid}")
        active.add(oid)
        nv, nt = own(oid)
        inst, height = 1, 0
        for c in components(oid):
            ci, cv, ct, ch = visit(c, depth + 1)
            inst, nv, nt, height = inst + ci, nv + cv, nt + ct, max(height, ch + 1)
        active.discard(oid)
        memo[oid] = (inst, nv, nt, height)
        return memo[oid]

    tot = {"instances": 0, "vertices": 0, "triangles": 0, "depth": 0}
    for r in roots:
        i, v, t, h = visit(r, 0)
        tot["instances"] += i
        tot["vertices"] += v
        tot["triangles"] += t
        tot["depth"] = max(tot["depth"], h)
    return tot


def check_mesh_budget(totals: dict[str, int], limits: MeshLimits = MeshLimits(), what: str = "3MF") -> None:
    """UnsafePath naming the first dimension of `totals` (expanded instances / vertices / triangles) over limits."""
    for key in ("instances", "vertices", "triangles"):
        cap = getattr(limits, key)
        if totals.get(key, 0) > cap:
            raise UnsafePath(f"{what}: expands to {totals[key]:,} {key} once every component is placed "
                             f"(budget {cap:,}): refused, not expanded")


# --------------------------------------------------------------------------------------------- #6 XML
# OPC (the 3MF container): an XML part is UTF-8 or UTF-16. Any other declared encoding is refused, so the cheap byte
# pre-checks a caller may run (a '<' count, a '<!DOCTYPE' regex) stay meaningful - but the parser-level refusals in
# parse_xml below never depend on them.
XML_ENCODINGS = frozenset({"utf-8", "utf8", "utf-16", "utf16", "utf-16le", "utf-16be", "us-ascii", "ascii"})
_XML_CHUNK = 1 << 20


def parse_xml(data: bytes, start: Callable[[str, dict], None], end: Callable[[str], None] | None = None, *,
              max_elements: int, max_depth: int = 256, what: str = "XML") -> int:
    """Stream untrusted XML bytes through expat (stdlib), calling start(local_tag, attrs) and end(local_tag) per
    element (namespace stripped, as `tag.rsplit('}', 1)[-1]`). Nothing is kept by this function: the callbacks build
    only what they need. Refused with UnsafePath AT THE PARSER, whatever the encoding (a byte regex never sees a
    UTF-16 '<!DOCTYPE'): a DOCTYPE (so no internal entity can expand into elements, and no external entity is ever
    resolved), any entity / notation declaration, an encoding other than XML_ENCODINGS, more than max_elements
    elements (counted as they are parsed) and nesting deeper than max_depth. The exception stops expat at once.
    Malformed XML is ValueError; an exception raised by a callback propagates unchanged. Returns the element count."""
    import xml.parsers.expat as expat
    p = expat.ParserCreate(namespace_separator="}")
    count = depth = 0

    def refuse_dtd(*_a):
        raise UnsafePath(f"{what}: DTD / entity declarations are not allowed (refused at the parser, not expanded)")

    def xml_decl(_version, encoding, _standalone):
        if encoding is not None and encoding.strip().lower() not in XML_ENCODINGS:
            raise UnsafePath(f"{what}: XML encoding {encoding[:40]!r} refused (UTF-8 or UTF-16 only)")

    def on_start(name, attrs):
        nonlocal count, depth
        count += 1
        depth += 1
        if count > max_elements:
            raise UnsafePath(f"{what}: more than {max_elements:,} XML elements (refused while parsing)")
        if depth > max_depth:
            raise UnsafePath(f"{what}: XML nested deeper than {max_depth} (refused while parsing)")
        start(name.rsplit("}", 1)[-1], attrs)

    def on_end(name):
        nonlocal depth
        depth -= 1
        if end is not None:
            end(name.rsplit("}", 1)[-1])

    p.StartDoctypeDeclHandler = refuse_dtd
    p.EntityDeclHandler = refuse_dtd
    p.UnparsedEntityDeclHandler = refuse_dtd
    p.NotationDeclHandler = refuse_dtd
    p.ExternalEntityRefHandler = refuse_dtd
    p.XmlDeclHandler = xml_decl
    p.StartElementHandler = on_start
    p.EndElementHandler = on_end
    p.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        for i in range(0, len(data), _XML_CHUNK):
            p.Parse(data[i:i + _XML_CHUNK], False)
        p.Parse(b"", True)
    except expat.ExpatError as e:
        raise ValueError(f"{what}: not well-formed XML ({e})") from None
    return count


# --------------------------------------------------------------------------------------------- #6 check work
@dataclass(frozen=True)
class CheckBudget:
    """What one `cadforge check` run may MEASURE once the file is loaded (SECURITY_TODO #6 re-flag). MeshLimits bound
    the loader; the per-solid DFM measurement that follows (in-process in forge's cad_check_file) costs far more per
    triangle - the ray thin-wall test alone is ~ rays x triangles in time and, unbatched, in memory. A file with more
    solids / triangles than this is refused before any measurement; the thin-wall ray work is spent across all
    solids, in batches of at most ray_batch_pairs, and sample points it cannot pay for are reported NOT measured
    (a CHECK-FAIL), never passed."""
    solids: int = 256                  # solids measured (each one gets the full per-solid DFM pass)
    triangles: int = 1_000_000         # mesh triangles measured, all solids together
    instances: int = 2_000             # 3MF: placed objects (build items + component references) built for a check
    ray_pairs: int = 10_000_000        # thin-wall ray x triangle candidate pairs, all solids together (~1-2 us each)
    ray_batch_pairs: int = 250_000     # candidate pairs held in memory at once (~400 B each)
    hole_segments: int = 1_000_000     # mesh hole check: horizontal-section segments chained, all solids (~10 us each)

    def mesh_limits(self, depth: int = 16) -> MeshLimits:
        """The loader budget for a check (3 vertices per triangle covers an unshared triangle soup)."""
        return MeshLimits(triangles=self.triangles, vertices=3 * self.triangles, instances=self.instances,
                          depth=depth)


def check_solid_budget(n_solids: int, n_triangles: int, budget: CheckBudget = CheckBudget(),
                       what: str = "file") -> None:
    """UnsafePath if a loaded file has more solids or (mesh) triangles than one check may measure."""
    if n_solids > budget.solids:
        raise UnsafePath(f"{what}: {n_solids:,} solids, more than the {budget.solids:,} one check measures: refused "
                         "(split the file)")
    if n_triangles > budget.triangles:
        raise UnsafePath(f"{what}: {n_triangles:,} mesh triangles, more than the {budget.triangles:,} one check "
                         "measures: refused (decimate or split the file)")


def plan_ray_batches(counts: Iterable[int], max_pairs: int | None,
                     batch_pairs: int) -> tuple[list[tuple[int, int]], int]:
    """Batches [start, end) over rays whose candidate counts are `counts` (in the order they will be cast): each
    batch holds at most batch_pairs candidate pairs (a single ray over that is a batch on its own), and the batches
    stop before the running total would pass max_pairs (None = no total cap). Returns (batches, pairs planned);
    rays after the last batch are NOT measured and the caller must report them."""
    batches: list[tuple[int, int]] = []
    total = 0
    start, in_batch = 0, 0
    i = -1
    for i, c in enumerate(counts):
        c = int(c)
        if max_pairs is not None and total + c > max_pairs:
            i -= 1
            break
        if in_batch and in_batch + c > batch_pairs:
            batches.append((start, i))
            start, in_batch = i, 0
        in_batch += c
        total += c
    end = i + 1
    if end > start:
        batches.append((start, end))
    return batches, total
