//! C05 r1 as seen by the dynamic oracle. Child of c05.rs, so it calls the private
//! production functions of this tree, not copies. Only `settle` is a port.
use super::super::horizon_oracle::{self as oracle, Scheme, Span};
use super::{cells, extend, refresh, source, Mode, Pixel};

struct R1;
impl Scheme for R1 {
    const NAME: &'static str = "C05 r1";
    fn text(scene: &str) -> String {
        source(scene)
    }
    fn attach(mut mask: Vec<Pixel>, n: usize, _day: bool) -> Vec<Pixel> {
        extend(&mut mask, n, Mode::Both);
        mask
    }
    fn refresh(data: &mut [Pixel], n: usize, _day: bool, xs: Span, zs: Span) {
        refresh(data, n, Mode::Both, xs, zs);
    }
    fn settle(data: &[Pixel], n: usize, day: bool, q: [usize; 2], y: f32) -> Option<f32> {
        let count = (n - 1) / 4;
        let c = q.map(|v| v >> 2);
        let far = (c[1] >= count / 2) as usize;
        let x = c[0] + if day { 0 } else { count } + far * 2 * count;
        let e = data[(n + c[1] - far * count / 2) * n + x].map(f32::from);
        let low = e[0] * 256. + e[1];
        let high = 65535. - (e[2] * 256. + e[3]);
        let u = (y + 512.) * 12.;
        if high < 65535. && high <= u + 2.5 {
            Some(0.)
        } else if low > 0. && low >= u + 27.5 {
            Some(1.)
        } else {
            None
        }
    }
    fn copy_envelope(to: &mut [Pixel], from: &[Pixel], n: usize, _day: bool) {
        to[n * n..].copy_from_slice(&from[n * n..]);
    }
    fn rects(n: usize, xs: Span, zs: Span) -> Vec<[usize; 4]> {
        let mut out = vec![[*xs.start(), *zs.start(), xs.end() - xs.start() + 1, zs.end() - zs.start() + 1]];
        let count = (n - 1) / 4;
        let half = count / 2;
        let (cx, cz) = (cells(xs, n), cells(zs, n));
        for far in [0, 1] {
            let (a, b) = ((*cz.start()).max(far * half), (*cz.end()).min(half - 1 + far * half));
            if a <= b {
                for slot in [0, 1] {
                    let x = cx.start() + slot * count + far * 2 * count;
                    out.push([x, n + a - far * half, cx.end() - cx.start() + 1, b - a + 1]);
                }
            }
        }
        out
    }
}

/// `settle` above is a port of exactly these lines.
#[test]
fn port_matches_the_shader_text() {
    let text = include_str!("c05.wgsl");
    for line in [
        "if any(textureDimensions(ridge_mask,0)!=vec2u(3073u,3457u)) {return -1.;}",
        "let c=q>>vec2u(2u);",
        "let far=c.y>=384;",
        "let at=vec2i(c.x+select(768,0,g.sun.y>.5)+select(0,1536,far),",
        "3073+c.y-select(0,384,far));",
        "let e=round(textureLoad(ridge_mask,at,0)*255.);",
        "let low=dot(e.rg,vec2f(256.,1.));",
        "let high=65535.-dot(e.ba,vec2f(256.,1.));",
        "let u=(y+512.)*12.;",
        "if high<65535. && high<=u+2.5 {return 0.;}",
        "if low>0. && low>=u+27.5 {return 1.;}",
    ] {
        assert_eq!(text.matches(line).count(), 1, "{line}");
    }
}
#[test]
fn world_events() {
    oracle::world_events::<R1>();
}
#[test]
fn refresh_margin() {
    oracle::refresh_margin::<R1>();
}
#[test]
fn tall_building() {
    oracle::tall_building::<R1>();
}
#[test]
fn view_cuts() {
    oracle::view_cuts::<R1>();
}
#[test]
fn sun_below_horizon() {
    oracle::sun_below_horizon::<R1>();
}
#[test]
fn probe_shader_is_valid() {
    oracle::probe_shader_is_valid::<R1>();
}
#[test]
#[ignore = "Full relief, one CPU thread. Run outside timing windows."]
fn world_events_real() {
    oracle::world_events_real::<R1>();
}
#[test]
#[ignore = "Full relief and the GPU. Run outside timing windows."]
fn device() {
    oracle::gpu::<R1>();
}
