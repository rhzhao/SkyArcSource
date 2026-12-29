//! Primary tree depth prepass. Keep t2b_tree_fs byte-for-byte intact.
//! Equal depth does not identify a tree. The exact original cut-out must
//! run again on the shading draw, including all ties with other geometry.

const VERTEX: &str = "struct grove_vsOutput {\n    metal::float4 clip [[position]];\n";
const HEAD: &str = "fragment tree_fsOutput t2b_tree_fs(\n";
const CUT: &str = "    float _e66 = leaf.w;\n    if (_e66 < 0.415) {\n        metal::discard_fragment();\n    }\n";
const MASK: &str = "fragment void t2b_leaf_mask_fs(
  tree_fsInput varyings_4 [[stage_in]]
, metal::float4 clip_6 [[position]]
, metal::sampler repeat_samp [[sampler(0)]]
, metal::texture2d<float, metal::access::sample> grove_atlas [[texture(3)]]
) {
";

fn once(s: &str, x: &str) -> usize {
    assert_eq!(s.matches(x).count(), 1, "leaf anchor {x:?}");
    s.find(x).unwrap()
}

pub(super) fn twin(src: &str) -> String {
    assert!(!src.contains("t2b_leaf_mask_fs"), "already transformed");
    once(src, VERTEX);
    once(src, "vertex grove_vsOutput grove_vs(\n");
    let pos = VERTEX.replace("[[position]]", "[[position, invariant]]");
    let src = src.replacen(VERTEX, &pos, 1);
    let a = once(&src, HEAD);
    let z = a + src[a..].find("\n}\n").expect("end of tree fragment") + 3;
    let f = &src[a..z];
    let body = f.find(") {\n").unwrap() + 4;
    for input in MASK.lines().skip(1).take(4) {
        once(&f[..body], input);
    }
    let end = once(f, CUT) + CUT.len();
    let prefix = &f[body..end];
    assert_eq!(f.matches("discard_fragment").count(), 1);
    assert_eq!(f.matches("t2b_world(0.52f)").count(), 3);
    assert_eq!(prefix.matches("grove_atlas.sample(repeat_samp,").count(), 2);
    assert_eq!(prefix.matches("metal::level(0.0)").count(), 2);
    once(prefix, "leaf = metal::mix(_e59, _e63, filtered_2);");
    for word in ["return", "dfdx", "dfdy", "fwidth", "atomic_", ".write("] {
        assert!(!prefix.contains(word), "unexpected tree cut-out operation {word}");
    }
    // This local belongs to the original lighting path only.
    let unused = "    float mask = {};\n";
    once(prefix, unused);
    let mask = prefix.replacen(unused, "", 1);
    format!("{}{MASK}{mask}}}\n{}", &src[..z], &src[z..])
}

// Preserve the entire T program. Only the initial camera binds the extra
// invariant vertex entry. Both its draws use the original instance layout.
#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn append_day(town: &str) -> String {
    assert_eq!(town.matches("= o3_landscape(").count(), 2);
    append_primary(town)
}

// Dusk reuses the cut-out and invariant vertex pair without changing
// city classification. Always derive both from this period's own program.
#[cfg(all(feature = "a1-flight", not(any(feature = "jitter-lab", feature = "a1-bake"))))]
pub(super) fn append_primary(primary: &str) -> String {
    assert!(!primary.contains("grove_pre_vs"));
    let p = twin(primary);
    let block = |tag: &str| {
        let a = once(&p, tag);
        let z = a + p[a..].find("\n}\n").expect("end of crown entry") + 3;
        &p[a..z]
    };
    let original = block("struct grove_vsOutput {\n");
    assert_eq!(original.matches("grove_vsOutput").count(), 4);
    once(original, "vertex grove_vsOutput grove_vs(\n");
    once(original, "grove_vsInput varyings_3 [[stage_in]]");
    once(original, "clip [[position, invariant]]");
    let pre = original.replace("grove_vsOutput", "grove_pre_vsOutput")
        .replacen(" grove_vs(\n", " grove_pre_vs(\n", 1);
    assert_eq!(pre.replace("grove_pre_vs", "grove_vs"), original);
    let mask = block(MASK);
    format!("{primary}\n{pre}\n{mask}")
}
