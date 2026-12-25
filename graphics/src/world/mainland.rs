//! A visual continuation past the west flight boundary. Share all edge
//! posts with both terrain LODs, without allocating any streamed tiles.
use super::{lighting, terrain_vertex, Mesh, Vec3, NODES, SPAN};

const DISTANCES: [f32; 19] = [
    0., 64., 144., 256., 400., 600., 850., 1200., 1650., 2200., 3000., 4000., 5300., 7000., 9500.,
    13000., 18000., 25000., 38000.,
];

pub(super) fn backdrop(m: &mut Mesh, bake: lighting::Bake) {
    let heights = lighting::heights();
    let first = m.vertices.len() as u32;
    let stride = DISTANCES.len() as u32;
    let mut start = m.indices.len();
    let mut shade = lighting::Shade::new(bake);
    for row in 0..NODES {
        let z = row as f32 * 16. - SPAN;
        let border = heights[row * NODES];
        let mut v = terrain_vertex(&mut shade, -SPAN, z);
        let base = first + row as u32 * stride;
        m.vertices.push(v);
        for (col, &d) in DISTANCES.iter().enumerate().skip(1) {
            // Sample the adjacent uplands at a shallow angle. Reduce relief
            // towards the horizon while preserving the northern/southern inlets.
            let t = d / (d + 1600.);
            let sample = heights[row * NODES + ((d / 32.) as usize).min(280)];
            let fold = (z * 0.0017 + d * 0.0014).sin() + (z * 0.0007 - d * 0.0008).cos();
            let hills = 280. + 115. * fold;
            let land = ((border + 50.) / 60.).clamp(0., 1.);
            let y =
                border + t * (land * (sample.max(10.) * (1. - t) + hills * t + 60.) - 60. - border);
            v.p = [-SPAN - d, y, z];
            v.n = Vec3::from(v.n).lerp(Vec3::Y, t).normalize().to_array();
            m.vertices.push(v);
            if row > 0 {
                let a = base + col as u32;
                m.indices
                    .extend([a, a - 1, a - stride, a - stride, a - 1, a - stride - 1]);
            }
        }
        if row > 0 && row % 128 == 0 {
            m.sector(start, None, 0.);
            start = m.indices.len();
        }
    }
}

#[test]
fn west_seam_uses_the_survey_and_no_streaming_slots() {
    let mut m = Mesh::default();
    backdrop(&mut m, lighting::Bake::Night);
    assert!(m.tiles.is_empty());
    assert_eq!(m.scenery.last().unwrap().far.end as usize, m.indices.len());
    for (i, strip) in m.vertices.chunks_exact(DISTANCES.len()).enumerate() {
        let z = i as f32 * 16. - SPAN;
        assert_eq!(strip[0].p, [-SPAN, lighting::heights()[i * NODES], z]);
        if (450..2740).contains(&i) {
            assert!(strip.iter().all(|v| v.p[1] > 0.));
        }
    }
}
