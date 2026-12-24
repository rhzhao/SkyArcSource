"""Generate one reversible patch in memory and exercise its exact host encoder on CPU."""
from common import *
import difflib,subprocess,re
PIN={'scene.rs':'50f3fa2407adb2f140501e553f3b6772da80a176e0ea26b7b822d28838a4fae5',
     'review.rs':'a2d5a9e498aebbcd8908c8958bf9fd8fedaf83f2aac13be1c64ae9248afc3a2f',
     'pipeline.rs':'34f6ef79a82f4db22696fc9fc2c57b7ec72a9dc648fa0d25fee163b65091c873'}
def once(s,key,value):
    assert s.count(key)==1,key
    return s.replace(key,value,1)
def control():
    text={k:(L/k).read_text() for k in PIN}
    assert all(sha(text[k].encode())==v for k,v in PIN.items())
    assert sha((L/'bench219/F/daylight.metal').read_bytes())==F
    br=(D/'tools/metalhost/branch.rs').read_text()
    assert text['scene.rs'].endswith(br)
    assert sha(br.encode())=='126158a4f23d189e31a054ef2673d11199bcca320a4811b8b97ff940856fe5c4'
    patch=once(br,'mode,"F"|"TILE"','mode,"F"|"D3CUT"|"TILE"')
    patch=once(patch,'"F"|"TILE"=>false','"F"|"D3CUT"|"TILE"=>false')
    patch=once(patch,'        let mut prev=None;', '''        let d3cut = measured && r.mode == "D3CUT";
        if d3cut {
            let source = &city[7];
            assert!(source.facade && source.len == 1497126 && source.main_index_bytes219() == 4);
            assert_eq!(source.scenery.len(), 15);
            assert_eq!(source.scenery[1].far, 170763..379401);
            assert_eq!(source.scenery[2].far, 379401..565695);
            assert!(source.scenery.iter().all(&select));
        }
        let mut prev=None;''')
    patch=once(patch,'            emit(ix);\n        }\n        assert_eq!(r.pages,22);','''            if d3cut && page == 7 {
                assert_eq!(ix, 0..1497126);
                emit(0..379401);
                emit(379401..1497126);
            } else {
                emit(ix);
            }
        }
        if d3cut && r.capture {
            assert_eq!(r.trace.len(), 22);
            assert_eq!(r.trace[7], (7, 0, 379401, 4, false));
            assert_eq!(r.trace[8], (7, 379401, 1497126, 4, false));
        }
        assert_eq!(r.pages,22);''')
    s=once(text['scene.rs'],br,patch)
    guard='''    if mode == "D3CUT" {
        assert!(pts == [490] && period == 0 && warm == 1 && reps == 1 && capture);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some());
        assert!(["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
            .iter().all(|k| env::var_os(k).is_none()));
    }
'''
    key='    let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));\n'
    rev=once(text['review.rs'],key,key+guard)
    key='                    let id=s.experiment218.library;\n'
    rev=once(rev,key,key+'''                    if mode == "D3CUT" {
                        assert_eq!(id, 2);
                        assert_eq!(lab::lib_sha(id), "'''+F+'''");
                    }
''')
    new={'scene.rs':s,'review.rs':rev}
    p=''
    for name,body in new.items():
        ref='graphics/src/apple/'+name
        p+=''.join(difflib.unified_diff(text[name].splitlines(True),body.splitlines(True),'a/'+ref,'b/'+ref))
    save('D3CUT.patch',p)
    save('applied.sha256',''.join(sha(new.get(k,text[k]).encode())+'  graphics/src/apple/'+k+'\n' for k in PIN))
    expected=only490()
    table('D3CUT.csv',','.join(expected[0]),[list(x.values()) for x in expected])
    return new,patch,guard
def test(name):
    assert re.fullmatch(r'probe[a-z0-9_]{0,16}',name)
    out=J/name;out.mkdir(exist_ok=False)
    new,patch,guard=control()
    t=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin')
    for value in new.values():
        subprocess.run([t/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],
                       input=value,text=True,cwd=out,stdout=subprocess.DEVNULL,check=True)
    source=(J/'probe.rs.in').read_text()
    source=once(once(source,'@@ENCODER@@',patch),'@@GUARD@@',guard)
    (out/'probe.rs').write_text(source)
    subprocess.run([t/'rustc','-O','--cfg','test','--edition=2021','probe.rs','-o','probe'],cwd=out,check=True)
    for key in ['ATLAS_REFERENCE','ATLAS_DISTRICTS','ATLAS_CLAY','SKYARC_MOBILE_BUDGET']:os.environ.pop(key,None)
    for case in ['F','TILE','D3CUT','warm','prime','off','width','bounds','coverage','tag','camera','variant','order','budget','clay']:
        env=dict(os.environ,SKYARC_MOBILE_BUDGET='1')
        if case=='budget':env.pop('SKYARC_MOBILE_BUDGET')
        if case=='clay':env['ATLAS_CLAY']='1'
        r=subprocess.run([out/'probe',case],cwd=out,env=env,capture_output=True,text=True)
        if case in ['F','TILE','D3CUT','warm','prime','off']:
            assert r.returncode==0,(case,r.stderr)
            print(case,r.stdout.strip())
        else:
            assert r.returncode!=0 and 'assertion' in r.stderr,(case,r.stderr)
            print(case,'rejected')
    listed([J/'control.py',J/'probe.rs.in',D/'tools/metalhost/branch.rs',L/'bench219/F/daylight.metal',*[L/k for k in PIN],
            t/'rustc',t/'rustfmt',R/'expected_f.csv',R/'expected_tile.csv',R/'replay1/decoded_tiles.csv'],'control_inputs.sha256')
if __name__=='__main__':test(sys.argv[1])
