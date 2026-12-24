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

struct main_vs_out
{
    float2 m_4 [[user(locn0)]];
    float4 gl_Position [[position]];
};

vertex main_vs_out main_vs(uint gl_VertexIndex [[vertex_id]])
{
    main_vs_out out = {};
    float _57 = float((int(gl_VertexIndex) << 1) & 2);
    float _59 = float(int(gl_VertexIndex) & 2);
    out.m_4 = float2(_57, _59);
    out.gl_Position = float4(fma(_57, 2.0, -1.0), fma(-_59, 2.0, 1.0), 0.0, 1.0);
    return out;
}

