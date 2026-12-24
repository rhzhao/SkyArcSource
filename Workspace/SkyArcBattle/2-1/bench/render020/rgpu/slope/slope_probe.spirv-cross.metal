#pragma clang diagnostic ignored "-Wmissing-prototypes"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _11
{
    float2 _m0[1];
};

struct _13
{
    float4 _m0[1];
};

static __attribute__((noinline))
float3 _9(float _73, float _74)
{
    return mix(mix(mix(float3(0.4900000095367431640625, 0.3549999892711639404296875, 0.19599999487400054931640625), float3(0.086000002920627593994140625, 0.15800000727176666259765625, 0.076999999582767486572265625), float3(smoothstep(1.0, 19.0, _73))), float3(0.185000002384185791015625, 0.16799999773502349853515625, 0.15600000321865081787109375), float3(smoothstep(720.0, 1090.0, _73))), float3(0.7599999904632568359375, 0.802999973297119140625, 0.839999973773956298828125), float3(_74));
}

kernel void slope_probe(constant uint* spvBufferSizeConstants [[buffer(25)]], device _11& _7 [[buffer(0)]], device _13& _8 [[buffer(1)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    constant uint& _7BufferSize = spvBufferSizeConstants[0];
    constant uint& _8BufferSize = spvBufferSizeConstants[1];
    if (gl_GlobalInvocationID.x < ((_7BufferSize - 0) / 8))
    {
        if (gl_GlobalInvocationID.x < ((_8BufferSize - 0) / 16))
        {
            _8._m0[gl_GlobalInvocationID.x] = float4(_9(_7._m0[gl_GlobalInvocationID.x].x, _7._m0[gl_GlobalInvocationID.x].y), 1.0);
        }
        else
        {
        }
    }
    else
    {
    }
}

