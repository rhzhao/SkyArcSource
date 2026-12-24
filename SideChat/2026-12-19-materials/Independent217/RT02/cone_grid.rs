// RT02, independent Rust draft. Build from ALL points of the final nativeScene
// after fit, before moving stores. No AS writes, sorting, or triangle filtering.
// Upload each [f32; 2] as a Metal float2, raw contiguous bytes, no row padding.
const N: usize = 1024;
pub const LEN: usize = (4 * N * N - 1) / 3;
const EMPTY: [f32; 2] = [65536.0, -65536.0];

pub struct Grid {
    pub generation: [u32; 2], // non-reused geometry/coverage generation
    pub cells: Vec<[f32; 2]>,
}

fn union(dst: &mut [f32; 2], src: [f32; 2]) {
    dst[0] = dst[0].min(src[0]);
    dst[1] = dst[1].max(src[1]);
}

// Same monotone mapping on both sides, including for negative fractions.
// Truncate BEFORE the exact integer offset; do not substitute floor(x/64).
fn cell(x: f32) -> usize {
    ((x.clamp(-32768., 32767.) as i32 + 32768) as usize) >> 6
}

pub fn build<'a>(
    generation: [u32; 2],
    expected_triangles: usize,
    final_stores: impl IntoIterator<Item = &'a [[f32; 3]]>,
    mut write_budget: usize, // abort the WHOLE optional grid on overflow
) -> Option<Grid> {
    if generation == [0; 2] || expected_triangles == 0 { return None; }
    let mut cells = Vec::new();
    cells.try_reserve_exact(LEN).ok()?;
    cells.resize(LEN, EMPTY);
    let mut seen = 0usize;
    for points in final_stores {
        if points.len() % 3 != 0 { return None; }
        seen = seen.checked_add(points.len() / 3)?;
        for tri in points.chunks_exact(3) {
            let mut lo = [65536.0_f32; 3];
            let mut hi = [-65536.0_f32; 3];
            for p in tri {
                for k in 0..3 {
                    let x = p[k];
                    if !x.is_finite() || x.is_subnormal() || x.abs() > 65536. {
                        return None;
                    }
                    lo[k] = lo[k].min(x);
                    hi[k] = hi[k].max(x);
                }
            }
            let (x0,x1,z0,z1) = (cell(lo[0]),cell(hi[0]),cell(lo[2]),cell(hi[2]));
            write_budget = write_budget.checked_sub((x1-x0+1)*(z1-z0+1))?;
            for z in z0..=z1 {
                for x in x0..=x1 {
                    union(&mut cells[z*N+x], [lo[1],hi[1]]);
                }
            }
        }
    }
    if seen != expected_triangles { return None; }
    let (mut base, mut side) = (0, N);
    while side > 1 {
        let next = base + side*side;
        for z in 0..side/2 {
            for x in 0..side/2 {
                let i = base + 2*z*side + 2*x;
                let mut y = EMPTY;
                for j in [i,i+1,i+side,i+side+1] { union(&mut y, cells[j]); }
                cells[next+z*(side/2)+x] = y;
            }
        }
        base = next;
        side /= 2;
    }
    if base+1 != LEN || cells[base][0] > cells[base][1] { return None; }
    Some(Grid { generation, cells })
}
