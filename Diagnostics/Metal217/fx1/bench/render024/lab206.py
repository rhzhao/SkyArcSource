"""Use the shipping libraries, header and selectors in both arms, in a private copy."""
import shutil,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
assert root.name=='lab206' and 'Diagnostics' in root.parts and not root.exists()
shutil.copytree(root.parent/'edge205',root,symlinks=True)
for name in ['graphics/src','graphics/shaders','graphics/native_shaders.rs','platform/Apple/build-native.sh','platform/Apple/duo-flight.py']:
    if Path(name).is_dir(): shutil.copytree(name,root/name,dirs_exist_ok=True)
    else:shutil.copy2(name,root/name)
def replace(name,a,b):
    p=root/name
    s=p.read_text()
    assert s.count(a)==1,(name,a)
    p.write_text(s.replace(a,b))
replace('platform/Apple/build-native.sh','CFBundleVersion="207"','CFBundleVersion="206"')
a='graphics/src/apple/'
old=(root.parent/'lab202'/a/'scene.rs').read_text()
replace(a+'scene.rs','struct Cars {',old[old.index('pub(super) fn lab_arm()'):old.index('struct Cars {')]+'struct Cars {')
replace(a+'scene.rs','let pipes = self.clear_dusk.as_ref().filter(|_| clear).unwrap_or(pipes);',
'''let arm = lab_arm();
        OBS.store(u8::from(clear),std::sync::atomic::Ordering::Relaxed);
        let pipes = self.clear_dusk.as_ref().filter(|_| clear && arm & 2 != 0).unwrap_or(pipes);
        let clear = clear && arm & 1 != 0;''')
replace(a+'scene.rs','                let e = pass("Foliage sunlight"', '                OBS.fetch_or(2,std::sync::atomic::Ordering::Relaxed);\n                let e = pass("Foliage sunlight"')
replace(a+'trial.rs','        self.frames.push(Row { prefix, stamp });','''        let flags=super::scene::OBS.load(std::sync::atomic::Ordering::Relaxed);
        let prefix=format!("{prefix},{},{},{}",super::scene::lab_arm(),flags&1,(flags>>1)&1);
        self.frames.push(Row { prefix, stamp });''')
replace(a+'trial.rs','out_w,out_h,present_s','out_w,out_h,arm,specialized,leaf_redraw,present_s')
host='platform/Apple/duo-flight.py'
replace(host,'import argparse','import argparse, os\nARM=int(os.environ["LAB_ARM"])\nassert ARM in range(4)')
replace(host,"    if opts.photo_weather:\n        args", "    args+=['--flight-arm',str(ARM)]\n    if opts.photo_weather:\n        args")
replace(host,"        if int(r.get('weather'", "        if int(r['arm'])!=ARM or int(r['specialized'])!=int(weather==0): raise ValueError('Wrong D arm')\n        if int(r.get('weather'")
replace(host,'    if build < (198','    assert build==206 and opts.period==1\n    if build < (198')
replace(host,'json.dumps(dict(build=build','json.dumps(dict(arm=ARM,build=build')
