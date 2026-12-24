"""Duo219 R5 · C01 · 只读静态合并检查（与 R4 相同，本轮无改动）。

用法（不写入被检查的目录，不运行 cargo、GPU 或设备）：
    python3 -I -B audit219.py <root> [--base <src218>] [--owners owners.json]
    python3 -I -B audit219.py --self-test <空目录>

<root> 是要检查的源码树（例如 D/work/app）。母本默认取 $D/baseline/src218；没有环境变量 D 时
从本文件所在位置向上找同时含 baseline/src218 和 work 的目录。

检查项：
  libs      bench219 只含约定的 arm 和五个库名。逐个输出实际字节数（MEASURE）。
            owners.json 填了 package_cap_bytes 才判超限，不填只量不判
  owner     相对母本新增的 GPU 分配点必须落在 owners.json 登记的文件内，或是登记过的调用点（calls）
  startup   按需（OnDemand）负责人之外，每个文件的库与管线编译点数量与母本一致。逐文件判，不互相抵消
  resident  新增的进程级静态量不得持有 Metal 对象
  abort     新增分配点所在行不得直接 unwrap/expect，列为 REVIEW
比较前先去掉注释、字符串内容和仅测试编译的条目（#[test]、#[cfg(test)]、test 是 all(..) 直接参数的 #[cfg(all(..))]）。
any(..) 里的 test 不算仅测试：那段代码在正式构建里也会编译。
退出码 0 表示没有 FAIL。REVIEW 需要人工确认，MEASURE 只是量出的数，都不代表通过。
"""
import collections
import difflib
import json
import os
import pathlib
import re
import sys

ARMS = ("G", "GS", "FS", "F", "F2", "GP")
LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
APPLE = "graphics/src/apple"
_COMPILE = (
    r"\bnew_(?:library_with_(?:source|data|file)|default_library|render_pipeline_state|compute_pipeline_state)\w*\s*\("
    r"|\bnew(?:LibraryWith|DefaultLibrary|RenderPipelineStateWith|ComputePipelineStateWith)\w*"
)
COMPILE = re.compile(_COMPILE)
ALLOC = re.compile(
    _COMPILE
    # metal-rs 方法
    + r"|\bnew_(?:buffer|texture|heap|acceleration_structure|depth_stencil_state|sampler|command_queue)\w*\s*\("
    # 母本常用的 ObjC selector 写法（render.rs:69-94）
    + r"|\bnew(?:BufferWith|TextureWith|AccelerationStructure|HeapWith|DepthStencilStateWith|SamplerStateWith|CommandQueue)\w*"
    # 母本自带的包装函数和成组分配
    + r"|(?<!fn )(?<![A-Za-z0-9_.])(?:shared|buffer|texture|allocate_texture)\s*\("
    + r"|\b(?:Scaler|Targets)::new\s*\("
)
METAL = re.compile(
    r"\b(Buffer|Texture|Library|RenderPipelineState|ComputePipelineState|AccelerationStructure|Heap|CommandQueue|Device)\b"
)
STATIC = re.compile(r"^\s*(pub(\([a-z]+\))?\s+)?static\s|thread_local!")
ATTR = re.compile(r"#\[\s*(?:(test)|cfg\s*\(([^\]]*)\))\s*\]")


def test_only(m):
    """#[test]、#[cfg(test)]，或 test 是 all(..) 的直接参数。"""
    if m.group(1):
        return True
    expr = m.group(2).strip()
    if expr == "test":
        return True
    if not (expr.startswith("all") and expr[3:].lstrip().startswith("(") and expr.endswith(")")):
        return False
    depth, start, args = 0, expr.index("(") + 1, []
    for i in range(start, len(expr)):
        depth += (expr[i] == "(") - (expr[i] == ")")
        if depth < 0 or (expr[i] == "," and depth == 0):
            args.append(expr[start:i].strip())
            start = i + 1
    return "test" in args


def strip(text):
    """去掉注释和字符串内容，保留行号。"""
    out, i, n = [], 0, len(text)

    def skip(j, mark=""):
        out.append(mark + "\n" * text.count("\n", i, j))
        return j

    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = skip(n if j < 0 else j + 2)
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            i = skip(min(j + 1, n), '""')
        elif c == "r" and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")) and re.match(r'r#*"', text[i : i + 12]):
            hashes = len(re.match(r"r(#*)", text[i:]).group(1))
            j = text.find('"' + "#" * hashes, i + 2 + hashes)
            i = skip(n if j < 0 else j + 1 + hashes, '""')
        elif c == "'" and i + 2 < n and (text[i + 1] == "\\" or text[i + 2] == "'"):
            # 转义字符字面量（含 '\''）的结束引号在转义字符之后。
            j = text.find("'", i + 3 if text[i + 1] == "\\" else i + 2)
            i = skip(n if j < 0 else j + 1, "''")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def drop_tests(code):
    """去掉仅测试编译的条目，保留行号。输入须已 strip。"""
    out, i = [], 0
    for m in ATTR.finditer(code):
        if m.start() < i or not test_only(m):
            continue
        depth, j, end = 0, m.end(), len(code)
        while j < len(code):
            c = code[j]
            if c in "([":
                depth += 1
            elif c in ")]":
                depth -= 1
            elif c == ";" and depth == 0:
                end = j + 1
                break
            elif c == "{" and depth == 0:
                braces = 0
                while j < len(code):
                    braces += (code[j] == "{") - (code[j] == "}")
                    if braces == 0:
                        break
                    j += 1
                end = min(j + 1, len(code))
                break
            j += 1
        out.append(code[i : m.start()] + "\n" * code.count("\n", m.start(), end))
        i = end
    out.append(code[i:])
    return "".join(out)


def sources(root):
    base = root / APPLE
    if not base.is_dir():
        raise SystemExit(f"缺少 {base}")
    return {
        p.relative_to(root).as_posix(): drop_tests(strip(p.read_text(encoding="utf-8")))
        for p in sorted(base.rglob("*.rs"))
    }


FN = re.compile(r"\bfn\s+(\w+)")


def sites(code):
    """分配点的多重集，键为（所在函数名, 去空白后的该行）。"""
    out, current = collections.Counter(), ""
    for line in code.splitlines():
        m = FN.search(line)
        if m:
            current = m.group(1)
        hits = len(ALLOC.findall(line))
        if hits:
            out[(current, line.strip())] += hits
    return out


def owner_of(rel, owners):
    for name, spec in owners.items():
        for f in spec.get("files", ()):
            if rel == f or (f.endswith("/") and rel.startswith(f)):
                return name
    return None


def added(code, before):
    """真正新增或改动的行：(行号, 该行, 该行起到分号为止的语句)，以及被删掉的行。重复已有的行也算新增。"""
    new, old = code.splitlines(), before.splitlines()
    out, gone = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ("delete", "replace"):
            gone.extend(line.strip() for line in old[i1:i2])
        if tag in ("insert", "replace"):
            for j in range(j1, j2):
                if new[j].strip():
                    k = j
                    # 语句取到括号配平且见到分号为止，最多 60 行。
                    depth = new[k].count("(") - new[k].count(")")
                    while (depth > 0 or ";" not in new[k]) and k + 1 < len(new) and k < j + 60:
                        k += 1
                        depth += new[k].count("(") - new[k].count(")")
                    out.append((j + 1, new[j], " ".join(new[j : k + 1])))
    return out, gone


def audit(root, base, table):
    out = []
    owners = table.get("owners", {})

    def add(level, check, detail):
        out.append((level, check, detail))

    bench = root / APPLE / "bench219"
    total = 0
    if bench.is_dir():
        for entry in sorted(bench.iterdir()):
            if entry.name.startswith("."):
                continue
            if not entry.is_dir():
                add("REVIEW", "libs", f"约定外的文件 {entry.name}，确认没有被嵌入")
                continue
            if entry.name not in ARMS:
                add("FAIL", "libs", f"约定外的条目 {entry.name}")
                continue
            for lib in sorted(entry.iterdir()):
                if lib.name.startswith("."):
                    continue
                if lib.suffix != ".metal" or lib.stem not in LIBS:
                    add("FAIL", "libs", f"约定外的库 {entry.name}/{lib.name}")
                    continue
                size = lib.stat().st_size
                total += size
                add("MEASURE" if size else "FAIL", "libs", f"{entry.name}/{lib.name} {size} B")
    cap = table.get("package_cap_bytes")
    if cap is None:
        add("MEASURE", "libs", f"变体库合计 {total} B，未设上限，只量不判")
    else:
        add("PASS" if total <= cap else "FAIL", "libs", f"变体库合计 {total} B，上限 {cap} B")

    new, old = sources(root), sources(base)
    drift = 0
    for rel, code in new.items():
        before = old.get(rel, "")
        who = owner_of(rel, owners)
        lines, gone = added(code, before) if code != before else ([], [])
        # 净增数和“新写的分配行”取大者：删一个旧的、加一个新的，净增为 0 也要有负责人。
        # 新写的分配点要有负责人。按“所在函数 + 语句文本”认点：文本相同但换了函数的算移动，
        # 不算新增，单独报 REVIEW，因为同一句分配换了位置可能换了执行时机。
        new_sites, old_sites = sites(code) - sites(before), sites(before) - sites(code)
        gone_text = collections.Counter()
        for (_, text), n in old_sites.items():
            gone_text[text] += n
        fresh = moved = 0
        for (_, text), n in new_sites.items():
            same_text = min(n, gone_text[text])
            gone_text[text] -= same_text
            moved += same_text
            fresh += n - same_text
        if moved and who is None:
            add("REVIEW", "owner", f"{rel} 有 {moved} 个分配点被移动，确认执行时机没有变")
        grew = max(len(ALLOC.findall(code)) - len(ALLOC.findall(before)), fresh)
        # 别人文件里对已登记分配函数的调用，按 owners.json 的 calls 归到分配者名下。
        for name, spec in owners.items():
            for call in spec.get("calls", {}).get(rel, ()):
                if not ALLOC.search(call):
                    add("REVIEW", "owner", f"{rel} 的登记调用 {call} 不是分配写法，不抵扣")
                    continue
                listed = max(0, code.count(call) - before.count(call))
                if listed:
                    grew -= listed
                    add("PASS", "owner", f"{rel} 新增 {listed} 个登记的调用点，负责人 {name}")
        if grew > 0:
            if who is None:
                add("FAIL", "owner", f"{rel} 新增 {grew} 个分配点，没有登记负责人")
            else:
                add("PASS", "owner", f"{rel} 新增 {grew} 个分配点，负责人 {who}")
        if not (who and owners[who].get("class") == "OnDemand"):
            delta = len(COMPILE.findall(code)) - len(COMPILE.findall(before))
            if delta:
                drift += 1
                add("REVIEW", "startup", f"{rel} 库与管线编译点相对母本 {delta:+d}")
        for n, line, statement in lines:
            if STATIC.search(line) and METAL.search(statement):
                add("FAIL", "resident", f"{rel}:{n} 进程级静态量持有 Metal 对象")
            if ALLOC.search(line) and (".unwrap()" in statement or ".expect(" in statement):
                add("REVIEW", "abort", f"{rel}:{n} 分配失败会直接中止")
    for rel in old:
        if rel not in new:
            add("REVIEW", "owner", f"{rel} 被删除")
    if not drift:
        add("PASS", "startup", "按需负责人之外，各文件库与管线编译点数量与母本一致")
    return out


def render(results):
    for level, check, detail in results:
        print(f"{level} {check} {detail}")
    fail = sum(r[0] == "FAIL" for r in results)
    review = sum(r[0] == "REVIEW" for r in results)
    measure = sum(r[0] == "MEASURE" for r in results)
    print(f"audit219 fail={fail} review={review} measure={measure}")
    return fail


def find_d(start):
    env = os.environ.get("D")
    if env:
        return pathlib.Path(env)
    for p in (start, *start.parents):
        if (p / "baseline" / "src218").is_dir() and (p / "work").is_dir():
            return p
    raise SystemExit("找不到 D：请设置环境变量 D，或用 --base 指明母本")


def self_test(scratch):
    """最小复现：合成两棵目录树，确认每条规则都会触发。scratch 必须是空目录。"""
    scratch = pathlib.Path(scratch)
    if not scratch.is_dir() or any(scratch.iterdir()):
        raise SystemExit("self-test 需要一个空目录")
    base, root = scratch / "base", scratch / "root"
    pipeline = "fn compile() {\n    let l = d.new_library_with_source(a, &o)?;\n    let p = d.new_render_pipeline_state(&x)?;\n}\n"
    render_rs = "fn shared(d: &D) -> B {\n    let b = shared(d, n).unwrap();\n    b\n}\n"
    for tree in (base, root):
        (tree / APPLE).mkdir(parents=True)
        (tree / APPLE / "pipeline.rs").write_text(pipeline)
        (tree / APPLE / "render.rs").write_text(render_rs)
    table = {
        "package_cap_bytes": None,
        "owners": {
            "meter": {"class": "OnDemand", "files": [APPLE + "/meter/"]},
            "probe": {"class": "Transient", "files": [], "calls": {APPLE + "/scene.rs": ["super::gp::Targets::new("]}},
        },
    }

    def levels(results, level):
        return sorted(f"{r[1]} {r[2]}" for r in results if r[0] == level)

    clean = audit(root, base, table)
    assert not levels(clean, "FAIL") and not levels(clean, "REVIEW"), clean

    # 登记过的按需负责人、注释、字符串和测试代码都不算。
    (root / APPLE / "bench219" / "G").mkdir(parents=True)
    (root / APPLE / "bench219" / "G" / "daylight.metal").write_text("123456789")
    (root / APPLE / "meter").mkdir()
    (root / APPLE / "meter" / "core.rs").write_text(
        "fn run() {\n    let b = d.new_buffer(n, o);\n    let l = d.new_library_with_source(a, &o)?;\n}\n"
    )
    (root / APPLE / "notes.rs").write_text(
        "// d.new_buffer(n, o) in a comment\n"
        'const HELP: &str = "call shared(d, n) and newBufferWithLength:";\n'
        "#[cfg(all(test, target_os = \"macos\"))]\nfn probe(a: [u8; 4]) {\n    let t = d.new_texture(&desc).unwrap();\n}\n"
        "#[test]\nfn t() {\n    static KEEP: OnceLock<Buffer> = OnceLock::new();\n}\n"
        "#[cfg(all(target_os = \"macos\", test))]\nfn probe2() {\n    let t = d.new_texture(&desc).unwrap();\n}\n"
        "fn quotes() {\n    let q = '\\''; // d.new_buffer(n, o)\n    let c = '\"';\n    let s = \"d.new_heap(x)\";\n}\n"
    )
    ok = audit(root, base, table)
    assert not levels(ok, "FAIL") and not levels(ok, "REVIEW"), ok
    assert levels(ok, "MEASURE") == ["libs G/daylight.metal 9 B", "libs 变体库合计 9 B，未设上限，只量不判"], ok
    table["package_cap_bytes"] = 8
    assert levels(audit(root, base, table), "FAIL") == ["libs 变体库合计 9 B，上限 8 B"]
    table["package_cap_bytes"] = None

    # 约定外的库、母本式 ObjC 分配、包装函数、成组分配。
    (root / APPLE / "bench219" / "ZZ").mkdir()
    (root / APPLE / "bench219" / "README.md").write_text("notes")
    (root / APPLE / "bench219" / "G" / "apple.metal").write_text("x")
    (root / APPLE / "hiz.rs").write_text(
        "static KEEP: OnceLock<\n    Buffer,\n> = OnceLock::new();\n"
        "#[cfg(any(target_os = \"ios\", test))]\nfn build() {\n"
        "    let raw: *mut Object = msg_send![d, newBufferWithLength:n options:o];\n"
        "    let t = allocate_texture(d, &td).unwrap();\n"
        "    let s = Scaler::new(d, a, b);\n"
        "    e.set_vertex_buffer(0, Some(&b), 0);\n}\n"
    )
    # 一个文件少一处编译、另一个文件多一处，不得抵消。重复已有的 unwrap 行也要报。
    (root / APPLE / "pipeline.rs").write_text("fn compile() {\n    let l = d.new_library_with_source(a, &o)?;\n}\n")
    (root / APPLE / "scene.rs").write_text(
        "fn sneak() {\n    let p = d.new_render_pipeline_state(&x)?;\n    let g = super::gp::Targets::new(d, size)?;\n}\n"
    )
    (root / APPLE / "render.rs").write_text(render_rs + "fn again(d: &D) -> B {\n    let b = shared(d, n).unwrap();\n    b\n}\n")
    # C06-R2-08：跨行的 unwrap、同文件一删一增、不是分配写法的 calls、any(test, ..) 里的正式代码。
    (base / APPLE / "swap.rs").write_text("fn make() {\n    let a = d.new_buffer(n, o);\n}\n")
    (root / APPLE / "swap.rs").write_text("fn make() {\n    let t = d.new_texture(&desc);\n}\n")
    (root / APPLE / "wide.rs").write_text("fn make() {\n    let b = d.new_buffer(\n        size,\n        opts,\n    ).unwrap();\n}\n")
    (root / APPLE / "cfgs.rs").write_text(
        "#[cfg(all(any(test, feature = \"x\"), target_os = \"ios\"))]\nfn real() {\n    let q = d.new_command_queue();\n    helper::count(q);\n}\n"
    )
    table["owners"]["probe"]["calls"][APPLE + "/cfgs.rs"] = ["helper::count("]
    # C06-R3-09：同一句分配换了位置、超过 8 行的分配语句。
    (base / APPLE / "moved.rs").write_text("fn early() {\n    let a = d.new_buffer(n, o);\n}\nfn late() {\n}\n")
    (root / APPLE / "moved.rs").write_text("fn early() {\n}\nfn late() {\n    let a = d.new_buffer(n, o);\n}\n")
    (root / APPLE / "long.rs").write_text("fn make() {\n    let b = d.new_buffer(\n" + "        a,\n" * 12 + "    ).unwrap();\n}\n")
    bad = audit(root, base, table)
    assert levels(bad, "FAIL") == [
        "libs 约定外的库 G/apple.metal",
        "libs 约定外的条目 ZZ",
        f"owner {APPLE}/cfgs.rs 新增 1 个分配点，没有登记负责人",
        f"owner {APPLE}/hiz.rs 新增 3 个分配点，没有登记负责人",
        f"owner {APPLE}/long.rs 新增 1 个分配点，没有登记负责人",
        f"owner {APPLE}/render.rs 新增 1 个分配点，没有登记负责人",
        f"owner {APPLE}/scene.rs 新增 1 个分配点，没有登记负责人",
        f"owner {APPLE}/swap.rs 新增 1 个分配点，没有登记负责人",
        f"owner {APPLE}/wide.rs 新增 1 个分配点，没有登记负责人",
        f"resident {APPLE}/hiz.rs:1 进程级静态量持有 Metal 对象",
    ], levels(bad, "FAIL")
    assert levels(bad, "REVIEW") == [
        f"abort {APPLE}/hiz.rs:7 分配失败会直接中止",
        f"abort {APPLE}/long.rs:2 分配失败会直接中止",
        f"abort {APPLE}/render.rs:6 分配失败会直接中止",
        f"abort {APPLE}/wide.rs:2 分配失败会直接中止",
        "libs 约定外的文件 README.md，确认没有被嵌入",
        f"owner {APPLE}/cfgs.rs 的登记调用 helper::count( 不是分配写法，不抵扣",
        f"owner {APPLE}/moved.rs 有 1 个分配点被移动，确认执行时机没有变",
        f"startup {APPLE}/pipeline.rs 库与管线编译点相对母本 -1",
        f"startup {APPLE}/scene.rs 库与管线编译点相对母本 +1",
    ], levels(bad, "REVIEW")
    assert f"owner {APPLE}/scene.rs 新增 1 个登记的调用点，负责人 probe" in levels(bad, "PASS"), levels(bad, "PASS")
    render(bad)
    print("self-test ok")


def main(argv):
    if len(argv) == 3 and argv[1] == "--self-test":
        return self_test(argv[2])
    if len(argv) < 2 or len(argv) % 2:
        raise SystemExit(__doc__)
    here = pathlib.Path(__file__).resolve().parent
    root = pathlib.Path(argv[1])
    options = dict(zip(argv[2::2], argv[3::2]))
    unknown = set(options) - {"--base", "--owners"}
    if unknown:
        raise SystemExit(f"未知参数 {sorted(unknown)}")
    base = pathlib.Path(options["--base"]) if "--base" in options else find_d(here) / "baseline" / "src218"
    owners = pathlib.Path(options.get("--owners", here / "owners.json"))
    table = json.loads(owners.read_text(encoding="utf-8"))
    sys.exit(1 if render(audit(root, base, table)) else 0)


if __name__ == "__main__":
    main(sys.argv)
