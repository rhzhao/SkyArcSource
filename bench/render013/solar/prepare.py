"""Rebuild an isolated device lab from the saved 179 harness and 180 sources."""
from pathlib import Path
import os, shutil, sys, subprocess

base=Path(__file__).resolve().parents[3]
root=Path(os.environ.get('FROZEN',str(base)))
prev=Path(os.environ["D"])/"src179"
out=Path(os.environ["E"])
ver=int(sys.argv[1])
assert ver in (181,182)
dst=out/f"src{ver}"
apple=dst/'graphics/src/apple'
if (not out.is_absolute() or Path('/Volumes/SkyArcStorage/Diagnostics') not in out.resolve().parents
        or prev.is_symlink() or (prev/'.git').exists() or dst.exists() or (out/f"carrier{ver}").exists()):
    raise ValueError("Use an archived source and a fresh diagnostic destination on SkyArcStorage")
if not dst.exists():
    subprocess.run(["cp","-cR",str(prev),str(dst)],check=True)
    apple.rename(out/f'carrier{ver}')
assert dst != root and dst.parent==out and (out/f'carrier{ver}').exists()
(dst/"reports/apple163").mkdir(parents=True,exist_ok=True)
for item in ("poses.txt","extra.txt"):shutil.copy2(base/"reports/apple163"/item,dst/"reports/apple163"/item)
for name in ("graphics/src/apple","graphics/shaders"):
    shutil.copytree(root/name,dst/name,dirs_exist_ok=True)
for name in ("graphics/native_shaders.rs","graphics/build.rs","platform/Apple/build-native.sh","graphics/Cargo.toml","Cargo.lock"):
    shutil.copy2(root/name,dst/name)
for name in ('render.rs','trial.rs'):
    shutil.copy2(prev/'graphics/src/apple'/name,apple/name)
def sub(p,a,b):
    p=dst/p
    s=p.read_text()
    assert s.count(a)==1,(p,a,s.count(a))
    p.write_text(s.replace(a,b))
for p in ("graphics/Cargo.toml","Cargo.lock"):
    sub(p,'version = "0.10.14"',f'version = "0.10.{ver-166}"')
sub('platform/Apple/build-native.sh','CFBundleVersion="180"',f'CFBundleVersion="{ver}"')
s=apple/'scene.rs'
p=apple/'pipeline.rs'
t=apple/'trial.rs'
n=dst/'graphics/native_shaders.rs'
sub(s,'pub(super) mist_test: MistTest,','pub(super) urban_arm: u8,\n    pub(super) mist_test: MistTest,')
sub(s,'mist_test: MistTest::Normal,',"urban_arm:b'A', mist_test: MistTest::Normal,")
if ver==181:
    sub(t,'b"AFGSMBLC"','b"AFGHSTU"')
    # Compile a second library. Control and all real colour draws keep the original library.
    sub(n,'    fs::write(dir.join("post.metal")', '''    let mut lab = scene(true);
    let tree = section(&lab, "@fragment fn tree_fs(", "let rgb=leaf.rgb/leaf.a;").to_owned();
    lab.push_str("\\n@fragment fn flat_fs(s:Surface)->@location(0) vec4f {return vec4f(s.paint.xyz,1.); }\\n");
    for name in ["mask_fs","treeflat_fs"] {
        lab.push_str(&tree.replace("tree_fs(", &format!("{name}(")));
        lab.push_str("return leaf;}\\n");
    }
    fs::write(dir.join("probe.metal"), compile(&lab,true)).unwrap();
    fs::write(dir.join("post.metal")''')
    sub(p,'        if alpha {','        if fs=="mask_fs" { a.set_write_mask(MTLColorWriteMask::empty()); }\n        if alpha {')
    names=dict(mask=("grove","mask"),treeflat=("grove","treeflat"),cityflat=("facade","flat"),townflat=("settlement","flat"),landflat=("land","flat"),ridgeflat=("ridge","flat"),seaflat=("sea","flat"))
    sub(p,'pub(super) struct Programs {','pub(super) struct Programs {\n'+''.join(f'    pub {x}: Pipe,\n' for x in names))
    sub(p,'        let shader = d.new_library_with_source(src, &opt)?;', '''        let shader = d.new_library_with_source(src, &opt)?;
        let probe=d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"),"/probe.metal")),&opt)?;
        let lab=|vs,fs|make(d,&probe,vs,fs,false);''')
    sub(p,'            air: pipe("air_vs", "air_fs")?,',''.join(f'            {x}:lab("{v}_vs","{f}_fs")?,\n' for x,(v,f) in names.items())+'            air: pipe("air_vs", "air_fs")?,')
    sub(s,'e.set_render_pipeline_state(if m.facade { &pipes.facade } else { &pipes.town });',"""e.set_render_pipeline_state(match (self.urban_arm,m.facade) {
          (b'F',true)=>&pipes.cityflat, (b'F',false)=>&pipes.townflat,
          (_,true)=>&pipes.facade, (_,false)=>&pipes.town });""")
    for x,arm in (('land','H'),('ridge','H'),('sea','S')):
        sub(s,f'e.set_render_pipeline_state(&pipes.{x});',f"e.set_render_pipeline_state(if self.urban_arm==b'{arm}' {{ &pipes.{x}flat }} else {{ &pipes.{x} }});")
    a=s.read_text()
    start=a.index('        e.set_render_pipeline_state(&pipes.grove);')
    end=a.index('        e.set_depth_stencil_state(&self.alpha);',start)
    x=a[start:end]
    sub(s,x,'''        if self.urban_arm==b'U' {
            fine.sort_by(|(a,_),(b,_)| a.center.distance_squared(absolute).total_cmp(&b.center.distance_squared(absolute)));
        }
        let trees=|pipe:&RenderPipelineStateRef|{
'''+x.replace('&pipes.grove','pipe').replace('in fine {','in &fine {')+'''        };
        // Keep alpha rejection on the colour pass even on an exact depth tie.
        if self.urban_arm==b'T' {trees(&pipes.mask);}
        trees(if self.urban_arm==b'G' {&pipes.treeflat} else {&pipes.grove});
''')
else:
    exec(Path(__file__).with_name('second.py').read_text())
