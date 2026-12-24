"""Build 218 A1 -> R7 frozen source validation and atomic publication. No global edits."""
from hashlib import sha256
from pathlib import Path
import os
import json
import importlib.util
import tempfile
import shutil
import re

D = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02")
HERE = Path(__file__).resolve().parent
HASHES = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
}
UNTOUCHED = (
    "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
)


def _active(src, mode):
    if mode not in ("off", "split", "on"):
        raise ValueError("F4 mode must be off, split or on")
    digest = sha256(src.encode()).hexdigest()
    if digest in UNTOUCHED:
        return False
    if digest not in HASHES.values():
        raise ValueError("F4 requires unmodified Build 218 A1 (drift or double patch)")
    return mode != "off"


def _edit(src, old, new, count=1):
    if not old or src.count(old) != count:
        raise ValueError(f"F4 anchor drift: {old[:70]!r}")
    return src.replace(old, new)


def _func(src, name):
    head = re.findall(r"^(?:inline |fragment |vertex )?[\w:]+ " + re.escape(name) + r"\(\n", src, re.M)
    if len(head) != 1:
        raise ValueError("F4 function drift: " + name)
    start = src.index(head[0])
    return src[start:src.index("\n}", start) + 2]


def _part(src, begin, end):
    if src.count(begin) != 1:
        raise ValueError("F4 block drift: " + begin)
    i = src.index(begin)
    return src[i:src.index(end, i)]


def _msl(name):
    return (HERE / (name + ".metal")).read_text(encoding="utf-8").rstrip()


def _rename_exclusive(stage, dest):
    # Darwin sys/stdio.h: RENAME_EXCL. No POSIX overwrite fallback.
    import ctypes
    fn = getattr(ctypes.CDLL(None, use_errno=True), "renamex_np", None)
    if fn is None:
        raise OSError("F4 requires exclusive directory rename")
    fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(os.fsencode(stage), os.fsencode(dest), 0x00000004):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(dest))


def _stage(dest, files):
    """Publish all related sets as one directory. Staging is never selected."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    stage = Path(tempfile.mkdtemp(prefix=".f4-unpublished-", dir=dest.parent))
    try:
        hashes = []
        for name, data in sorted(files.items()):
            if not name or Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("unsafe output name")
            path = stage/name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            digest = sha256(data).hexdigest()
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise OSError("F4 readback mismatch: " + name)
            hashes.append(f"{digest}  {name}\n")
        with (stage/"SHA256SUMS").open("x") as stream:
            stream.writelines(hashes)
            stream.flush()
            os.fsync(stream.fileno())
        if (stage/"SHA256SUMS").read_bytes() != "".join(hashes).encode():
            raise OSError("F4 manifest readback mismatch")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        _rename_exclusive(stage, dest)
    except BaseException as primary:
        try:
            shutil.rmtree(stage)
        except BaseException as secondary:
            # The caller must see the original I/O failure, even on Python 3.9.
            note = "rollback also failed: " + repr(secondary)
            if hasattr(primary, "add_note"):
                primary.add_note(note)
            else:
                primary.f4_cleanup_note = note
        raise
    return dest


def _bench(root):
    root = Path(root).resolve(strict=True)
    if D/"work" not in root.parents or not (root/"Cargo.toml").is_file():
        raise ValueError("F4 requires a clone under D/work")
    bench = root/"graphics/src/apple/bench219"
    if not bench.parent.is_dir() or bench.resolve() != bench:
        raise ValueError("redirected or invalid bench219")
    return bench


# Pins the *entire* policy including empty pack list, mask proof, patch source,
# both modes and exactly ten output hashes. Never accept a caller's trial map.
STATUS = '16334967b60da025d7f6771888899c42946d71253447b73f2b0ac4f029889da8'


def _read(path, expected):
    if path.resolve(strict=True) != path:
        raise ValueError("redirected F4 input")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("F4 evidence drift: " + str(path))
    return raw


def _require_eligible(policy):
    # Integrity alone does not confer permission to write a bench directory.
    if not isinstance(policy, dict) or policy.get("default") != "A" or policy.get("exclusive") is not True:
        raise ValueError("invalid F4 publication policy")
    for name in ("eligible_for_pack", "offline_only", "quarantined", "retired"):
        names = policy.get(name)
        if (not isinstance(names, list) or not all(isinstance(s, str) and s for s in names)
                or len(set(names)) != len(names)):
            raise ValueError("invalid F4 policy list: " + name)
    if "F4" not in policy["eligible_for_pack"]:
        raise PermissionError("F4 is not eligible for pack; retain A")
    if any("F4" in policy[k] for k in ("offline_only", "quarantined", "retired")):
        raise PermissionError("conflicting F4 status; retain A")


def _prepare_f4():
    policy = json.loads(_read(HERE/"evidence/status.json", STATUS))
    _require_eligible(policy)
    return _checked_sources(policy)


def _checked_sources(policy):
    """Read-only regeneration for the audit and any future approved batch."""
    proof = HERE/"evidence"
    _read(HERE/"mask_edges.log", policy["mask_proof_sha256"])
    source = HERE/"patch.py"
    code = _read(source, policy["sources"]["patch.py"])
    spec = importlib.util.spec_from_file_location("f4_private_r7", source)
    module = importlib.util.module_from_spec(spec)
    # Execute the checked bytes, without loading a different module from sys.path.
    exec(compile(code, str(source), "exec"), module.__dict__)
    files = {}
    for lib, expected in HASHES.items():
        raw = _read(D/"baseline/A1"/(lib+".metal"), expected)
        for mode in ("split", "on"):
            name = f"F4-{mode}/{lib}.metal"
            target = _read(proof/name, policy["private"][name])
            if module.transform(raw.decode(), mode).encode() != target:
                raise ValueError("F4 candidate mismatch: " + name)
            files[name] = target
    if files.keys() != policy["private"].keys():
        raise ValueError("unexpected F4 candidate set")
    return files


def publish(root):
    bench = _bench(root)
    files = _prepare_f4()
    bench.mkdir(exist_ok=True)
    return _stage(bench/"F4-R7", files)
