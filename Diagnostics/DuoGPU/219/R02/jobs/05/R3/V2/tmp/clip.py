from pathlib import Path
p=Path('soft219.rs');s=p.read_text()
s=s.replace('bounded by MAX_DIM plus padding. All products and differences fit i64.','bounded by 2^24 + padding. Products (<2^51) and differences fit i64.')
s=s.replace('fn cells(rect: Rect,', '''// Optional CPU reference only. Intersect the original triangle's half
// planes with the screen, never clamp the vertices. For positive w and
// no near-plane crossing this is the same set as clipping the polygon.
// No intersections or rounded replacement vertices need to be generated.
// Bound uncertainty *before* division and expand in signed pixel space.
fn source_box(layout:&Layout, vp:&[f32;16], origin:&[f32;4], p:[f32;3])->Option<Rect>{
    if !vp.iter().chain(origin).chain(&p).all(|v|v.abs()<65536.) {return None;}
    let m=vp.map(f64::from);
    let o=origin.map(f64::from);
    let p=p.map(f64::from);
    let interval=|r:usize|{
        let mut c=m[12+r];
        let mut sum=c.abs();
        for i in 0..3 {
            c+=m[4*i+r]*(p[i]-o[i]);
            sum+=m[4*i+r].abs()*(p[i].abs()+o[i].abs());
        }
        let e=sum*(32.*f64::from(f32::EPSILON))+1e-12;
        [c-e,c+e]
    };
    let [w0,w1]=interval(3);
    let [z0,z1]=interval(2);
    if w0<=1e-4 || z0<=0. || z1>=w0 {return None;}
    let mut bounds=[0;4];
    for axis in 0..2 {
        let [a,b]=interval(axis);
        let (lo,hi)=if axis==0 {(a,b)} else {(-b,-a)};
        let half=f64::from(layout.size[axis])*0.5;
        let x0=(1.+(lo/w0).min(lo/w1))*half;
        let x1=(1.+(hi/w0).max(hi/w1))*half;
        if !(x0<=x1 && x0.abs()<=16777216. && x1.abs()<=16777216.) {return None;}
        bounds[axis]=x0.floor() as i64-2;
        bounds[axis+2]=x1.ceil() as i64+2;
    }
    Some(bounds)
}

fn viewport(r: Rect, [w,h]: [u32;2])->Option<Rect>{
    let clipped=[r[0].max(0),r[1].max(0),r[2].min(w.into()),r[3].min(h.into())];
    (clipped[0]<clipped[2] && clipped[1]<clipped[3]).then_some(clipped)
}

fn cells(rect: Rect,''')
sig=s[s.index('pub fn observe('):s.index('    if stamp.contains')]
args='layout,vp,origin,stamp,terrain_generation,terrain,slots'
s=s.replace(sig,sig+'    observe_inner('+args+',false)\n}\n\n'+sig.replace('fn observe(','fn observe_clipped(')+'    observe_inner('+args+',true)\n}\n\n#[allow(clippy::too_many_arguments)]\n'+sig.replace('pub fn observe(', 'fn observe_inner(').replace(') -> Option<Markers> {','    clip_sources: bool,\n) -> Option<Markers> {'))
s=s.replace('''                let Some((rect, _)) = footprint(layout, &vp, &origin, q) else {''','''                let projected=if clip_sources {source_box(layout,&vp,&origin,[x,y,z])}
                    else {footprint(layout,&vp,&origin,q).map(|(rect,_)|rect)};
                let Some(rect) = projected else {''')
s=s.replace('            let [x, y, r, s] = cells(outer, layout.size);','''            let Some(scan)=viewport(outer,layout.size) else {continue;};
            let [x, y, r, s] = cells(scan, layout.size);''')
s=s.replace('''                    if *cell < depth && interior(v, inflated(i, j, layout.size)) {''','''                    let area=inflated(i,j,layout.size);
                    // A full inflated cell must lie inside every viewport
                    // plane as well as inside the original triangle.
                    if clip_sources && viewport(area,layout.size)!=Some(area) {continue;}
                    if *cell < depth && interior(v, area) {''')
p.write_text(s)
