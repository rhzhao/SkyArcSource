"""clean/: the build 231 source with this stage's client change, without any laboratory hook."""
import os,re,shutil,subprocess
A='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/f231'
F=['Cargo.toml','Cargo.lock','graphics/Cargo.toml','platform/Apple/build-native.sh']+['graphics/src/apple/%s.rs'%n for n in 'geometry host mod render scene ui review review_conditions distant'.split()]+['bench/render024/edges.rs','bench/render024/roll_review.rs']
subprocess.run(['rsync','-a','--delete','--exclude','target','--exclude','.git',A+'/','clean/'],check=True)
for f in F:
    s=open('engine/'+f).read()
    if f.endswith('scene.rs'):
        T='#[cfg(all(test,target_os="macos"))]'; N='#[cfg(not(all(test,target_os="macos")))]'
        def cut(a,b,new='',keep=False):
            global s
            i=s.index(a); assert s.count(a)==1,a; j=s.index(b,i); s=s[:i]+new+s[j if keep else j+len(b):]
        cut('        '+T+'\n        let color = color.filter','Relaxed));\n')
        cut('    #[cfg(all(test, target_os = "macos"))]\n    pub(super) fn lod01_wait','triangles())\n    }\n')
        cut('            '+T+'\n            super::lod01::dump(pages','&m);\n')
        cut('                '+T+'\n                if let Some(r)=super::lod01::ray_mesh(pages',N+'\n')
        cut('            '+T+'\n            if let Some(r)=super::lod01::ray_mesh(0)',N+'\n')
        cut('        '+T+'\n        super::lod01::dump(0','&city);\n')
        cut('        '+T+'\n        let unlimited',N+'\n        let unlimited = false;\n')
        s=s.replace('            unlimited || tile.center','            tile.center')
        cut('        '+T+'\n        {\n            let back','        // Everything that is not a flight','        // Everything that is not a flight')
        for _ in (0,1):
            i=s.index('            '+T+'\n            let lod01 = !map'); e='            let lod01 = false;\n'; j=s.index(e,i); s=s[:i]+s[j+len(e):]
        a='for (_page,m) in self.city.iter().enumerate().filter(|x| far.is_none() || !self.distant.has(x.0, x.1)).filter(|_x|{#[cfg(all(test,target_os="macos"))] {!lod01 || !super::lod01::ready(_x.0)} #[cfg(not(all(test,target_os="macos")))] {!lod01}}) {'
        assert s.count(a)==2; s=s.replace(a,'for (_, m) in self.city.iter().enumerate().filter(|x| far.is_none() || !self.distant.has(x.0, x.1)) {')
        for k,r in (('true','0.18'),('false','detail')):
            v='sides' if k=='true' else 'clip'
            s,n=re.subn(r'\|t\| \{\n\s+let pass = visible\(&%s, t\) && range\(t, %s\);\n.*\n\s+super::lod01::count\(%s.*\n\s+pass\n\s+\}'%(v,re.escape(r),k),'|t| visible(&%s, t) && range(t, %s)'%(v,r),s); assert n==1,k
        s=s.replace('    pub(super) depth: Texture,','    depth: Texture,')
        assert 'lod01' not in s
    if f.endswith('/mod.rs'):
        a='#[cfg(all(test,target_os="macos"))]\nmod lod01;\n'; assert a in s; s=s.replace(a,'')
    if f.endswith('distant.rs'):
        i=s.index('#[cfg(all(test, target_os = "macos"))]\nthread_local!'); e='fn reflected() -> f32 {\n    REFLECTED\n}\n'; j=s.index(e); s=s[:i]+s[j+len(e):]; s=s.replace('reflected()','REFLECTED').replace('    pub(super) learnt: Cell<u32>,','    learnt: Cell<u32>,')
        h='            #[cfg(all(test, target_os = "macos"))]\n            let wet = if mirror && CLIPPED.get() { 0 } else { wet };\n'; assert h in s; s=s.replace(h,''); assert 'CLIPPED' not in s and 'TRIED' not in s
    if f.endswith('distant.rs'):
        i=s.index('    #[cfg(all(test, target_os = "macos"))]\n    pub fn wait'); e='            std::thread::yield_now();\n        }\n    }\n'; j=s.index(e,i); s=s[:i]+s[j+len(e):]
    left=[l for l in s.splitlines() if 'lod01' in l]; 
    if left: print(f,left)
    os.makedirs(os.path.dirname('clean/'+f) or '.',exist_ok=True); open('clean/'+f,'w').write(s); shutil.copymode('engine/'+f,'clean/'+f)
subprocess.run(['rsync','-a','--exclude','target','engine/crates/sky-lod','clean/crates/'],check=True)
r=subprocess.run(['diff','-ruN','-x','target','-x','.git',A,'clean'],capture_output=True,text=True).stdout
r=re.sub(r'^diff -ruN.*\n','',r,flags=re.M)
r=re.sub(r'^--- '+re.escape(A)+r'/(\S+).*$',r'--- a/\1',r,flags=re.M); r=re.sub(r'^\+\+\+ clean/(\S+).*$',r'+++ b/\1',r,flags=re.M)
open('change.patch','w').write(r); print(len(r.splitlines()),'lines',len(re.findall(r'^\+\+\+ ',r,flags=re.M)),'files')
