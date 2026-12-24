#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;
fragment float2 test(primitive_acceleration_structure as [[buffer(0)]], float4 p [[position]]) {
    ray r(p.xyz,float3(1, 0, 0),.10f,1000.f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r,as,params);
    float closest = r.max_distance;
    uint key = 0xffffffffu;
    while (query.next()) {
        float t = query.get_candidate_triangle_distance();
        uint id = query.get_candidate_primitive_id();
        if (t < closest || (t == closest && id < key)) {
            closest = t; key = id;
        }
    }
    return float2(closest,float(key));
}
