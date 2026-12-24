"""Reproduce the V1 checks locally. No cargo, application, device or GPU work."""
from __future__ import annotations
import hashlib
import importlib.util
import ast
import math
import zlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

import patch

HERE = Path(__file__).resolve().parent
BASE = patch.D / "baseline"
B = BASE / "src218"
APPLE = B / patch.APPLE


def other(role):
    path = patch.D / "jobs" / ("05" if role in ("V2", "V3") else "02" if role=="G1" else "01") / ("R3" if role in ("V2","V3") else "R2") / role / "patch.py"
    print("peer",path.parent.parent.name,role,hashlib.sha256(path.read_bytes()).hexdigest())
    spec = importlib.util.spec_from_file_location('test_'+role, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_frozen():
    for manifest, expected in [
        ("218", "82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6"),
        ("A1", "03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513"),
    ]:
        assert hashlib.sha256((BASE/(manifest+".sha256")).read_bytes()).hexdigest()==expected
    for line in (BASE/"A1.sha256").read_text().splitlines():
        sha, name = line.split()
        entry = BASE / 'A1' / name
        assert hashlib.sha256(entry.read_bytes()).hexdigest()==sha
        if name=="post.metal":
            continue
        text=entry.read_text()
        assert '[[primitive_id]]' not in text
        def body(sig):
            assert text.count(sig)==1
            return text.split(sig,1)[1].split('\n}',1)[0]
        vs = body("vertex facade_vsOutput facade_vs(")
        unpack = body("MeshIn unpack_survey(")
        place = body("Surface place(")
        assert 'normal_material.xyz, 127)' in vs and 'unpack_survey(' in vs and '= place(' in vs
        assert '== 127) ? 3.5' in unpack and 'return MeshIn {vertex_.p,' in unpack
        assert re.search(r'= g\.origin;\s+metal::float3 (p_\d+) = \w+ - \w+\.xyz;',place)
        assert re.search(r'metal::float4x4 (\w+) = g\.vp;[^}]*return Surface \{\1 \* metal::float4\(p_\d+, 1\.0\)',place)
        assert all(s in place for s in ('.part == 4.0','.part == 88.0','.part == 87.0','.part >= 70.0','.part > 9.5','.part == 6.0'))
        print("frozen static facade path", name, sha[:16])
    assert 'vp: vp.to_cols_array()' in (APPLE/'frame.rs').read_text()
    assert 'origin: s.p.extend(0.)' in (APPLE/'frame.rs').read_text()


def compose(out, files):
    src = files[patch.GEOM]
    scene = files[patch.SCENE]
    core = files[patch.CORE]
    # Independent guards and public hook compatibility. Never call a peer's apply().
    for v,o in [(False,False),(True,False),(False,True),(1,True)]:
        try:
            patch.apply_edge_candidate(B,vs_passed=v,vo_passed=o)
        except ValueError as exc:
            assert "require new VS and VO" in str(exc)
        else:
            raise AssertionError("ungated V candidate")
    for path in (B,HERE):
        try:
            patch.apply(path)
        except ValueError as exc:
            assert 'below D/work' in str(exc)
        else:
            raise AssertionError("invalid destination accepted")
    try:
        patch.render_hook(files[patch.RENDER])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate render hook accepted")
    for g,s in [(src,scene),((APPLE/'geometry.rs').read_text(),scene)]:
        try:
            patch.transform(g,s)
        except ValueError:
            pass
        else:
            raise AssertionError("duplicate input accepted")
    for path, content in files.items():
        (out/path.name).write_text(content)
    if not os.environ.get("V1_CHECK_PEERS"):
        print("duplicate/frozen/out-of-tree rejection PASS. V1_CHECK_PEERS=1 for R2/R3 hooks")
        return
    # Apply only pure functions to an in-memory map. Order mirrors the
    # collector, including I2/I1's deferred render/mod hooks and G1.
    host={n:(APPLE/n).read_text() for n in ("trial.rs","scene.rs","geometry.rs","render.rs","pipeline.rs","mod.rs")}
    i2=other("I2")
    i1=other("I1")
    host["trial.rs"]=i2.trial(host["trial.rs"])
    host.update({path.name:body for path,body in files.items()})
    c03=other("C03")
    for name,a,b in c03._edits():
        target=Path(name).name
        if target in host:
            host[target]=patch._once(host[target],a,b)
    host["render.rs"]=i2.render(host["render.rs"])
    for n in ("render.rs","mod.rs"):
        host[n]=i1.hooks_source(n,host[n],False)
    gp=other("G1")
    for n,_,_ in gp.host_edits():
        if n not in host:
            host[n]=(APPLE/n).read_text()
    host=gp.host_sources(host,g3=True,gi=True)
    v3=other("V3")
    _,change=v3.prepare(host.__getitem__)
    import runpy
    motion=runpy.run_path(str(patch.D/"jobs/01/R2/I2/motion_patch.py"))
    m=motion["transform"](host["trial.rs"])
    assert motion["transform"](m,True)==host["trial.rs"]
    (out/"motion_trial.rs").write_text(m)
    (out/"v3_render.rs").write_text(change["render.rs"])
    for arm in ("baseline","edge"):
        alt=dict(host)
        if arm=="edge":
            alt["v219.rs"]=patch._edges(alt["v219.rs"])
        _,combined=v3.prepare(alt.__getitem__)
        render=combined["render.rs"]
        chain=["            scene.encode(", "let mut receipt219 =", "self.layer.next_drawable()", "scene.cancel_uploads(cmd);", "t.observe(", "cmd.present_drawable(drawable);", "        cmd.commit();\n        // I2-220 postcommit","t.committed219();","t.diagnostic_finished(cmd);", "t.save_photo(cmd", "!receipt.commit()"]
        points=[render.index(token) for token in chain]
        assert points==sorted(points)
        print(arm, "V1 → C03/I2/I1 → G1 → V3 → motion and receipt order PASS")

    assert 'super::v3::observe_draw(self,width,&ix);' in change["geometry.rs"]
    assert 'super::v3::begin_calls();' in change["scene.rs"]
    for n in ("scene.rs","geometry.rs","v219.rs"):
        (out/("v3_"+n)).write_text(change[n])
    print("I2/I1/V1/C03/G1(+G3,GI)/V3 prepare PASS. Physical A draw and subset preserved")
    # V-B is a separate, optional copy only. Never required for the main path.
    if os.environ.get("V1_CHECK_VB"):
        v2=other("V2")
        host.update(v2._adapter(*(host[n] for n in ("mod.rs","geometry.rs","scene.rs","pipeline.rs","render.rs","v219.rs"))))
        assert "fn hiz_query219" in host["geometry.rs"]
        v3.prepare(host.__getitem__,True)
        print("Optional independent V2 overlay and V3 V-B hook preflight PASS")
    print("transforms", [(p.name,hashlib.sha256(x.encode()).hexdigest()) for p,x in files.items()])


def harness(out, files):
    geom = files[patch.GEOM]
    segment=geom[geom.index('#[path = "v219.rs"]'):geom.index('    pub(super) fn has_trees(')]
    (out/'geometry.rs').write_text("use super::*;\n"+segment+"}\n")
    (out/'v219.rs').write_text(files[patch.CORE])
    (out/'c04b219.rs').write_text(files[patch.CUTTER].split('#[cfg(test)]')[0])
    stage=(B/'crates/sky-world/src/kovik.rs').read_text().split('#[cfg(all(test')[0]
    (out/'kovik.rs').write_text(stage.replace('../../../graphics/',str(B/'graphics')+'/'))
    scene=files[patch.SCENE]
    subset=scene[scene.index("fn subset<'a>("):scene.index('// Same uniforms, material functions, depth state')]
    city=scene[scene.index('        // V219 city begin'):scene.index('        // V219 city end')]
    # Miniature synthetic pages intentionally differ from the 218 asset inventory.
    # Only the fixed size table is substituted in this unit. forensic.py uses
    # the unmodified production layout and all 22 real packets.
    city=patch._once(city,'v219::layout(page,','fixture_layout(page,')
    (out/'scene.rs').write_text("""
use super::{geometry::{self, Geometry}, Encoder, Range, Tile, Stats, Uniforms, View, Pipes};
fn fixture_layout(page:usize,parents:usize,count:u32,width:u32,witness:u32,
    mode:geometry::v219::Mode)->bool {
    page < 23 && (page==0 || (parents>0 && count>0 && count%3==0)) &&
        matches!(width,2|4) && (width==witness || (width==2 && witness==4 && mode==geometry::v219::Mode::Observe))
}
pub(super) struct Scene { pub(super) city:Vec<Geometry>,pub(super) experiment218:Stats, pub(super) receipt219: Option<geometry::v219::Receipt>, pub(super) edges219: geometry::v219::Edges }
"""+subset+"""
impl Scene {
    pub(super) fn draw(&mut self, u:Uniforms,e:&Encoder,map:bool,v:View) {
        let measured = true;
        let clip = [0u8;4];
        let detail = 1.;
        let visible=|_:&[u8;4],t:&Tile|t.visible;
        let range=|t:&Tile,_:f32|t.detail;
        let pipes=Pipes{facade:1};
        let town=&2;
"""+city+"    }\n}\n")
    (out/'cpu.rs').write_text((HERE/'harness.rs').read_text())


def fixtures(work):
    path = (APPLE/'route/nora.rs').read_text()
    knots = ast.literal_eval(path.split("const PATH: [Knot; 8] = ",1)[1].split(";",1)[0])
    pan = ast.literal_eval(path.split("let pan = ",1)[1].split(";",1)[0])
    with (work/"poses.txt").open("x") as out:
        for t in [5., 6.2, 6.7, 215/30, 8.8, 16.8]:
            i=next(i for i,b in enumerate(knots[1:]) if b[0]>=t)
            a,b=knots[i],knots[i+1]
            h=b[0]-a[0]
            u=(t-a[0])/h
            p,v=[],[]
            for j in range(3):
                c0,c1,c2=a[1][j],h*a[2][j],0.5*h*h*a[3][j]
                d,e,f=b[1][j]-c0-c1-c2,h*b[2][j]-c1-2*c2,h*h*b[3][j]-2*c2
                c3,c4,c5=10*d-4*e+.5*f,-15*d+7*e-f,6*d-3*e+.5*f
                p.append(c0+u*(c1+u*(c2+u*(c3+u*(c4+u*c5)))))
                v.append((c1+u*(2*c2+u*(3*c3+u*(4*c4+u*5*c5))))/h)
            ease=u**3*(10+u*(-15+6*u))
            yaw=math.degrees(math.atan2(v[0],-v[2]))+pan[i]+ease*(pan[i+1]-pan[i])
            pitch=a[5]+ease*(b[5]-a[5])
            print(t,*p,yaw,pitch,file=out)
    hashes=(BASE/"218.sha256").read_text()
    for atlas,name in [("150","01"),("154","08")]:
        rel=f"graphics/assets/atlas{atlas}/{name}.z"
        data=(B/rel).read_bytes()
        assert f"{hashlib.sha256(data).hexdigest()}  {rel}" in hashes
        (work/(name+".bin")).write_bytes(zlib.decompress(data))
    os.environ['FIXTURES219']=str(work)
    (work/"cpu"/"district.rs").write_text((HERE/"district.rs").read_text())


def check_costs(work):
    import csv, itertools, costs
    pages=[[]]
    for packet in ("01","08"):
        pages.extend(costs.packet((work/(packet+".bin")).read_bytes()))
    count=costs.counter(pages)
    with (work/"port.csv").open() as f:
        for name,samples in itertools.groupby(csv.DictReader(f),lambda row:row["packet"]):
            page=1 if name=="01" else 2
            results=[]
            for sample,rows in itertools.groupby(samples,lambda row:row["sample"]):
                records=list(rows)
                inputs=[]
                for r in records:
                    tile=int(r["tile"])
                    start,end=pages[page][tile][:2]
                    args=(page,tile,start,end,int(r["first"]),int(r["count"]))
                    assert count(*args)[1]==int(r["vertices"])
                    inputs.append((*args,int(r["plane"])))
                result=costs.totals(inputs,count)
                assert result[0]==1
                assert result[1]==len(records)
                assert result[3]==sum(int(r["count"])*4 for r in records)
                assert result[4]==sum(int(r["count"])*4 for r in records if int(r["plane"]))
                assert result[6]==sum(int(r["vertices"]) for r in records if int(r["plane"]))
                results.append(result)
            print("Independent V3 cost join",name,"frames",len(results),"draw_V",sum(r[2] for r in results),
                  "omit_bytes",sum(r[4] for r in results),"omit_vertices",sum(r[6] for r in results))


def main():
    (HERE/"tmp").mkdir(exist_ok=True)
    os.environ["TMPDIR"]=str(HERE/"tmp")
    rust=Path((B/".local/rust-home").read_text().strip())/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
    work=Path(tempfile.mkdtemp(prefix="checks-",dir=HERE/"tmp"))
    os.environ['CLANG_MODULE_CACHE_PATH']=str(work/'clang')
    print("V1 package SHA256",patch.fingerprint(),work,flush=True)
    check_frozen()
    files=patch.plan(B)
    compose(work,files)
    for path in work.glob('*.rs'):
        subprocess.run([rust/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout',path],check=True,stdout=subprocess.DEVNULL)
    print("rustfmt parse PASS", flush=True)
    import typecheck
    typecheck.check(work, files, rust, B)
    unit=work/'cpu'
    unit.mkdir()
    harness(unit,files)
    fixtures(work)
    import check_submission
    check_submission.check(unit,files[patch.RENDER],rust)
    subprocess.run([rust/'rustc','--edition=2021','--test','cpu.rs','-o','cpu_test'],cwd=unit,check=True)
    locked=subprocess.run([unit/'cpu_test','--test-threads=1','locked_v_never_skips','physical_split_is_a_hard_failure_even_with_identical_indices'],cwd=unit,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(re.sub(r'; finished in [^\n]+','',locked.stdout))
    locked.check_returncode()
    (unit/'v219.rs').write_text(patch._edges(files[patch.CORE]))
    subprocess.run([rust/'rustc','--edition=2021','--test','cpu.rs','-o','edges_test'],cwd=unit,check=True)
    result=subprocess.run([unit/'edges_test','--test-threads=1','--nocapture','--skip','locked_v_never_skips'],cwd=unit,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(re.sub(r'; finished in [^\n]+','',result.stdout))
    result.check_returncode()
    check_costs(work)


if __name__=='__main__':
    main()
