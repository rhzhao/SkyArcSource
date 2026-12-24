// ---- 07 C02 light07 semantics (mirror of light07.rs; keep in lock step) ----
// Certificates only decide which hit distance feeds the ORIGINAL town_sun return
// expression; they never write a shading value themselves (same-quality by construction).
// -1 outside/mismatch, 0 ambiguous -> original city_query; 1 lit; 2 dark.
#ifndef L07_SEMANTICS
#define L07_SEMANTICS 1
#define L07_LIFT 0.12f
#define L07_TMIN 0.58f
#define L07_LIMIT 1150.0f
#define L07_LIT_MARGIN 0.49f
#define L07_DARK_NEAR 0.67f
#define L07_DARK_FAR 965.85f
#define L07_DOMAIN 32768.0f
#define L07_Z_LIMIT 65536.0f
// Hit distance substituted for a DARK certificate: any value <= 0.84*1150 gives the
// identical original result (smoothstep(966,1150,d) == 0). T_MIN is used.
#define L07_DARK_D 0.58f

// Three-state test. NaN / Inf / equality never certify.
inline int l07_classify(metal::float2 range, float z) {
    if (!(metal::abs(z) < L07_Z_LIMIT)) return 0;
    if (range.x < z + L07_LIT_MARGIN) return 1;
    if (range.y > z + L07_DARK_NEAR && range.x < z + L07_DARK_FAR) return 2;
    return 0;
}
inline bool l07_in_domain(metal::float3 o) {
    return metal::all(metal::abs(o) < metal::float3(L07_DOMAIN));
}
// Bitwise light match plus AS/scene snapshot equality. No tolerance.
inline bool l07_key_match(metal::float3 headSun, uint headSnapshot, metal::float3 sun, uint snapshot) {
    return headSnapshot == snapshot && metal::all(as_type<metal::uint3>(headSun) == as_type<metal::uint3>(sun));
}
// Reference lookup over the render031/SS07 layout (P1 may replace the layout, not the
// semantics). head = 4 float4 per profile: (s, base) (u, u0) (v, v0) (w, h, dx, dy).
// `fresh` = host-side proof that this table and the bound AS share one snapshot.
inline int l07_cert_ss07(device const metal::float2* grid, bool fresh, metal::float3 o, metal::float3 s) {
    if (!fresh || !l07_in_domain(o)) return -1;
    const uint k = s.y > 0.5f ? 0u : 4u;
    device const metal::float4* h = reinterpret_cast<device const metal::float4*>(grid) + k;
    const metal::float4 base = h[0];
    if (!(base.w >= 16.0f) || metal::any(as_type<metal::uint3>(s) != as_type<metal::uint3>(base.xyz))) return -1;
    const metal::float4 u = h[1], v = h[2], dim = h[3];
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) - metal::float2(u.w, v.w)) / dim.zw;
    if (!metal::all((cell >= metal::float2(0.f)) & (cell < dim.xy))) return -1;
    const uint index = uint(base.w) + uint(cell.y) * uint(dim.x) + uint(cell.x);
    return l07_classify(grid[index], metal::dot(o, s));
}
// Optional direct value (S4 may use only after proving bit equality on the target
// compiler; the patch itself uses distance substitution instead).
inline bool l07_factor(int cert, float dist, thread float& out) {
    if (cert == 1) { out = 1.0f; return true; }
    if (cert == 2) { out = 1.0 - ((0.94 * (1.0 - 0.0)) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist))); return true; }
    return false;
}
#ifndef L07_CERT
#define L07_CERT(o, s) (-1)
#endif
#endif
// ---- end light07 ----
