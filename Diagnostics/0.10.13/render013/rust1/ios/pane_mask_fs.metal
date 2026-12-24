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
    float _36 = 0.550000011920928955078125 * in.m_4.z;
    float _39 = fast::min(fast::max(_36 / in.m_4.x, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _42 = fast::min(fast::max(_36 / in.m_4.y, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _43 = in.m_3.z - _39;
    float _49 = fast::min(fast::max((in.m_3.x - _43) / ((in.m_3.z + _39) - _43), 0.0), 1.0);
    float _55 = in.m_3.w - _42;
    float _61 = fast::min(fast::max((in.m_3.y - _55) / ((in.m_3.w + _42) - _55), 0.0), 1.0);
    float _71 = fast::min(fast::max((in.m_4.z - 0.75) * 0.3278688490390777587890625, 0.0), 1.0);
    float _72 = _71 * _71;
    float _74 = fma(-2.0, _71, 3.0);
    out.m_5 = fma(fma(-(_49 * _49), fma(-2.0, _49, 3.0), 1.0) * fma(-(_61 * _61), fma(-2.0, _61, 3.0), 1.0), fma(-_72, _74, 1.0), ((in.m_3.z * in.m_3.w) * 4.0) * (_72 * _74));
    return out;
}

