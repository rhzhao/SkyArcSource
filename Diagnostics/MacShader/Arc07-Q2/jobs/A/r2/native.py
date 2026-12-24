"""Mac compile of every library, plus AIR reach and offline M5 Pro (applegpu_g17s)
translation of the arms worth comparing. CPU only: no device, PSO or draw.
Code size is not time. Main thread runs this in a free compile window."""
import csv, hashlib, json, re, struct, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gen

HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"; L = {"day": "daylight", "dusk": "clear_dusk"}
FULL = {}
for d, l in L.items():
    FULL[f"{d}-F"] = gen.F / f"{l}.metal"; FULL[f"{d}-W"] = gen.R1 / f"{l}.metal"; FULL[f"{d}-P"] = HERE / f"P/{l}.metal"
    for c in "HOG": FULL[f"{d}-{c}"] = HERE / f"{c}/{l}.metal"; FULL[f"{d}-{c}-NULL"] = HERE / f"{c}/controls/{l}-NULL.metal"
ONLY = {str(p.relative_to(HERE))[:-6].replace("/", "_"): p for p in sorted(HERE.glob("[HOGW]/controls/*.metal")) if "-NULL" not in p.name}
h = lambda b: hashlib.sha256(b).hexdigest()


def sh(*a):
    r = subprocess.run(list(map(str, a)), capture_output=True, text=True, cwd=TMP)
    if r.returncode: raise RuntimeError(" ".join(map(str, a)) + "\n" + r.stderr[-3000:])


def script(name):
    at = [("Float3", 0), ("Char4", 12), ("Float", 16), ("Short2", 20)]
    p = {"vertex_function": "alias:l#facade_vs", "fragment_function": "alias:l#facade_fs",
         "vertex_descriptor": {"attributes": [{"format": f, "offset": o, "buffer_index": 0} for f, o in at],
                               "layouts": [{"stride": 24, "step_function": "PerVertex", "step_rate": 1}]},
         "color_attachments": [{"pixel_format": "BGRA8Unorm_sRGB"}], "depth_attachment_pixel_format": "Depth32Float"}
    (TMP / f"{name}.mtlp-json").write_text(json.dumps({"libraries": {"paths": [{"label": "l", "path": f"{name}.metallib"}]},
                                                       "pipelines": {"render_pipelines": [p]}}))


def macho(b, seg, sect):
    n, at = struct.unpack_from("<I", b, 16)[0], 32
    for _ in range(n):
        cmd, size = struct.unpack_from("<II", b, at)
        if cmd == 0x19:
            for i in range(struct.unpack_from("<I", b, at + 64)[0]):
                q = at + 72 + 80 * i; s, g = (b[q + 16 * k:q + 16 * k + 16].rstrip(b"\0").decode() for k in (0, 1))
                if s == sect and g == seg:
                    _, size_, off = struct.unpack_from("<QQI", b, q + 32); return b[off:off + size_]
        at += size
    raise ValueError(sect)


def air(ll, root):
    fs = {}
    for m in re.finditer(r"(?ms)^define [^\n]*?@([\w.$]+|\"[^\"]+\")\([^\n]*\{\n(.*?)^\}", ll): fs[m[1]] = m[2]
    seen, todo = set(), [root]
    while todo:
        f = todo.pop()
        if f in seen or f not in fs: continue
        seen.add(f); todo += re.findall(r"call [^\n]*?@([\w.$]+)\(", fs[f])
    body = "\n".join(re.sub(r"\s*;.*", "", fs[f]) for f in seen)
    return dict(functions=len(seen), ops=sum(l.startswith("  ") and bool(l.strip()) for l in body.split("\n")), cond_branches=body.count("br i1"),
                sample2d=body.count("@air.sample_texture_2d"), intersect=len(re.findall(r"call [^\n]*@air\.intersect", body)),
                glass_sites=len(re.findall(r"call [^\n]*@\w*facade_glass", body)), water_sites=len(re.findall(r"call [^\n]*@\w*water_radiance", body)))


def arm(item):
    n, src = item; full = n in FULL
    sh("xcrun", "-sdk", "macosx", "metal", "-w", src, "-o", f"{n}.metallib")
    if not full: return dict(arm=n, source=h(src.read_bytes())[:12])
    sh("xcrun", "-sdk", "macosx", "metal", "-w", "-S", "-emit-llvm", src, "-o", f"{n}.ll"); script(n)
    sh("xcrun", "-sdk", "macosx", "metal-tt", "-disable-disk-cache", "-arch", "applegpu_g17s", f"{n}.metallib", f"{n}.mtlp-json", "-o", f"{n}.gpubin")
    b = (TMP / f"{n}.gpubin").read_bytes(); v, f = (macho(macho(b, "__TEXT", s), "__TEXT", "__text") for s in ("__vertex", "__fragment"))
    return dict(arm=n, source=h(src.read_bytes())[:12], **air((TMP / f"{n}.ll").read_text(), "facade_fs"), native_fragment_bytes=len(f), native_fragment=h(f)[:12], native_vertex=h(v)[:12])


if __name__ == "__main__":
    TMP.mkdir(exist_ok=True); (HERE / "out").mkdir(exist_ok=True)
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 6) as p: rows = list(p.map(arm, [*FULL.items(), *ONLY.items()]))
    full = rows[:len(FULL)]; r = {x["arm"]: x for x in full}
    with open(HERE / "out/native.csv", "w", newline="") as f: w = csv.DictWriter(f, full[0]); w.writeheader(); w.writerows(full)
    for x in full: print(*x.values())
    print(len(rows) - len(full), "diagnostic libraries compile")
    for d in L:
        for c in "HOG":
            assert r[f"{d}-{c}-NULL"]["native_fragment"] == r[f"{d}-F"]["native_fragment"], f"{d}-{c}: the null library is not neutral"
            assert r[f"{d}-{c}"]["native_fragment"] != r[f"{d}-F"]["native_fragment"], f"{d}-{c}: the cut did not reach native code"
        assert len({x["native_vertex"] for x in full if x["arm"].startswith(d)}) == 1, "facade_vs changed"
        # stop condition, not a pass: these say the class cut adds nothing over the general one
        for c in "HOG": print(f"{d}-{c}", "native bytes vs F", r[f"{d}-{c}"]["native_fragment_bytes"] - r[f"{d}-F"]["native_fragment_bytes"], "vs W", r[f"{d}-{c}"]["native_fragment_bytes"] - r[f"{d}-W"]["native_fragment_bytes"],
                                "vs P", r[f"{d}-{c}"]["native_fragment_bytes"] - r[f"{d}-P"]["native_fragment_bytes"])
        print(f"{d}: part fold alone", "changes" if r[f"{d}-P"]["native_fragment"] != r[f"{d}-F"]["native_fragment"] else "does not change", "native code")
