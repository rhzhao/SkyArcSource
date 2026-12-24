from pathlib import Path
import shutil,os
d=Path(os.environ['D'])
p=d/'probe-frames'
if not p.exists():
 import subprocess
 subprocess.run(['cp','-cR',str(d/'lab207'),str(p)],check=True)
for f in ['graphics/src','graphics/shaders','crates/sky-sim/src','crates/sky-world/src','bench/render024']:
 shutil.copytree(Path(f),p/f,dirs_exist_ok=True)
shutil.copy2('graphics/native_shaders.rs',p/'graphics/native_shaders.rs')
q=p/'graphics/src/apple/review_conditions.rs'
t=q.read_text()
a='for repeat in 0..2 {\n                            if repeat == 1 {'
assert t.count(a)==1
t=t.replace(a,'''for repeat in 0..12 {
                            if repeat%2==1 || env::var_os("FORCE_ALL").is_some() {''')
a='                                read.save();'
assert t.count(a)==1
t=t.replace(a,'''                                read.save();
                                if seq == 11 { return; }''')
q.write_text(t)
q=p/'graphics/src/apple/scene.rs'
t=q.read_text()
a='''                self.encode_snapshot(d, before, t, v, session, false);
            }
            before.commit();'''
assert t.count(a)==1
t=t.replace(a,'''                if std::env::var_os("OLD_WARM").is_none() {self.encode_snapshot(d, before, t, v, session, false);}
            }
            before.commit();''')
a='''            let status = before.status();'''
assert t.count(a)==1
t=t.replace(a,'''            if let Ok(arg)=std::env::var("MORE_WARM") {
                for _ in 0..arg.parse::<usize>().unwrap() {
                    let cmd=queue.new_command_buffer();
                    self.invalidate_shadows();
                    self.encode_snapshot(d,cmd,t,v,session,false);
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                }
            }
            let status = before.status();''')
q.write_text(t)
