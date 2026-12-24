// Different library compiled independently, not an attachment on a color measurement.
struct PilotEvidence { uint4 token [[color(0)]]; };
fragment PilotEvidence pilot_id(facade_fsInput v [[stage_in]], float4 pos [[position]],
                          constant uint& draw [[buffer(18)]], uint tid [[primitive_id]]) {
    return PilotEvidence{ uint4(draw + 1u, tid + 1u, as_type<uint>(pos.z), as_type<uint>(v.paint.w)) };
}
