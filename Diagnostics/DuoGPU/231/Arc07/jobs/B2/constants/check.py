"""Offline checks for the N01 private copy: text scope, iOS AIR of five builds
per library, and the real branch text on the CPU. No device, GPU or PSO."""
import csv, difflib, hashlib, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import n01

HERE = Path(__file__).resolve().parent; TMP = HERE / "tmp"; AIR = HERE / "air"; OUT = HERE / "out"
FLAGS = ["-std=metal3.1", "-target", "air64-apple-ios17.0", "-O2"]
XC = ["xcrun", "--sdk", "iphoneos"]
sha = lambda b: hashlib.sha256(b).hexdigest()
LIBS, ARMS = ("daylight", "clear_dusk"), ("F", "COPY", "FC", "TRUE", "FALSE")
SIDE = ("UNUSED", "DUMMY")      # does a function constant disturb code that never reads it?
res = {"flags": FLAGS, "text": {}, "air": {}, "cpu": {}}


# ------------------------------------------------------------- text scope
def text(lib):
    f = (n01.F / f"{lib}.metal").read_text(); got = {"F": f}
    for m in ARMS[1:]:
        t = n01.transform(f, lib, m); got[m] = t; (OUT / f"{lib}-{m}.metal").write_text(t)
        assert t.startswith(f)                                   # F is an exact prefix
        tail = t[len(f):]
        assert set(re.findall(r"(?m)^(?:fragment|vertex|kernel) \w+ (\w+)\(", tail)) == {n01.ENTRY}
        back = tail
        for name, *_ in n01.CHAIN: back = back.replace(n01.NEW[name] + "(", name + "(")
        back = back.replace("(k_6 == 31.0) && N01_KEEP31", "k_6 == 31.0").replace("((s_22.paint.w == 31.0) && N01_KEEP31)", "(s_22.paint.w == 31.0)")
        for name, head, *_ in n01.CHAIN: assert n01.block(back, head) == n01.block(f, head), name
        assert tail.count("N01_KEEP31") == (0 if m == "COPY" else 3)
        body = {k: n01.block(tail, h.replace(k + "(", n01.NEW[k] + "(")) for k, h, *_ in n01.CHAIN}
        # order: 24-28 before, 1-5 window after. The 1-5 + normal test stays in front of the raw test.
        p, w = body["district_paving"], body["f1_forward"]
        assert p.index("(k_6 >= 24.0) && (k_6 <= 28.0)") < p.index("k_6 == 31.0") < p.index("(k_6 >= 1.0) && (k_6 <= 5.0)")
        assert "((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (" in w
        (HERE / f"{lib}-{m}.diff").write_text("".join(difflib.unified_diff(f.splitlines(True), t.splitlines(True), f"F/{lib}.metal", f"{m}/{lib}.metal")))
    # side controls: unguarded copy plus a constant nobody reads, or read by one new dummy entry only
    got["UNUSED"] = got["COPY"] + n01.DECL["FC"]
    got["DUMMY"] = got["UNUSED"] + "fragment float4 n01_dummy_fs() { return float4(N01_KEEP31 ? 1.0 : 0.0); }\n".replace("float4", "metal::float4")
    for m in SIDE: (OUT / f"{lib}-{m}.metal").write_text(got[m])
    for bad in ((f + " ", lib, "FC"), (got["FC"], lib, "FC"), (f, lib, "x")):
        try: n01.transform(*bad)
        except ValueError: pass
        else: raise AssertionError("bad input accepted")
    # negative control: a copy whose second site is missed must be caught by the count above
    assert got["FC"].replace("(s_22.paint.w == 31.0) && N01_KEEP31", "s_22.paint.w == 31.0").count("N01_KEEP31") != 3
    pair = [(x, y) for x, y in zip(got["TRUE"].split("\n"), got["FALSE"].split("\n")) if x != y]
    assert pair == [("constant bool N01_KEEP31 = true;", "constant bool N01_KEEP31 = false;")]
    res["text"][lib] = {m: sha(t.encode()) for m, t in got.items()}
    return got


# -------------------------------------------------------------------- AIR
def build(job):
    lib, arm, src = job; stem = f"{lib}-{arm}"; log = []
    for ext, extra in (("ll", ["-S", "-emit-llvm"]), ("air", ["-c"])):
        cmd = XC + ["metal", *FLAGS, *extra, f"-fmodules-cache-path={TMP}/mc", str(src), "-o", str(AIR / f"{stem}.{ext}")]
        r = subprocess.run(cmd, capture_output=True, text=True); log.append(" ".join(cmd) + f"\nexit {r.returncode}\n" + r.stderr)
        assert r.returncode == 0, r.stderr[-2000:]
    r = subprocess.run(XC + ["metallib", str(AIR / f"{stem}.air"), "-o", str(AIR / f"{stem}.metallib")], capture_output=True, text=True)
    log.append(f"metallib exit {r.returncode}\n" + r.stderr); assert r.returncode == 0, r.stderr
    (AIR / f"{stem}.log").write_text("\n".join(log))
    return (lib, arm), (AIR / f"{stem}.ll").read_text()


def norm(s):
    for k, v in n01.NEW.items():
        s = re.sub(rf"\b(_Z\d*L?)?(?:\d+)?{v}", lambda m: k if m[0] == v else f"_Z{len(k)}{k}", s)
    s = re.sub(r"_Z\d+n01_\w+", "", s)
    s = re.sub(r"!\w+(?:\.\w+)* !\d+|!\d+", "!", s); s = re.sub(r" #\d+", "", s)
    return s


def functions(ll): return {re.search(r'@"?([\w.$]+)"?\(', m[0])[1]: m[0] for m in re.finditer(r"(?ms)^define .*?^}", ll)}
def callees(b): return re.findall(r'call [^\n]*?@"?([\w.$]+)"?\(', b)


def closure(fs, root):
    seen, todo = [], [root]
    while todo:
        f = todo.pop()
        if f in seen or f not in fs: continue
        seen.append(f); todo += callees(fs[f])
    return seen


def ops(b): return [l for l in b.split("\n")[1:-1] if l.startswith("  ") and not l.strip().startswith((";", "]", "i32 ", "float "))]


def inspect(ll):
    rows = {}
    for (lib, arm), t in ll.items():
        fs = functions(t); root = "facade_fs" if arm == "F" else n01.ENTRY; c = closure(fs, root)
        nm = lambda part: next((k for k in fs if part in k), None)
        pav, fwd, land = (nm(x) for x in (("district_paving", "f1_forward", "f1_landscape") if arm == "F" else ("n01_paving", "n01_forward", "n01_landscape")))
        wat = nm("water_radiance"); every = "\n".join(fs[f] for f in c); size = lambda f: len(ops(fs[f])) if f else 0
        rows[lib, arm] = dict(library=lib, build=arm, entry=root, reachable_functions=len(c), reachable_ir_ops=sum(size(f) for f in c),
            entry_ops=size(root), paving_ops=size(pav), forward_ops=size(fwd), landscape_ops=size(land),
            water_calls_paving=callees(fs[pav]).count(wat), water_calls_forward=callees(fs[fwd]).count(wat), water_calls_landscape=callees(fs[land]).count(wat),
            water_function_reachable=int(wat in c),
            scene_ray_calls_landscape=callees(fs[land]).count(nm("9scene_ray")), scene_ray_calls_water=callees(fs[wat]).count(nm("9scene_ray")),
            part_tests_landscape=len(re.findall(r"fcmp fast \w+ float %5, ", fs[land])), noise_calls_paving=sum("5noiseDv2" in x for x in callees(fs[pav])),
            rint_paving=sum("rint" in x for x in callees(fs[pav])), constant_loads=len(re.findall(r"load i8, i8 addrspace\(2\)\* @_ZL10N01_KEEP31", every)),
            declares_function_constant=int("!air.function_constants" in t), allocas=len(re.findall(r"= alloca ", every)), phis=len(re.findall(r"= phi ", every)),
            branches=len(re.findall(r"(?m)^  br i1 ", every)), derivatives=len(re.findall(r"@air\.(?:dfdx|dfdy|fwidth)", every)),
            ray_calls=len(re.findall(r"call [^\n]*@air\.(?:intersect|reset_intersection_query|next_intersection|allocate_intersection)", every)),
            metallib_bytes=(AIR / f"{lib}-{arm}.metallib").stat().st_size)
        rows[lib, arm]["_fs"] = {norm(f): norm(fs[f]) for f in c}; rows[lib, arm]["_all"] = fs
    for lib in LIBS:
        ref = rows[lib, "F"]; d = {}
        for arm in ARMS[1:] + SIDE:
            a, b = ref["_fs"], rows[lib, arm]["_fs"]
            d[arm] = dict(same_function_set=a.keys() == b.keys(), changed=sorted(k for k in a if a[k] != b.get(k)))
            # untouched F entry and shared helpers inside the new library
            old, new = ref["_all"], rows[lib, arm]["_all"]
            strip = lambda s: re.sub(r" #\d+", "", re.sub(r"!\w+(?:\.\w+)* !\d+|!\d+", "!", s))
            moved = sorted(k for k in old if strip(old[k]) != strip(new.get(k, "")))
            # same opcode multiset = reordered only, otherwise work was added or dropped
            kind = lambda b: sorted(re.sub(r"^(?:tail |notail )?", "", l.split(" = ", 1)[-1].strip()).split(" ")[0] for l in ops(b))
            math = lambda b: re.findall(r"= (f(?:mul|add|sub|div)|fneg)", b)
            d[arm]["original_functions"] = len(old)
            d[arm]["original_functions_changed"] = moved
            d[arm]["original_changed_opcodes"] = [k for k in moved if kind(old[k]) != kind(new[k])]
            d[arm]["original_changed_float_math_count"] = [k for k in moved if sorted(math(old[k])) != sorted(math(new[k]))]
        res["air"][lib] = d
    table = [{k: v for k, v in r.items() if k[0] != "_"} for r in rows.values()]
    with open(HERE / "air.csv", "w", newline="") as f:
        w = csv.DictWriter(f, table[0].keys(), lineterminator="\n"); w.writeheader(); w.writerows(table)
    return table


# --------------------------------------------- real branch text on the CPU
def cpu(job):
    lib, got = job; src = (HERE.parent / "ability/proof.py").read_text()
    ns = {"__file__": str(HERE.parent / "ability/proof.py")}; sys.path.insert(0, str(HERE.parent / "ability"))
    exec(compile(src[:src.index("# ---------------------------------------------------------------- source facts")], "proof", "exec"), ns)
    a = src.index("# ------------------------------------------------- execute"); b = src.index("def execute(")
    exec(compile(src[a:b], "proof", "exec"), ns)
    text = {"REF": got["F"]}
    for tag, m in (("KEEP", "TRUE"), ("DROP", "FALSE")):
        t = got[m][len(got["F"]):]
        for k, v in n01.NEW.items(): t = t.replace(v + "(", k + "(")
        t = t.replace("(k_6 == 31.0) && N01_KEEP31", "(k_6 == 31.0) && N01_KEEP31 && (hit|=SITE1)").replace("(s_22.paint.w == 31.0) && N01_KEEP31", "((s_22.paint.w == 31.0f) && N01_KEEP31 && (hit|=SITE2))")
        # 31.0f keeps port() from adding a second probe that fires before the constant
        cut = lambda s, h: s[s.index(h):][:s[s.index(h):].index("};") + 3]
        text[tag] = cut(got["F"], "struct Surface {") + cut(got["F"], "struct F1Surface {") + t
    code = '#include "shim.h"\nusing metal::operator*;\n' + ns["STUBS"]
    for tag, t in text.items():
        flag = {"REF": "", "KEEP": "const bool N01_KEEP31=true;", "DROP": "const bool N01_KEEP31=false;"}[tag]
        code += f"namespace {tag}{{{flag}\n{ns['port'](t)}\n}}\n"
    f = TMP / f"branch_{lib}.cpp"; f.write_text(code + ns["MAIN"].replace("LIGHT", "1.f" if lib == "daylight" else ".24f"))
    subprocess.run(["clang++", "-std=c++17", "-O1", "-ffp-contract=off", "-w", "-I", str(HERE), str(f), "-o", str(f.with_suffix(""))], check=True)
    j = json.loads(subprocess.run([str(f.with_suffix(""))], check=True, capture_output=True, text=True).stderr)
    assert j["predicate_errors"] == j["p1_diff"] == j["p2_diff_outside31"] == 0 < j["site2"] < j["site1"], j
    return lib, j


if __name__ == "__main__":
    for d in (TMP, AIR, OUT): d.mkdir(exist_ok=True)
    got = {l: text(l) for l in LIBS}
    jobs = [(l, a, n01.F / f"{l}.metal" if a == "F" else OUT / f"{l}-{a}.metal") for l in LIBS for a in ARMS + SIDE]
    with ThreadPoolExecutor(5) as pool:
        c = pool.map(cpu, got.items()); ll = dict(pool.map(build, jobs)); res["cpu"] = dict(c)
    inspect(ll); probe = {}
    for l in LIBS:                                    # derivatives versus ray and implicit-LOD use, F entry
        fs = functions(ll[l, "F"]); c = closure(fs, "facade_fs")
        probe[l] = dict(derivative_sites={f[:28]: [i for i, x in enumerate(fs[f].split("\n")) if re.search(r"@air\.(?:dfd[xy]|fwidth)", x)] + [len(fs[f].split("\n"))] for f in c if re.search(r"@air\.(?:dfd[xy]|fwidth)", fs[f])},
                        helper_or_quad_ops=sorted(set(re.findall(r"@air\.(?:simd_is_helper\w*|is_helper\w*|quad_\w+|discard\w*)", "\n".join(fs[f] for f in c)))),
                        sample_ops=sorted(set(re.findall(r"@air\.sample\w+[\w.]*", "\n".join(fs[f] for f in c)))))
    res["helper_probe"] = probe
    res["compiler"] = subprocess.run(XC + ["metal", "--version"], capture_output=True, text=True).stdout.splitlines()[:2]
    res["artifacts"] = {p.name: sha(p.read_bytes()) for p in sorted([*OUT.iterdir(), *AIR.glob("*.metallib")])}
    (HERE / "check.json").write_text(json.dumps(res, indent=1) + "\n")
    short = {l: {a: {k: len(v) if isinstance(v, list) else v for k, v in d.items()} for a, d in x.items()} for l, x in res["air"].items()}
    print(json.dumps(dict(air=short, cpu=res["cpu"], helper=probe), indent=1))
