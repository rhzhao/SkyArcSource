from pathlib import Path
def rep(f,a,b):
 p=Path(f);s=p.read_text();assert a in s,(a,f);p.write_text(s.replace(a,b))
for p in ('integrate.py','build.sh','run.py'):rep(p,'/Materials211','/Sprint217')
rep('build.sh','--features apple-native ','--features apple-native,arc49 ')
rep('replay.rs','let source = list.map(shader).concat();','let source = generate211::arc49::textured(&list.map(shader).concat(), 11);')
rep('integrate.py','def gen(s):','def gen(s):\n    s = once(s,"mod arc49;", "pub(super) mod arc49;")')
rep('replay.rs','let sea=env::var_os("M211_SEA").is_some();','let switches=env::var("M211_SEA").unwrap_or_else(|_|"00".into()); assert!(matches!(switches.as_str(),"00"|"01"|"10"|"11"));')
rep('replay.rs',"scene.sea_proof=sea && arm=='B';",'''let sea=switches.as_bytes()[usize::from(arm=='B')]==b'1';
                            scene.sea_proof=sea;''')
rep('replay.rs','encode_ms,allocated,pending','encode_ms,allocated,pending,sea,skip')
rep('replay.rs','{cpu:.6},{},{}",d.current_allocated_size(),scene.streaming()', '{cpu:.6},{},{},{},{}",d.current_allocated_size(),scene.streaming(),scene.sea_proof as u8,scene.sea_hidden as u8')
rep('replay.rs','(0..=30).map(|i|7.55+i as f32/30.)','(234..=273).map(|i|i as f32/30.)')
rep('replay.rs','let count=if timed {8} else if stages_run {4}', 'let count=if timed {8} else if stages_run {4}')
rep('replay.rs','let warm=if photos||trace {0}', 'let warm=if photos||trace {0}')
rep('run.py',"if mode=='stream':env['SKYARC_STREAM211']=str(dst/'stream.csv')","if mode=='stream':env['SKYARC_STREAM211']=str(dst/'stream.csv')")
p=Path('run.py'); s=p.read_text()
a=s.index("    src=D/'proof'/");b=s.index('    dst=',a)
s=s[:a]+'''    left,right=(name.split('XvsX') if 'XvsX' in name else ('AA',name))
    def arm(k):
        shader={'AA':'AA','BB':'M03stable','Checked':'M03stable','SEA':'AA'}.get(k,k)
        return D/'proof'/shader, int(k in ('Checked','BB','SEA') or k.startswith('Mix'))
    base,left_sea=arm(left)
    src,right_sea=arm(right)
    assert (src/'hardware.metal').exists() and (base/'hardware.metal').exists()
'''+s[b:]
a=s.index("    if name in ('Both'"); b=s.index("    (dst/'inputs.json')",a)
s=s[:a]+'''    env['M211_SEA']=str(left_sea)+str(right_sea)
    if left!='AA':env['M211_BASE']=str(base)
    manifest=dict(spec=spec,base=left,left_sea=left_sea,right_sea=right_sea,started=time.time(),binary=digest(exe),
                  sources={p.name:digest(p) for p in src.glob('*.metal')},
                  control={p.name:digest(p) for p in base.glob('*.metal')})
'''+s[b:];p.write_text(s)
