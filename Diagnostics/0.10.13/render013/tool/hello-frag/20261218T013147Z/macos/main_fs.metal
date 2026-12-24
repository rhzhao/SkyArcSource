#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _14
{
    float4 _m0;
    float _m1;
    float _m2;
    float _m3;
    float _m4;
};

struct _20
{
    _14 _m0;
};

struct main_fs_out
{
    float4 m_7 [[color(0)]];
};

struct main_fs_in
{
    float2 m_6 [[user(locn0)]];
};

fragment main_fs_out main_fs(main_fs_in in [[stage_in]], constant _20& _15 [[buffer(0)]], texture2d<float> _17 [[texture(1)]], sampler _16 [[sampler(2)]])
{
    main_fs_out out = {};
    float4 _108 = _17.sample(_16, in.m_6);
    out.m_7 = float4((_108.x * _15._m0._m0.x) * _15._m0._m1, (_108.y * _15._m0._m0.y) * _15._m0._m1, (_108.z * _15._m0._m0.z) * _15._m0._m1, _108.w * _15._m0._m0.w);
    return out;
}

