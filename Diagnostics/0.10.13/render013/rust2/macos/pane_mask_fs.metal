#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct pane_mask_fs_out
{
    float m_5 [[color(0)]];
};

struct pane_mask_fs_in
{
    float4 m_3 [[user(locn0)]];
    float3 m_4 [[user(locn1)]];
};

fragment pane_mask_fs_out pane_mask_fs(pane_mask_fs_in in [[stage_in]])
{
    pane_mask_fs_out out = {};
    float _39 = 0.550000011920928955078125 * in.m_4.z;
    float _42 = fast::min(fast::max(_39 / in.m_4.x, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _45 = fast::min(fast::max(_39 / in.m_4.y, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _46 = in.m_3.z - _42;
    float _52 = fast::min(fast::max((in.m_3.x - _46) / ((in.m_3.z + _42) - _46), 0.0), 1.0);
    float _58 = in.m_3.w - _45;
    float _64 = fast::min(fast::max((in.m_3.y - _58) / ((in.m_3.w + _45) - _58), 0.0), 1.0);
    float _74 = fast::min(fast::max((in.m_4.z - 0.75) * 0.3278688490390777587890625, 0.0), 1.0);
    float _75 = _74 * _74;
    float _77 = fma(-2.0, _74, 3.0);
    out.m_5 = fma(fma(-(_52 * _52), fma(-2.0, _52, 3.0), 1.0) * fma(-(_64 * _64), fma(-2.0, _64, 3.0), 1.0), fma(-_75, _77, 1.0), ((in.m_3.z * in.m_3.w) * 4.0) * (_75 * _77));
    return out;
}

