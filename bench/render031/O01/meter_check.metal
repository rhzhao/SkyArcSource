
// ===== O01 correctness-only kernel. Compiled only when the correctness test prepends
// `#define METER_CHECK 1`; the timing library from `standalone` never sees it.
#if defined(METER_CHECK)
// Rays come from the host ([origin,bound],[direction,bias]) so the reference never depends on
// GPU arithmetic. One thread runs all three native queries on the same ray and snapshot.
kernel void checkTrace(device uint4* dst [[buffer(0)]],device const float4* rays [[buffer(1)]],primitive_acceleration_structure scene [[buffer(2)]],uint i [[thread_position_in_grid]]) {
    float4 a=rays[2u*i];
    float4 b=rays[2u*i+1u];
    float2 hitAny=nativeAny(a.xyz,b.xyz,a.w,b.w,scene);
    float2 hitNear=nativeHit(a.xyz,b.xyz,a.w,b.w,scene);
    float2 hitTie=reflectedHit(a.xyz,b.xyz,a.w,b.w,scene);
    dst[2u*i]=uint4(as_type<uint>(hitAny.x),uint(int(hitAny.y)),as_type<uint>(hitNear.x),uint(int(hitNear.y)));
    dst[2u*i+1u]=uint4(as_type<uint>(hitTie.x),uint(int(hitTie.y)),as_type<uint>(b.z),i);
}
#endif
