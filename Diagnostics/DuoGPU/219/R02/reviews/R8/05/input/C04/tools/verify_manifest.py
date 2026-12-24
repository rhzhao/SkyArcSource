"""C04 R8 · file-binding check (N05-R7-01: keep empty-list and file-binding
blocking). Every source named in manifest.json `r8_sources` must exist in
SRC_DIR with exactly that sha256, the list must be non-empty, and SRC_DIR
must hold no extra .rs file. Exit 0 PASS, 1 FAIL. Built-in negative
controls: empty list, a tampered byte and an extra file must all FAIL.
Usage: python3 -I -B verify_manifest.py MANIFEST.json SRC_DIR"""
import hashlib, json, pathlib, shutil, sys, tempfile


def check(sources, src):
    if not sources:
        return ["empty source list"]
    bad = []
    have = {p.name for p in pathlib.Path(src).glob("*.rs")}
    for name, want in sources.items():
        p = pathlib.Path(src) / name
        if p.is_symlink() or not p.is_file():
            bad.append(f"missing or symlink: {name}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != want:
            bad.append(f"sha mismatch: {name}")
    bad += [f"unlisted file: {n}" for n in sorted(have - set(sources))]
    return bad


def main():
    man, src = sys.argv[1:3]
    sources = json.load(open(man)).get("r8_sources", {})
    tmp = pathlib.Path(tempfile.mkdtemp(dir=pathlib.Path(man).parent.parent / "tmp"))
    try:
        for p in pathlib.Path(src).glob("*.rs"):
            shutil.copy(p, tmp / p.name)
        neg = {"empty": check({}, tmp)}
        first = sorted(sources)[0]
        b = bytearray((tmp / first).read_bytes()); b[-1] ^= 1; (tmp / first).write_bytes(bytes(b))
        neg["tampered"] = check(sources, tmp)
        shutil.copy(pathlib.Path(src) / first, tmp / first)
        (tmp / "extra.rs").write_text("// extra\n")
        neg["extra"] = check(sources, tmp)
    finally:
        shutil.rmtree(tmp)
    assert all(neg.values()), f"NEGATIVE CONTROL FAILED {neg}"
    print("negative controls:", {k: v[0] for k, v in neg.items()})
    bad = check(sources, src)
    print("FAIL" if bad else f"PASS ({len(sources)} files)", *bad, sep="\n  ")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
