#pragma clang diagnostic ignored "-Wmissing-prototypes"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _18
{
    float4 _m0[1];
};

static __attribute__((noinline))
float3 _16(float2 _226, float _227, float4 _228, float4 _229, float4 _230, float4 _231)
{
    float4 _286 = sqrt(sqrt(float4(fma(_229.x, _229.x, _230.x * _230.x), fma(_229.y, _229.y, _230.y * _230.y), fma(_229.z, _229.z, _230.z * _230.z), fma(_229.w, _229.w, _230.w * _230.w))) * 9.81000041961669921875);
    float4 _300 = float4(fma(-_286.x, _227, fma(_229.x, _226.x, _230.x * _226.y)), fma(-_286.y, _227, fma(_229.y, _226.x, _230.y * _226.y)), fma(-_286.z, _227, fma(_229.z, _226.x, _230.z * _226.y)), fma(-_286.w, _227, fma(_229.w, _226.x, _230.w * _226.y))) + _231;
    float4 _301 = sin(_300);
    float4 _302 = cos(_300);
    float _315 = _301.x;
    float _317 = _301.y;
    float _319 = _301.z;
    float _321 = _301.w;
    float4 _331 = float4((_228.x * _302.x) * fma(0.439999997615814208984375, _315, 1.0), (_228.y * _302.y) * fma(0.439999997615814208984375, _317, 1.0), (_228.z * _302.z) * fma(0.439999997615814208984375, _319, 1.0), (_228.w * _302.w) * fma(0.439999997615814208984375, _321, 1.0));
    return float3(dot(_228, _301 + float4(0.2199999988079071044921875 * fma(_315, _315, -0.5), 0.2199999988079071044921875 * fma(_317, _317, -0.5), 0.2199999988079071044921875 * fma(_319, _319, -0.5), 0.2199999988079071044921875 * fma(_321, _321, -0.5))), dot(_331, _229), dot(_331, _230));
}

static __attribute__((noinline))
float3 _15(float2 _158, float _159)
{
    float _164 = fma(0.114000000059604644775390625, _159, dot(_158, float2(0.0089999996125698089599609375, -0.017999999225139617919921875)));
    float _168 = fma(-0.19300000369548797607421875, _159, dot(_158, float2(0.02899999916553497314453125, 0.0130000002682209014892578125)));
    float _169 = sin(_164);
    float _171 = cos(_168);
    float _174 = sin(_168);
    float _176 = cos(_164);
    float2 _180 = _158 + float2(fma(7.19999980926513671875, _169, 2.2999999523162841796875 * _171), fma(4.80000019073486328125, _174, _176 * (-5.30000019073486328125)));
    float3 _185 = _16(_180, _159, float4(0.3819999992847442626953125, 0.22200000286102294921875, 0.15299999713897705078125, 0.090999998152256011962890625), float4(0.070000000298023223876953125, 0.097999997437000274658203125, 0.1369999945163726806640625, 0.1780000030994415283203125), float4(0.0320000015199184417724609375, 0.02700000070035457611083984375, -0.0240000002086162567138671875, 0.115000002086162567138671875), float4(0.0, 1.36000001430511474609375, 3.4100000858306884765625, 5.235000133514404296875));
    float3 _190 = _16(_180, _159, float4(0.041000001132488250732421875, 0.037000000476837158203125, 0.026000000536441802978515625, 0.017999999225139617919921875), float4(-0.06599999964237213134765625, 0.23999999463558197021484375, 0.1689999997615814208984375, 0.04500000178813934326171875), float4(0.1319999992847442626953125, 0.0419999994337558746337890625, -0.13300000131130218505859375, 0.20299999415874481201171875), float4(4.679999828338623046875, 1.10000002384185791015625, 2.650000095367431640625, 3.9200000762939453125));
    float _196 = _185.y + _190.y;
    float _199 = _185.z + _190.z;
    float _206 = fma(7.19999980926513671875 * _196, _176, (5.30000019073486328125 * _199) * _169);
    float _213 = fma(4.80000019073486328125 * _199, _171, -((2.2999999523162841796875 * _196) * _174));
    return float3((_185.x + _190.x) * 2.24324321746826171875, fma(0.02899999916553497314453125, _213, fma(0.0089999996125698089599609375, _206, _196)) * 2.24324321746826171875, fma(0.0130000002682209014892578125, _213, fma(-0.017999999225139617919921875, _206, _199)) * 2.24324321746826171875);
}

kernel void q_probe(constant uint* spvBufferSizeConstants [[buffer(25)]], device _18& _9 [[buffer(0)]], device _18& _10 [[buffer(1)]], device _18& _11 [[buffer(2)]], device _18& _12 [[buffer(3)]], device _18& _13 [[buffer(4)]], device _18& _14 [[buffer(5)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    constant uint& _9BufferSize = spvBufferSizeConstants[0];
    constant uint& _10BufferSize = spvBufferSizeConstants[1];
    constant uint& _11BufferSize = spvBufferSizeConstants[2];
    constant uint& _12BufferSize = spvBufferSizeConstants[3];
    constant uint& _13BufferSize = spvBufferSizeConstants[4];
    constant uint& _14BufferSize = spvBufferSizeConstants[5];
    uint _98 = (_14BufferSize - 0) / 16;
    if (gl_GlobalInvocationID.x < ((_9BufferSize - 0) / 16))
    {
        float4 _105 = _9._m0[gl_GlobalInvocationID.x];
        float2 _108 = float2(_105.xy);
        uint _115 = 2u * gl_GlobalInvocationID.x;
        if (_115 < _98)
        {
            _14._m0[_115] = float4(_15(_108, _105.z), 1.0);
            if (gl_GlobalInvocationID.x < ((_10BufferSize - 0) / 16))
            {
                if (gl_GlobalInvocationID.x < ((_11BufferSize - 0) / 16))
                {
                    if (gl_GlobalInvocationID.x < ((_12BufferSize - 0) / 16))
                    {
                        if (gl_GlobalInvocationID.x < ((_13BufferSize - 0) / 16))
                        {
                            uint _152 = _115 + 1u;
                            if (_152 < _98)
                            {
                                _14._m0[_152] = float4(_16(_108, _105.z, _10._m0[gl_GlobalInvocationID.x], _11._m0[gl_GlobalInvocationID.x], _12._m0[gl_GlobalInvocationID.x], _13._m0[gl_GlobalInvocationID.x]), 1.0);
                            }
                            else
                            {
                            }
                        }
                        else
                        {
                        }
                    }
                    else
                    {
                    }
                }
                else
                {
                }
            }
            else
            {
            }
        }
        else
        {
        }
    }
    else
    {
    }
}

