#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct kovik_mask_fs_out
{
    float m_5 [[color(0)]];
};

struct kovik_mask_fs_in
{
    float4 m_7 [[user(locn0)]];
    float4 m_8 [[user(locn1)]];
};

fragment kovik_mask_fs_out kovik_mask_fs(kovik_mask_fs_in in [[stage_in]])
{
    kovik_mask_fs_out out = {};
    float _91 = in.m_7.z - in.m_8.x;
    float _100 = fast::min(fast::max((in.m_7.x - _91) / ((in.m_7.z + in.m_8.x) - _91), 0.0), 1.0);
    float _108 = in.m_7.w - in.m_8.y;
    float _117 = fast::min(fast::max((in.m_7.y - _108) / ((in.m_7.w + in.m_8.y) - _108), 0.0), 1.0);
    out.m_5 = fma(fma(-(_100 * _100), fma(-2.0, _100, 3.0), 1.0) * fma(-(_117 * _117), fma(-2.0, _117, 3.0), 1.0), 1.0 - in.m_8.w, in.m_8.z * in.m_8.w);
    return out;
}

