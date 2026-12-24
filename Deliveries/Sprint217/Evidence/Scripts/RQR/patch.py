"""RQR · Sprint217 independent experiment (round 2).

reflectedHit single-pass resolver for the five hardware-RT Metal libraries of
Diagnostics/Sprint217/stock/proof/M03stable.  Pure function: apply(src) -> str.

Original (two passes):
  1. intersector<triangle_data> opaque.intersect over [bias, max(bound, bias+.001)]
     -> closest opaque hit (d0, p0); miss -> (bound, -1).
  2. intersection_query, forced non_opaque, over the band
     [max(bias, d0-.002), min(maxd, d0+.002)], no commit, keep the
     lexicographic minimum of (distance, primitive_id) seeded with (d0, p0).

Experiment (one pass):
  intersection_query, forced non_opaque, over the ORIGINAL outer interval
  [bias, max(bound, bias+.001)], every candidate enumerated once, nothing
  committed (so equal-distance candidates are never pruned), explicit
  nearest + smallest primitive_id on ties.  Miss -> (bound, -1).  Return
  form, signature, noinline, bias, bounds and ABI are unchanged.

Only hardware/daylight/clear_dusk/nocturnal/night (M03stable digests) are
patched.  apple.metal and post.metal (no hardware intersection) are returned
unchanged.  Any other input, a drifted anchor or a second application raises
ValueError.  The formal pipeline.rs assertion opaque.intersect(==1 is NOT
satisfied by the output (count becomes 0); that assertion and the host are
left untouched on purpose - this is an isolated experiment only.
"""

import hashlib

MARKER = "// RQR single-pass resolver"

# M03stable digests (SHA256SUMS); five are patched, two pass through.
PATCH = {
    "bdb82c796c1bb692ade6520dfeff72f4c198567ff6b5640fbe44be697f0fcb9a": "hardware",
    "4425900c05c02f704919b428d71e3be5b0e7a0a0c9fa2d03b2f05dee68b04849": "daylight",
    "614a505ac36186e2e04899332856ab0718509b8b71b7741c339277a0e9880019": "clear_dusk",
    "50ae915b932226f819a8bb5ac4e6266169a09b30626645401dce067e593fda38": "nocturnal",
    "1096c8fb48eebd64114d71f4d3b7ffc915fe7966b2040cd4dca8e88a0f46c89c": "night",
}
PASS = {
    "ff6733b3f787abbb7874eec6ef1260fd6495519e2afe79a49af4677b610c6475": "apple",
    "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9": "post",
}

OLD = """__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::float2(closest, float(index));
}
"""

NEW = """__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    """ + MARKER + """: a coplanar pair may tie in distance.
    // One hardware enumeration over the original interval; nothing is
    // committed, so no equal-distance candidate is pruned. Nearest wins,
    // ties take the smallest immutable surface-table index.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    bool found = false;
    float closest = r.max_distance;
    uint index = 0u;
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (!found || distance < closest || (distance == closest && candidate < index)) {
            found = true;
            closest = distance;
            index = candidate;
        }
    }
    if (!found) return metal::float2(rayBound_3, -1.0f);
    return metal::float2(closest, float(index));
}
"""


def _digest(src: str) -> str:
    return hashlib.sha256(src.encode("utf-8")).hexdigest()


def apply(src: str) -> str:
    if not isinstance(src, str):
        raise ValueError("RQR: src must be str")
    if MARKER in src:
        raise ValueError("RQR: already applied")
    h = _digest(src)
    if h in PASS:
        if "intersection_query" in src or "nativeScene" in src:
            raise ValueError("RQR: pass-through library unexpectedly has RT")
        return src
    if h not in PATCH:
        raise ValueError("RQR: input is not an M03stable library (" + h[:16] + ")")
    if src.count(OLD) != 1:
        raise ValueError("RQR: reflectedHit anchor not unique")
    if src.count("reflectedHit(") != 2:
        raise ValueError("RQR: unexpected reflectedHit call count")
    out = src.replace(OLD, NEW, 1)
    if MARKER not in out or OLD in out:
        raise ValueError("RQR: replacement failed")
    return out
