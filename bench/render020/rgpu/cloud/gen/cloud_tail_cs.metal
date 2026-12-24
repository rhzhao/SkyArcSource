#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _13
{
    float _m0[1];
};

kernel void cloud_tail_cs(device _13& _6 [[buffer(0)]], device _13& _7 [[buffer(1)]], device _13& _8 [[buffer(2)]], device _13& _9 [[buffer(3)]], device _13& _10 [[buffer(4)]], device _13& _11 [[buffer(5)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    float _63 = smoothstep(0.2700000107288360595703125, 0.680000007152557373046875, _7._m0[gl_GlobalInvocationID.x]);
    float _65 = 1.0 - smoothstep(0.7400000095367431640625, 0.980000019073486328125, _7._m0[gl_GlobalInvocationID.x]);
    _11._m0[gl_GlobalInvocationID.x] = (fast::clamp(fma(0.02099999971687793731689453125 * (_63 * _65), _9._m0[gl_GlobalInvocationID.x] - 0.5, fma(fma(-_63, _65, 1.0) * (-0.0309999994933605194091796875), 1.0 - _8._m0[gl_GlobalInvocationID.x], _6._m0[gl_GlobalInvocationID.x] + fma(0.02700000070035457611083984375, _10._m0[gl_GlobalInvocationID.x], fma(0.085000000894069671630859375, _8._m0[gl_GlobalInvocationID.x], 0.05099999904632568359375 * _9._m0[gl_GlobalInvocationID.x])))) * 7.80000019073486328125, 0.0, 1.0) * smoothstep(0.0, 0.20999999344348907470703125, _7._m0[gl_GlobalInvocationID.x])) * (1.0 - smoothstep(0.689999997615814208984375, 1.0, _7._m0[gl_GlobalInvocationID.x]));
}

