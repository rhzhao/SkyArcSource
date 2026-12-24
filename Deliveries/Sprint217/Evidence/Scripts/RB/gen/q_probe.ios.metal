#pragma clang diagnostic ignored "-Wmissing-prototypes"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _17
{
    float4 _m0[1];
};

static __attribute__((noinline))
float3 q_wave_packet(float2 _222, float _223, float4 _224, float4 _225, float4 _226, float4 _227)
{
    float4 _242 = (((_225 * _222.x) + (_226 * _222.y)) - (sqrt(sqrt((_225 * _225) + (_226 * _226)) * 9.81000041961669921875) * _223)) + _227;
    float4 _243 = sin(_242);
    float4 _249 = (_224 * cos(_242)) * (float4(1.0) + (_243 * 0.439999997615814208984375));
    return float3(dot(_224, _243 + (((_243 * _243) - float4(0.5)) * 0.2199999988079071044921875)), dot(_249, _225), dot(_249, _226));
}

static __attribute__((noinline))
float3 q_wave_swell(float2 _157, float _158)
{
    float _163 = dot(_157, float2(0.0089999996125698089599609375, -0.017999999225139617919921875)) + (0.114000000059604644775390625 * _158);
    float _167 = dot(_157, float2(0.02899999916553497314453125, 0.0130000002682209014892578125)) - (0.19300000369548797607421875 * _158);
    float2 _179 = _157 + float2((7.19999980926513671875 * sin(_163)) + (2.2999999523162841796875 * cos(_167)), (4.80000019073486328125 * sin(_167)) - (5.30000019073486328125 * cos(_163)));
    float3 _190 = q_wave_packet(_179, _158, float4(0.3819999992847442626953125, 0.22200000286102294921875, 0.15299999713897705078125, 0.090999998152256011962890625), float4(0.070000000298023223876953125, 0.097999997437000274658203125, 0.1369999945163726806640625, 0.1780000030994415283203125), float4(0.0320000015199184417724609375, 0.02700000070035457611083984375, -0.0240000002086162567138671875, 0.115000002086162567138671875), float4(0.0, 1.36000001430511474609375, 3.4100000858306884765625, 5.235000133514404296875)) + q_wave_packet(_179, _158, float4(0.041000001132488250732421875, 0.037000000476837158203125, 0.026000000536441802978515625, 0.017999999225139617919921875), float4(-0.06599999964237213134765625, 0.23999999463558197021484375, 0.1689999997615814208984375, 0.04500000178813934326171875), float4(0.1319999992847442626953125, 0.0419999994337558746337890625, -0.13300000131130218505859375, 0.20299999415874481201171875), float4(4.679999828338623046875, 1.10000002384185791015625, 2.650000095367431640625, 3.9200000762939453125));
    float _199 = ((7.19999980926513671875 * _190.y) * cos(_163)) + ((5.30000019073486328125 * _190.z) * sin(_163));
    float _208 = ((4.80000019073486328125 * _190.z) * cos(_167)) - ((2.2999999523162841796875 * _190.y) * sin(_167));
    return float3(_190.x, (_190.y + (0.0089999996125698089599609375 * _199)) + (0.02899999916553497314453125 * _208), (_190.z - (0.017999999225139617919921875 * _199)) + (0.0130000002682209014892578125 * _208)) * 2.24324321746826171875;
}

kernel void q_probe(constant uint* spvBufferSizeConstants [[buffer(25)]], device _17& pt [[buffer(0)]], device _17& amp [[buffer(1)]], device _17& kx [[buffer(2)]], device _17& kz [[buffer(3)]], device _17& ph [[buffer(4)]], device _17& _out [[buffer(5)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    constant uint& ptBufferSize = spvBufferSizeConstants[0];
    constant uint& ampBufferSize = spvBufferSizeConstants[1];
    constant uint& kxBufferSize = spvBufferSizeConstants[2];
    constant uint& kzBufferSize = spvBufferSizeConstants[3];
    constant uint& phBufferSize = spvBufferSizeConstants[4];
    constant uint& _outBufferSize = spvBufferSizeConstants[5];
    uint _97 = (_outBufferSize - 0) / 16;
    if (gl_GlobalInvocationID.x < ((ptBufferSize - 0) / 16))
    {
        float4 _104 = pt._m0[gl_GlobalInvocationID.x];
        float2 _107 = float2(_104.xy);
        uint _114 = 2u * gl_GlobalInvocationID.x;
        if (_114 < _97)
        {
            _out._m0[_114] = float4(q_wave_swell(_107, _104.z), 1.0);
            if (gl_GlobalInvocationID.x < ((ampBufferSize - 0) / 16))
            {
                if (gl_GlobalInvocationID.x < ((kxBufferSize - 0) / 16))
                {
                    if (gl_GlobalInvocationID.x < ((kzBufferSize - 0) / 16))
                    {
                        if (gl_GlobalInvocationID.x < ((phBufferSize - 0) / 16))
                        {
                            uint _151 = (2u * gl_GlobalInvocationID.x) + 1u;
                            if (_151 < _97)
                            {
                                _out._m0[_151] = float4(q_wave_packet(_107, _104.z, amp._m0[gl_GlobalInvocationID.x], kx._m0[gl_GlobalInvocationID.x], kz._m0[gl_GlobalInvocationID.x], ph._m0[gl_GlobalInvocationID.x]), 1.0);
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

