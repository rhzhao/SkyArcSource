"""RELIEF217. Explicit, single-variable diagnostic on a private post-integration lab copy.

Both arms use B (11). M217_RELIEF=01 or 10. 0 = B, 1 = B+test, F = force full mirror.
Nora reads one character from M217_RELIEF_NORA. No option defaults to enabled.
"""
import hashlib
from pathlib import Path
D=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
KEYS=('RELIEF217',)
SC='graphics/src/apple/scene.rs'
RE='bench/render025/replay.rs'
NO='bench/render025/nora.rs'
EXPECTED={
SC:'ee01bcc7b68734ad37e5f303a679e3af3a3dbf1eda5d67442d6defe1e7bb202b',
RE:'6701bf37ae7a9a17a9c6bc6c2d9778862a4f85fc0ffa4934d3e3bb79ff43d08b',
NO:'4962fc9c7d7c061075ea9600da300dd00e008e85563c383bf5bdad0a3dffda44',
'graphics/src/apple/mirror_crop.rs':'dfc2676209c2992a20d88a7f70dcf4c79a4157e3ad42d0090b9509b44caf4914',
'graphics/src/apple/pipeline.rs':'862969dc51792b3a4d68cfc9c507783ecca39496959533e51eec42d261ab3bfc',
'graphics/src/apple/frame.rs':'d169a7b7897cb42275664b7df57fe10a853c4ecb50f613c627bac175fe945f08',
'graphics/src/apple/geometry.rs':'220d3d162a0c5b324a74d51b8662a09be97ac01c498eae0cd6316aec4f0255d6',
'graphics/src/world.rs':'6806f84262c521744d26a68ee6fc2b7987da8663bcfa02ca96951d4a7cdfd0ca',
'graphics/src/world/survey.rs':'c1d840e5efb098e8f04807cb3cf55ac7756e40996badad0c5f2732a0bc4737e8',
'graphics/shaders/scene.wgsl':'d2dbe24f5cb619be96ebd0b6208405f20aa6c7073dae9d78dda37cf3d8e82d07',
}
def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()

def once(s,a,b):
    if s.count(a)!=1: raise ValueError(('unique anchor required',a,s.count(a)))
    return s.replace(a,b)

def scene(s):
    s=once(s,'    pub(super) sea_hidden: bool,','''    pub(super) sea_hidden: bool,
    #[cfg(test)] pub(super) relief217: bool,
    #[cfg(test)] pub(super) relief217_counts: [u32; 2],''')
    s=once(s,'            sea_hidden: false,','''            sea_hidden: false,
            #[cfg(test)] relief217: false,
            #[cfg(test)] relief217_counts: [0; 2],''')
    s=once(s,'        let land = Geometry::upload(d, terrain)?;','''        // RELIEF217, private diagnostic. Only the static terrain tile buffer
        // has this certificate. Its ridge vertex program preserves positions.
        #[cfg(test)]
        if ["M217_RELIEF", "M217_RELIEF_NORA"].iter().any(|&k|
            std::env::var(k).is_ok_and(|s| s.contains('1'))) {
            let start217 = Instant::now();
            let valid217 = heights.iter().all(|h| h.is_finite())
                && !terrain.tiles.is_empty()
                && terrain.tiles.iter().all(|tile| {
                    let radius = tile.radius - 1.;
                    tile.center.is_finite() && radius.is_finite() && radius < 10000.
                        && radius > 0. && !tile.far.is_empty() && tile.far.len() % 3 == 0
                        && terrain.indices.get(tile.far.start as usize..tile.far.end as usize)
                           .is_some_and(|ix| ix.iter().all(|&i|
                               terrain.vertices.get(i as usize).is_some_and(|v| {
                                   let p = Vec3::from(v.p);
                                   p.is_finite() && p.distance_squared(tile.center) < radius * radius
                               })))
                });
            eprintln!("RELIEF217 enclosed={} tiles={} validation={:?}",
                      valid217, terrain.tiles.len(), start217.elapsed());
            if !valid217 { return Err("RELIEF217 invalid terrain bounds, reject run".into()); }
        }
        let land = Geometry::upload(d, terrain)?;''')
    s=once(s,'        self.sea_hidden = self.sea_proof','''        #[cfg(test)]
        { self.relief217_counts = [0; 2]; }
        self.sea_hidden = self.sea_proof''')
    s=once(s,'''            if !self.full_mirror && !map && absolute.y >= 64. {
                self.cover.mask(''','''            #[cfg(test)]
            let mut relief217_cull = None;
            if !self.full_mirror && !map && absolute.y >= 64. {
                let _rows217 = self.cover.mask(''')
    s=once(s,'''                for group in self.rects.chunks(200) {''','''                // Same rows, same frame, same reverse-Z rectangles. Do not
                // reproject the visible main-camera footprint as a source.
                #[cfg(test)]
                if self.relief217 && self.sea_proof && hardware.is_some()
                    && !v.map && !v.preview && !quad && !cabin && v.camera == 0
                    && v.quality == 2 && t.size == [2853,2007] && !self.rects.is_empty() {
                    relief217_cull = _rows217.project(Mat4::from_cols_array(&rev.vp), s.p);
                }
                for group in self.rects.chunks(200) {''')
    s=once(s,'            for (tiles, flags) in [\n                (&self.land.scenery,','''            #[cfg(test)]
            let mut relief217_counts = [0u32; 2];
            for (tiles, flags) in [
                (&self.land.scenery,''')
    s=once(s,'''                    &pipes.mirror_ridge,
                    |t| visible(&sides, t),
                );
            }''','''                    &pipes.mirror_ridge,
                    |t| {
                        if !visible(&sides, t) { return false; }
                        #[cfg(test)]
                        if std::ptr::eq(tiles, &self.land.tiles)
                            && relief217_cull.as_ref().is_some_and(|mask| mask.occludes(t)) {
                            relief217_counts[0] += 1;
                            relief217_counts[1] += (t.far.len() / 3) as u32;
                            return false;
                        }
                        true
                    },
                );
            }
            #[cfg(test)]
            { self.relief217_counts = relief217_counts; }''')
    return s

def harness(s,nora):
    if nora:
        s=once(s,'        scene.nora_dark=mark=="dark";','''        scene.nora_dark=mark=="dark";
        let arm217=env::var("M217_RELIEF_NORA").unwrap_or_else(|_| "0".into());
        assert!(matches!(arm217.as_str(), "0"|"1"|"F"));
        assert!(arm217=="0" || (quality==2 && scene.sea_proof && !scene.nora_dark));
        scene.relief217=arm217=="1";
        scene.full_mirror=arm217=="F";
        eprintln!("M217_RELIEF_NORA={arm217}");''')
        field='scene.nora_planar as u8'
        tail='proof,skip,planar'
    else:
        s=once(s,'    let stages_run=mode=="stages";','''    let arms217=env::var("M217_RELIEF").unwrap_or_else(|_| "00".into());
    assert!(arms217.len()==2 && arms217.bytes().all(|c| matches!(c,b'0'|b'1'|b'F')));
    assert!(arms217=="00" || (native && switches=="11"));
    eprintln!("M217_RELIEF={arms217}");
    let stages_run=mode=="stages";''')
        s=once(s,'                            let sea=switches.as_bytes()', '''                            let mode217=arms217.as_bytes()[usize::from(arm=='B')];
                            scene.relief217=mode217==b'1';
                            scene.full_mirror=mode217==b'F';
                            let sea=switches.as_bytes()''')
        field='scene.sea_hidden as u8'
        tail='pending,sea,skip'
    s=once(s,tail+'").unwrap();',tail+',full217,relief217,culled217,tri217").unwrap();')
    line=next(l for l in s.splitlines() if field+').unwrap();' in l)
    out=once(line,'{}",', '{},{},{},{},{}",')
    out=once(out,field+').unwrap();',field+',scene.full_mirror as u8,scene.relief217 as u8,scene.relief217_counts[0],scene.relief217_counts[1]).unwrap();')
    return once(s,line,out)

def apply(root):
    root=Path(root).resolve(strict=True)
    if not root.is_relative_to(D) or root==D or root.relative_to(D).parts[0] in {'frozen','lab','proof','run','baseline','nora'}:
        raise ValueError('expected an isolated post-integration lab copy under Sprint217')
    txt={}
    for f,h in EXPECTED.items():
        p=root/f
        if p.resolve(strict=True)!=p or p.stat().st_nlink!=1:
            raise ValueError('links not accepted: '+f)
        txt[f]=p.read_text()
        if sha(txt[f])!=h: raise ValueError('input mismatch or already patched: '+f)
    # Build all edits before writing any file.
    out={SC:scene(txt[SC]), RE:harness(txt[RE],False), NO:harness(txt[NO],True)}
    for f,s in out.items():
        (root/f).write_text(s)
    return {f:(EXPECTED[f],sha(s)) for f,s in out.items()}
