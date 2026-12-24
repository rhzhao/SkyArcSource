"""Mac compile, AIR reach and offline M5 Pro (applegpu_g17s) translation. CPU only:
metal-tt writes a file, no device, PSO object or draw. Sizes are not times."""
import csv, hashlib, json, re, struct, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gen

HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"
B2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/constants/out")
ARMS = {"day-F": (gen.F / "daylight.metal", "facade_fs"), "day-COPY": (HERE / "controls/daylight-COPY.metal", "facade_fs"),
        "day-A": (HERE / "daylight.metal", "facade_fs"), "day-only31": (B2 / "daylight-FALSE.metal", "n01_facade_fs"),
        "day-WITNESS": (HERE / "controls/daylight-WITNESS.metal", "facade_fs"),
        "day-WITNESS-POS": (HERE / "controls/daylight-WITNESS-POS.metal", "facade_fs"),
        "dusk-F": (gen.F / "clear_dusk.metal", "facade_fs"), "dusk-A": (HERE / "clear_dusk.metal", "facade_fs")}
sh = lambda *a: subprocess.run(list(map(str, a)), check=True, capture_output=True, text=True, cwd=TMP)
h = lambda b: hashlib.sha256(b).hexdigest()


def script(name, fs):
    at = [("Float3", 0), ("Char4", 12), ("Float", 16), ("Short2", 20)]
    p = {"vertex_function": "alias:l#facade_vs", "fragment_function": f"alias:l#{fs}",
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
    ops = [l for l in body.split("\n") if l.startswith("  ") and l.strip()]
    return dict(functions=len(seen), ops=len(ops), cond_branches=body.count("br i1"), sample2d=body.count("@air.sample_texture_2d"),
                intersect=len(re.findall(r"call [^\n]*@air\.intersect", body)),
                glass_sites=len(re.findall(r"call [^\n]*@\w*facade_glass", body)), water_sites=len(re.findall(r"call [^\n]*@\w*water_radiance", body)))


def arm(item):
    n, (src, fs) = item
    sh("xcrun", "-sdk", "macosx", "metal", "-w", src, "-o", f"{n}.metallib"); sh("xcrun", "-sdk", "macosx", "metal", "-w", "-S", "-emit-llvm", src, "-o", f"{n}.ll")
    script(n, fs); sh("xcrun", "-sdk", "macosx", "metal-tt", "-disable-disk-cache", "-arch", "applegpu_g17s", f"{n}.metallib", f"{n}.mtlp-json", "-o", f"{n}.gpubin")
    b = (TMP / f"{n}.gpubin").read_bytes(); v, f = (macho(macho(b, "__TEXT", s), "__TEXT", "__text") for s in ("__vertex", "__fragment"))
    return dict(arm=n, source=h(src.read_bytes())[:12], **air((TMP / f"{n}.ll").read_text(), fs),
                native_fragment_bytes=len(f), native_fragment=h(f)[:12], native_vertex=h(v)[:12])


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as p: rows = list(p.map(arm, ARMS.items()))
    r = {x["arm"]: x for x in rows}
    with open(HERE / "out/native.csv", "w", newline="") as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
    for x in rows: print(*x.values())
    assert r["day-COPY"]["native_fragment"] == r["day-F"]["native_fragment"], "copy is not neutral"
    assert r["day-A"]["native_fragment"] != r["day-F"]["native_fragment"] and r["dusk-A"]["native_fragment"] != r["dusk-F"]["native_fragment"]
    assert len({x["native_vertex"] for x in rows if x["arm"].startswith("day")}) == 1, "facade_vs changed"
    assert r["dusk-A"]["native_vertex"] == r["dusk-F"]["native_vertex"]
