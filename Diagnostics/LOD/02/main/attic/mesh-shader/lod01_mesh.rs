//! Mesh shaders instead of an index list per frame. Laboratory copy only.
use super::*;

/// Limits of one small mesh and threads that fill it.
const VERTICES: usize = 256;
const TRIANGLES: usize = 128;
pub(super) const WIDTH: u64 = 128;

pub(super) struct Lets {
    /// Per cluster, in page order: first small mesh, how many.
    pub of: Vec<[u32; 2]>,
    /// First vertex reference, first triangle, vertices, triangles.
    pub lets: Buffer,
    pub vertices: Buffer,
    pub triangles: Buffer,
}
impl Lets {
    pub fn new(d: &DeviceRef, clusters: &[Cluster], ix: &[u32]) -> Self {
        let (mut of, mut lets, mut vertices, mut triangles) = (vec![], Vec::<[u32; 4]>::new(), Vec::<u32>::new(), Vec::<[u8; 3]>::new());
        for c in clusters {
            let first = lets.len() as u32;
            let (mut v0, mut t0) = (vertices.len(), triangles.len());
            for t in ix[c.first as usize * 3..(c.first + c.count) as usize * 3].chunks_exact(3) {
                let fresh = (0..3).filter(|&k| !vertices[v0..].contains(&t[k]) && !t[..k].contains(&t[k])).count();
                if vertices.len() - v0 + fresh > VERTICES || triangles.len() - t0 == TRIANGLES {
                    lets.push([v0 as u32, t0 as u32, (vertices.len() - v0) as u32, (triangles.len() - t0) as u32]);
                    (v0, t0) = (vertices.len(), triangles.len());
                }
                triangles.push(std::array::from_fn(|k| {
                    vertices[v0..].iter().position(|&v| v == t[k]).unwrap_or_else(|| {
                        vertices.push(t[k]);
                        vertices.len() - 1 - v0
                    }) as u8
                }));
            }
            lets.push([v0 as u32, t0 as u32, (vertices.len() - v0) as u32, (triangles.len() - t0) as u32]);
            of.push([first, lets.len() as u32 - first]);
        }
        Self {
            of,
            lets: buffer(d, bytemuck::cast_slice(&lets)).unwrap(),
            vertices: buffer(d, bytemuck::cast_slice(&vertices)).unwrap(),
            triangles: buffer(d, bytemuck::cast_slice(&triangles)).unwrap(),
        }
    }
    pub fn bytes(&self) -> u64 {
        self.lets.length() + self.vertices.length() + self.triangles.length()
    }
}

/// Mesh functions that do for one small mesh what the shipping vertex
/// functions do for one vertex, from the same bytes.
pub(in super::super) fn mesh_source(src: &str) -> String {
    let mut s = src.to_string();
    // The generated name of this type differs between the libraries.
    let head = &src[src.find("vertex facade_vsOutput facade_vs(").unwrap()..];
    let blocks = head.split_once(", device ").unwrap().1.split_once(" const& blocks [[buffer(4)]]").unwrap().0;
    assert!(blocks.len() < 40, "{blocks}");
    s.push_str(&format!("\ntypedef {blocks} LodBlocks;"));
    s.push_str("
struct LodMorph { metal::packed_half3 step; ushort group; uint tint; };
struct LodLet { uint v, t, nv, nt; };
struct LodGrid { uint x, y, z, first, unused; };
static Surface lod_vertex(uint i, uint stride, bool lod_change, device const uchar* data, device const LodMorph* morph, device const float* amount,
    constant Globals& g, metal::sampler repeat_samp, metal::texture2d<float, metal::access::sample> ridge_mask,
    device LodBlocks const& blocks, constant _mslBufferSizes& _buffer_sizes) {
    device const uchar* at = data + i * stride;
    char4 n = *(device const char4*)(at + 12);
    Survey q = Survey {metal::float3(*(device const metal::packed_float3*)at), metal::int4(n), *(device const float*)(at + 16), {},
        metal::int2(*(device const short2*)(at + 20)), 0.};
    if (stride == 24) { q.type_normal.w = 127; q.info = float(n.w); } else { q.info = *(device const float*)(at + 24); }
    MeshIn v = unpack_survey(q);
    if (lod_change) {
        LodMorph m = morph[i];
        float t = amount[m.group];
        v.p += metal::float3(m.step) * t;
        if (m.tint != 0u) {
            metal::float3 b = metal::float3(metal::uint3(m.tint, m.tint >> 7, m.tint >> 14) & 127u) / 64.;
            metal::float3 c = metal::mix(metal::sqrt(metal::max(v.c.xyz, 0.)), b, t);
            v.c.xyz = metal::select(v.c.xyz, c * c, t > 0.);
        }
    }
    return place(v, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
}
");
    for (vs, stride) in [("facade_vs", 24), ("settlement_vs", 28)] {
        for morph in [false, true] {
            s.push_str(&format!("
[[mesh]] void {vs}_mesh_{morph}(
  metal::mesh<{vs}Output, void, {VERTICES}, {TRIANGLES}, metal::topology::triangle> out
, constant Globals& g [[buffer(1)]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> ridge_mask [[texture(4)]]
, device LodBlocks const& blocks [[buffer(4)]]
, constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]
, device const uchar* data [[buffer(0)]]
, device const LodMorph* lod_morph [[buffer(28)]]
, device const float* lod_amount [[buffer(29)]]
, device const LodLet* lets [[buffer(21)]]
, device const uint* vertices [[buffer(22)]]
, device const uchar* triangles [[buffer(23)]]
, device const uint* list [[buffer(24)]]
, device const LodGrid& grid [[buffer(25)]]
, uint group [[threadgroup_position_in_grid]]
, uint thread_ [[thread_index_in_threadgroup]]
) {{
    LodLet l = lets[list[grid.first + group]];
    if (thread_ == 0u) {{ out.set_primitive_count(l.nt); }}
    for (uint k = thread_; k < l.nv; k += {WIDTH}u) {{
        Surface t = lod_vertex(vertices[l.v + k], {stride}u, {morph}, data, lod_morph, lod_amount, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
        out.set_vertex(k, {vs}Output {{ t.clip, t.p, t.n, t.paint, t.local, t.part, t.occlusion }});
    }}
    for (uint k = thread_; k < l.nt; k += {WIDTH}u) {{
        device const uchar* i = triangles + (l.t + k) * 3u;
        out.set_index(k * 3u, i[0]); out.set_index(k * 3u + 1u, i[1]); out.set_index(k * 3u + 2u, i[2]);
    }}
}}
"));
        }
    }
    s
}
pub(in super::super) fn mesh_pipe(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, morph: bool) -> Result<RenderPipelineState, String> {
    use super::super::pipeline::{COLOR, DEPTH};
    let p = MeshRenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} mesh + {fs}"));
    p.set_mesh_function(Some(&*lib.get_function(&format!("{vs}_mesh_{morph}"), None)?));
    p.set_fragment_function(Some(&*lib.get_function(fs, None)?));
    p.set_max_total_threads_per_mesh_threadgroup(WIDTH);
    p.set_depth_attachment_pixel_format(DEPTH);
    p.color_attachments().object_at(0).unwrap().set_pixel_format(COLOR);
    d.new_mesh_render_pipeline_state(&p).map_err(|e| format!("{vs} mesh + {fs}: {e}"))
}
