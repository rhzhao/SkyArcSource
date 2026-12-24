"""C03 R4links · independent offline check of 222 `--dynamic219` launch logs.
Complements (never replaces) C01 compare219.py on the points C06-R3-05.3/.4,
C06-R3-08 and M4-R3-06/07 leave open. Read-only; prints a report; exit 1 on FAIL.

    python3 -I -B merge219.py BASE.log RUN.log [--run-dir RUN] [--base-dir BASE]
    python3 -I -B merge219.py --self-test

Rules
- Pages: district/* content streams are merged per channel and region by
  summing n and the order-free multiset digest m (wrapping 64-bit). Page
  boundaries may move after remove/rebuild (1,000,000-vertex flush); only the
  merged `rest` must be identical. Non-district streams compare one to one.
- BLAS: expect/blas lines are ignored (TraceBuilder filters solid/building
  surfaces, maps tiers by cap and fit() may drop classes, so ±3245 is not a
  valid BLAS count). BLAS passes when the old site loses faces, the
  destination gains exactly that many (move/redo -> near, rebuild -> far),
  everything else merged is unchanged, and the set of non-empty BLAS classes
  is the same in both logs.
- Paint: positions and counts unchanged in every geometry channel; some
  Material district/*/paint table must change. Shell-based reflection colour
  is reported UNVERIFIED (C05 shells painted 0).
- Launch log (M4-R3-06/07): exactly one `Duo219 requested=` line, no
  `Duo219 stale`, one DYN219 build_start, a DYN219 C05 verdict, PUB219 seq
  contiguous with one final end line, one DYNPHOTO219 line; with --run-dir,
  dynamic219.json CRC-32 must equal DYNPHOTO219.crc32, lab.seal_version == 2
  and lab.content a 16-hex string. Hand-written records are never accepted
  in place of these.
"""
import json
import re
import sys
import zlib
from pathlib import Path

M64 = (1 << 64) - 1
GEOMETRY = ("main", "mirror", "shadow", "blas")
DEST = {"move": "near", "redo": "near", "rebuild": "far"}


def parse(text):
    pub, dyn, other = [], [], []
    for line in text.splitlines():
        if "PUB219 " in line:
            pub.append(json.loads(line[line.index("PUB219 ") + 7:]))
        elif "DYN219 " in line:
            dyn.append(json.loads(line[line.index("DYN219 ") + 7:]))
        else:
            other.append(line)
    return pub, dyn, other


def merged(pub):
    """{(ch, stream): {region: [n, m]}}; district/* pages fold into 'district/*'."""
    out = {}
    for r in pub:
        if r.get("kind") != "content" or r.get("what") != "triangles":
            continue
        name = r["name"]
        key = (r["ch"], "district/*" if name.startswith("district/") else name)
        slot = out.setdefault(key, {})
        for region, d in r.get("regions", {}).items():
            n, m = slot.get(region, [0, 0])
            slot[region] = [n + d["n"], (m + int(d["m"], 16)) & M64]
    return out


def tables(pub, prefix):
    return {r["name"]: r.get("all") for r in pub if r.get("kind") == "content" and r.get("what") == "table"
            and r["name"].startswith(prefix)}


def blas_classes(pub):
    return sorted(r["name"] for r in pub if r.get("kind") == "content" and r.get("ch") == "blas"
                  and r["name"].startswith("class/") and r.get("faces", 0) > 0)


class Report:
    def __init__(self):
        self.rows = []

    def add(self, status, item, text):
        self.rows.append((status, item, text))

    def bad(self):
        return any(s == "FAIL" for s, _, _ in self.rows)


def launch_checks(rep, label, pub, dyn, other, run_dir):
    req = [l for l in other if "Duo219 requested=" in l]
    rep.add("VERIFIED" if len(req) == 1 else "FAIL", f"{label}/summary", f"{len(req)} Duo219 requested= lines (need 1)")
    stale = [l for l in other if "Duo219 stale" in l]
    rep.add("FAIL" if stale else "VERIFIED", f"{label}/stale", f"{len(stale)} Duo219 stale lines")
    builds = sum(1 for d in dyn if d.get("event") == "build_start")
    rep.add("VERIFIED" if builds == 1 else "FAIL", f"{label}/build", f"{builds} build_start (one whole-scene build per run)")
    verdict = [d for d in dyn if d.get("event") == "verdict"]
    if not verdict:
        rep.add("FAIL", f"{label}/c05", "no C05 verdict line")
    else:
        v = verdict[-1]
        rep.add("VERIFIED" if v.get("ok") else "FAIL", f"{label}/c05", f"C05 verdict ok={v.get('ok')} errors={v.get('errors')}")
    seqs = [r["seq"] for r in pub]
    ends = sum(1 for r in pub if r.get("kind") == "end")
    good = seqs == list(range(len(seqs))) and ends == 1 and pub and pub[-1].get("kind") == "end"
    rep.add("VERIFIED" if good else "FAIL", f"{label}/pub", f"{len(pub)} PUB219 lines, contiguous={seqs == list(range(len(seqs)))}, end={ends}")
    photo = [l for l in other if l.startswith("DYNPHOTO219 ") or " DYNPHOTO219 " in l]
    rep.add("VERIFIED" if len(photo) == 1 else "FAIL", f"{label}/dynphoto", f"{len(photo)} DYNPHOTO219 lines")
    if run_dir is None:
        rep.add("UNVERIFIED", f"{label}/json", "no --run-dir: dynamic219.json not checked")
        return
    p = Path(run_dir) / "dynamic219.json"
    if not p.is_file() or not photo:
        rep.add("FAIL", f"{label}/json", "dynamic219.json or DYNPHOTO219 missing")
        return
    raw = p.read_bytes()
    want = json.loads(photo[0][photo[0].index("DYNPHOTO219 ") + 12:]).get("crc32")
    got = f"{zlib.crc32(raw) & 0xffffffff:08x}"
    rep.add("VERIFIED" if got == want else "FAIL", f"{label}/json_crc", f"crc32 file {got} vs DYNPHOTO219 {want}")
    lab = json.loads(raw).get("lab", {})
    ok = lab.get("seal_version") == 2 and isinstance(lab.get("content"), str) and re.fullmatch("[0-9a-f]{16}", lab["content"])
    rep.add("VERIFIED" if ok else "FAIL", f"{label}/seal_v2", f"seal_version={lab.get('seal_version')} content={lab.get('content')!r}")


def compare(base_text, run_text, base_dir=None, run_dir=None):
    rep = Report()
    bp, bd, bo = parse(base_text)
    rp, rd, ro = parse(run_text)
    launch_checks(rep, "base", bp, bd, bo, base_dir)
    launch_checks(rep, "run", rp, rd, ro, run_dir)
    edit = rp[0]["edit"] if rp else "?"
    if not bp or bp[0].get("edit") != "base":
        rep.add("FAIL", "mode", "first log is not base")
    if bp and rp and bp[0].get("regions") != rp[0].get("regions"):
        rep.add("FAIL", "regions", "region lists differ")
    b, r = merged(bp), merged(rp)
    identical = edit in ("undo", "reject", "base")
    for ch in GEOMETRY:
        keys = sorted(k for k in set(b) | set(r) if k[0] == ch)
        if not keys:
            rep.add("UNOBSERVED", f"{ch}", "no triangle content")
            continue
        delta, rest_ok = {}, True
        for k in keys:
            x, y = b.get(k), r.get(k)
            if x is None or y is None:
                rep.add("FAIL", f"{ch}/{k[1]}", "stream only in one log")
                rest_ok = False
                continue
            for region in set(x) | set(y):
                bx, by = x.get(region, [0, 0]), y.get(region, [0, 0])
                if region == "rest":
                    if bx != by:
                        rest_ok = False
                        rep.add("FAIL", f"{ch}/{k[1]}", f"merged rest changed n {bx[0]}->{by[0]}")
                else:
                    delta[region] = delta.get(region, 0) + by[0] - bx[0]
        moved = {k: v for k, v in delta.items() if v}
        if identical:
            rep.add("VERIFIED" if not moved and rest_ok else "FAIL", ch, f"{edit}: merged counts {moved or 'unchanged'}")
        elif edit == "paint":
            rep.add("VERIFIED" if not moved and rest_ok else "FAIL", ch, f"paint: merged counts {moved or 'unchanged'}")
        else:
            lost = -delta.get("old", 0)
            dest = DEST.get(edit)
            others = {k: v for k, v in moved.items() if k not in ("old", dest)}
            okay = lost > 0 and not others and rest_ok and (dest is None or delta.get(dest, 0) == lost)
            rep.add("VERIFIED" if okay else "FAIL", ch, f"{edit}: old -{lost}, {dest}={delta.get(dest, 0) if dest else '-'}, others={others}, merged rest {'same' if rest_ok else 'changed'}")
    bc, rc = blas_classes(bp), blas_classes(rp)
    rep.add("VERIFIED" if bc == rc else "FAIL", "blas/classes", f"non-empty classes base={bc} run={rc}")
    exp = [x for x in rp if x.get("kind") == "expect" and x.get("ch") == "blas"]
    if exp:
        rep.add("INFO", "blas/expect", f"{len(exp)} expect/blas lines ignored (not a valid BLAS count, C06-R3-05.4)")
    if edit == "paint":
        bt, rt = tables(bp, "district/"), tables(rp, "district/")
        changed = sorted(n for n in set(bt) | set(rt) if n.endswith("/paint") and bt.get(n) != rt.get(n))
        rep.add("VERIFIED" if changed else "FAIL", "material/paint", f"{len(changed)} district paint tables changed")
        rep.add("UNVERIFIED", "paint/shells", "reflection shells are not repainted (C05 shells painted 0); glass/water reflections of painted buildings are not evidence")
        cks = [d for d in rd if d.get("event") == "plan"]
        if cks and cks[-1].get("note"):
            rep.add("FAIL", "paint/keep-old", f"plan note {cks[-1]['note']!r}: earlier packets may already be painted; the run is invalid, not base")
    return rep


def render(rep):
    for s, i, t in rep.rows:
        print(f"{s}\t{i}\t{t}")
    verdict = "FAIL" if rep.bad() else ("INCOMPLETE" if any(s in ("UNOBSERVED", "UNVERIFIED") for s, _, _ in rep.rows) else "PASS")
    print(f"merge219 verdict={verdict}")
    return 1 if rep.bad() else 0


def self_test():
    """Synthetic logs: a remove that shifts a page boundary must pass merged
    and is known to fail a per-page rest rule; tampered variants must fail."""
    def content(seq, edit, ch, name, regions, what="triangles", faces=0):
        regs = {k: {"n": n, "h": "0" * 16, "m": f"{m & M64:016x}"} for k, (n, m) in regions.items()}
        return {"seq": seq, "edit": edit, "build": 222, "kind": "content", "ch": ch, "name": name, "what": what,
                "faces": faces, "all": {"n": 0, "h": "0", "m": "0"}, "regions": regs}

    def log(edit, pages, blas_old, blas_near, paint="a", extra=""):
        rows = [{"seq": 0, "edit": edit, "build": 222, "kind": "start", "regions": [{"name": "old"}, {"name": "near"}, {"name": "far"}]}]
        for ch in ("main", "mirror", "shadow"):
            for i, (old, near, rest) in enumerate(pages):
                rows.append(content(len(rows), edit, ch, f"district/{i}", {"old": (old, 7 * old), "near": (near, 5 * near), "far": (0, 0), "rest": rest}))
        rows.append(content(len(rows), edit, "blas", "class/0", {"old": (blas_old, 0), "near": (blas_near, 0), "far": (0, 0), "rest": (100, 9)}, faces=100 + blas_old + blas_near))
        rows.append({**content(len(rows), edit, "material", "district/0/paint", {}, what="table"), "all": paint})
        rows.append({"seq": len(rows), "edit": edit, "build": 222, "kind": "expect", "ch": "blas", "region": "old", "delta_faces": -3245})
        rows.append({"seq": len(rows), "edit": edit, "build": 222, "kind": "end"})
        lines = ["Duo219 requested=A actual=A x", 'DYN219 {"src":"C03","event":"build_start"}',
                 'DYN219 {"event":"verdict","ok":true,"errors":[]}', 'DYNPHOTO219 {"crc32":"0"}', extra]
        return "\n".join(lines + ["PUB219 " + json.dumps(r) for r in rows])

    base = log("base", [(3245, 0, (10, 111)), (0, 0, (10, 222))], 843, 0)
    # remove: page 0 lost K06 and pulled 2 rest faces from page 1 (boundary moved)
    remove = log("remove", [(0, 0, (12, 111 + 50)), (0, 0, (8, 222 - 50))], 0, 0)
    move = log("move", [(0, 3245, (12, 111 + 50)), (0, 0, (8, 222 - 50))], 0, 843)
    cases = [("remove page shift", remove, False), ("move page shift", move, False),
             ("remove with a rest face lost", log("remove", [(0, 0, (12, 111 + 50)), (0, 0, (7, 222 - 51))], 0, 0), True),
             ("move with wrong destination", log("move", [(0, 3000, (12, 161)), (0, 0, (8, 172))], 0, 843), True),
             ("stale line", log("remove", [(0, 0, (12, 161)), (0, 0, (8, 172))], 0, 0, extra="Duo219 stale content rejected=1 frozen=2"), True)]
    ok = True
    for name, text, want_fail in cases:
        rep = compare(base, text)
        got = rep.bad()
        ok &= got == want_fail
        print(f"{'ok ' if got == want_fail else 'BAD'} {name}: fail={got} (want {want_fail})")
    # the per-page rule (C01 compare) would reject the legitimate page shift:
    per_page_rest_equal = (10, 111) == (12, 161)
    print(f"ok  per-page rest rule would reject the legitimate shift: {not per_page_rest_equal}")
    print("self-test", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None  # noqa: E731
    a = [x for x in a if x not in (opt("--run-dir"), opt("--base-dir"))]
    if len(a) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(render(compare(Path(a[0]).read_text(), Path(a[1]).read_text(), opt("--base-dir"), opt("--run-dir"))))
