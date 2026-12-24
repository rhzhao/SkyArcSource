from pathlib import Path
a=Path('graphics/src/apple')
def init(file):
    global p,s
    p=a/file
    s=p.read_text()
def sub(o,n):
    global s
    assert s.count(o)==1,(p,o,s.count(o))
    s=s.replace(o,n)
def save():
    p.write_text(s)
init('mod.rs')
sub('struct Ui {','''struct Ui {
    regions: Option<FlightRegions>,''')
sub('    alt: i32,','')
sub('struct Touch {','''struct Touch {''')
ix=s.index('    /// Ground speed')
s=s[:ix]+s[ix:].replace('height above terrain','height above land or water',1)
at=s.index('#[derive(Clone, Default)]\nstruct Ui')
s=s[:at]+'''/// Logical UIKit coordinates. The game and all hit regions use this same space.
#[derive(Clone, Debug, Default, PartialEq)]
struct FlightRegions {
    left: f32,
    right: f32,
    occlusions: Vec<[f32; 4]>,
    divider: Option<[f32; 4]>,
}

impl Ui {
    // Match the six data sources in Build 158's ArcInfo. In particular
    // surface() is the seabed in a fjord, not the drone's AGL reference.
    fn flight_values(&mut self, f: &sky_sim::Frame) {
        self.mps = f.extra[6] as f32;
        self.agl = f.extra[7] as f32;
        self.climb = f.state[4];
        self.mach = f.state[16];
        self.gear = f.extra[12] > 0.5;
        self.gear_pos = f.state[13];
        self.throttle = (f.extra[0] * 100.).round() as i32;
    }
}

#[test]
fn legacy_instruments_use_same_simulation_tick() {
    let mut ui = Ui::default();
    let q = Session::quadcopter(0);
    ui.flight_values(q.cur());
    assert!((ui.agl - 55.).abs() < 0.01);
    assert_eq!(ui.mps, 0.);
    let jet = Session::new(15, true);
    ui.flight_values(jet.cur());
    assert_eq!(ui.agl, jet.cur().extra[7] as f32);
    assert_eq!(ui.mach,jet.cur().state[16]);
    assert_eq!(ui.gear,jet.cur().extra[12]>0.5);
}

'''+s[at:]
j=s.index('            self.ui.alt =')
k=s.index('            self.ui.weather =',j)
s=s[:j]+'''            self.ui.flight_values(s.cur());
'''+s[k:]
save()
init('host.rs')
sub('    placed: (Rect, f64),','''    placed: (Rect, f64),
    #[cfg(target_os = "ios")]
    region_check: Instant,''')
sub('            placed: Default::default(),','''            placed: Default::default(),
            #[cfg(target_os = "ios")]
            region_check: Instant::now(),''')
at=s.index('    /// winit 0.30 creates')
s=s[:at]+'''    /// The view owns all returned UIKit objects. Convert them immediately
    /// to plain coordinates before dispatching to the Rust HUD painter.
    #[cfg(target_os = "ios")]
    fn flight_regions(&self) -> super::FlightRegions {
        // SAFETY: queried on the UI thread, in the frame's autorelease pool.
        // On the 64-bit SDK, UIEdgeInsets is four CGFloats in T,L,B,R order.
        #[repr(C)]
        struct Insets { top: f64, left: f64, bottom: f64, right: f64 }
        unsafe {
            let safe: Insets = msg_send![self.view, safeAreaInsets];
            let mut out = super::FlightRegions {
                left: safe.left as f32,
                right: safe.right as f32,
                ..Default::default()
            };
            // iOS 27.1+. Older systems still expose standard safe areas.
            let Some(kinds) = objc::runtime::Class::get("UIViewReservedRegionKind") else {
                return out;
            };
            let available: objc::runtime::BOOL = msg_send![self.view, respondsToSelector: sel!(reservedRegionsOfKind:)];
            if available != YES { return out; }
            let cover: Id = msg_send![kinds, occlusionRegionKind];
            let fold: Id = msg_send![kinds, divisionRegionKind];
            for kind in [cover, fold] {
                if kind.is_null() { continue; }
                let regions: Id = msg_send![self.view, reservedRegionsOfKind: kind];
                let count: usize = msg_send![regions, count];
                for i in 0..count {
                    let region: Id = msg_send![regions, objectAtIndex: i];
                    let r: Rect = msg_send![region, frame];
                    let bounds = [r.x as f32, r.y as f32, r.w as f32, r.h as f32];
                    if !bounds.iter().all(|x| x.is_finite()) || r.w < 0. || r.h < 0. { continue; }
                    if kind == fold {
                        out.divider = Some(bounds);
                        break;
                    }
                    out.occlusions.push(bounds);
                }
            }
            out
        }
    }

'''+s[at:]
sub('            c.tick(w, h, scale);','''            #[cfg(target_os = "ios")]
            if c.ui.mode == 2 && c.trial.is_none()
                && (c.ui.regions.is_none() || c.size.x != w || c.size.y != h || Instant::now() >= stage.region_check)
            {
                stage.region_check = Instant::now() + Duration::from_millis(250);
                let next = stage.flight_regions();
                if c.ui.regions.as_ref() != Some(&next) {
                    c.release_controls();
                    c.hits.clear();
                    c.ui.regions = Some(next);
                    c.dirty = true;
                }
            }
            c.tick(w, h, scale);''')
save()
init('ui.rs')
sub('/// `TouchLayout` without SwiftUI occlusion or fold regions.','/// Same logical obstructions as TouchLayout in the 158 client.')
sub('    pad_right: f32,','''    pad_right: f32,
    vertical: Option<(f32,f32)>,
    horizontal: Option<(f32,f32)>,''')
j=s.index('    let (l, t, r, b) = insets(w, h);',s.index('fn layout('))
k=s.index('    let large = s.large;',j)
s=s[:j]+'''    let (l, t, r, b) = insets(w,h);
    let side: f32 = if w >= 850.0 { 26.0 } else { 18.0 };
    let mut leading=l.max(side);
    let mut trailing=r.max(side);
    let mut top=t.max(9.);
    let mut bottom=b.max(if h>500. {17.} else {9.});
    let (mut pad_left,mut pad_right)=(leading,trailing);
    let mut vertical=None;
    let mut horizontal=None;
    if let Some(z)=s.regions.as_ref() {
        leading=side.max(z.left+6.);
        trailing=side.max(z.right+6.);
        top=9.;
        bottom=if h>500. {17.} else {9.};
        if let Some([x,y,dx,dy])=z.divider {
            if dx>dy && y>0. && y+dy<h { horizontal=Some((y,y+dy)); }
            if dx<=dy && x>0. && x+dx<w { vertical=Some((x,x+dx)); }
        }
        for &[x,y,dx,dy] in &z.occlusions {
            if x+dx<=0. || x>=w || y+dy<=0. || y>=h {continue;}
            if x < 0.2*w {leading=leading.max(x+dx+6.);}
            else if x+dx > 0.8*w {trailing=trailing.max(w-x+6.);}
            else if y<48. {top=top.max(y+dy+6.);}
        }
        pad_left=if z.right>0. {side.max(z.left)} else {side};
        pad_right=side.max(z.right+6.);
    }
    let available = w - leading - trailing;
    let half = vertical.map_or(available*0.5, |(x,end)| (x-leading).min(w-trailing-end)-6.);
    let top_of_pads = (top+52.).max(horizontal.map_or(0.,|(_,y)| y+7.));
    let room = h - bottom - top_of_pads;
'''+s[k:]
sub('    Layout {\n        leading,','''    if let Some(z)=s.regions.as_ref() {
        let start=(h/3.).min(h-bottom-throttle-overhead);
        for &[x,y,dx,dy] in &z.occlusions {
            if y+dy+7.<=start || y>=h || x+dx<=0. || x>=w {continue;}
            if x<w*0.21 {pad_left=pad_left.max(x+dx+6.);}
            if x+dx>w*0.79 {pad_right=pad_right.max(w-x+6.);}
        }
    }
    Layout {
        leading,''')
sub('        pad_left: leading,\n        pad_right: trailing,','''        pad_left,
        pad_right,
        vertical,
        horizontal,''')
sub('    let y = (lay.top + 56.0).max(h / 3.0);','''    let y = (lay.top + 56.0).max(h / 3.0).max(lay.horizontal.map_or(0.,|(_,end)|end+7.));''')
sub('        (lay.pad_left, half)','        (lay.pad_left, lay.vertical.map_or(half,|(x,_)|x-6.))')
sub('        (half, w - lay.pad_right)','        (lay.vertical.map_or(half,|(_,x)|x+6.), w - lay.pad_right)')
sub('    let alt = if s.drone { s.agl } else { s.alt as f32 };','    let alt = s.agl;')
sub('    if s.flyout == 0 {\n        return true;','''    if let Some((edge,_)) = lay.vertical {
        return s.flyout != 1 && lay.leading + width + 6. <= edge;
    }
    if s.flyout == 0 {
        return true;''')
sub('    let r = R::new(c.w * 0.5 - tw * 0.5 - 13.0, lay.top + TOOL + 7.0, tw + 26.0, 34.0);','''    let x = if lay.vertical.is_some() {lay.leading} else {c.w*0.5-tw*0.5-13.};
    let r = R::new(x, lay.top + TOOL + 7.0, tw + 26.0, 34.0);''')
sub('    326f32.min(w - lay.leading - lay.trailing)','''    let avail=lay.vertical.map_or(w-lay.leading-lay.trailing,|(a,b)| (a-lay.leading).min(w-lay.trailing-b)-10.);
    326f32.min(avail)''')
sub('    let max_h = 136f32.max(568f32.min(h - top - lay.bottom));','''    let max_h = 136f32.max(568f32.min(lay.horizontal.map_or(h,|(a,_)|a) - top - lay.bottom));''')
sub('            let r = R::new(w * 0.5 - rw * 0.5, h * 0.5 - TOOL * 0.5, rw, TOOL);','''            let x=if lay.vertical.is_some() {lay.leading+6.} else {w*0.5-rw*0.5};
            let y=if lay.vertical.is_some() || lay.horizontal.is_some() {lay.top+TOOL+52.} else {h*0.5-TOOL*0.5};
            let r = R::new(x,y,rw,TOOL);''')
sub('rt:true, alt:395, mps:208.', 'rt:true, mps:208.')
sub('drone:i==3, agl:34.,','drone:i==3, agl:if i==3 {34.} else {395.},')
sub('#[test]\nfn legacy_touch_layout()', '''#[test]
fn legacy_sensor_and_fold_layout() {
    let mut s=Ui { mode:2, regions:Some(super::FlightRegions {
        left: 84., right:0., occlusions:vec![[0.,0.,85.,48.]],
        divider: Some([335.,0.,8.,466.]),
    }), ..Ui::default() };
    let l=layout(&s,678.,466.);
    assert_eq!((l.leading,l.trailing,l.pad_left,l.pad_right),(91.,18.,18.,18.));
    assert!(stick_zone(&l,678.,466.,true).right()<335.);
    assert!(stick_zone(&l,678.,466.,false).x>343.);
    assert!(flyout_width(&l,678.)+l.leading<335.);
    s.regions=Some(super::FlightRegions {divider:Some([0.,330.,951.,9.]),
        occlusions:vec![[900.,530.,51.,110.]], ..Default::default()});
    let l=layout(&s,951.,669.);
    assert_eq!((l.top,l.bottom,l.pad_right),(9.,17.,57.));
    assert!(stick_zone(&l,951.,669.,true).y>339.);
    assert!(panel_frame(&s,&l,951.,669.,&[]).0.bottom()<330.);
}

#[test]
fn legacy_touch_layout()''')
save()
