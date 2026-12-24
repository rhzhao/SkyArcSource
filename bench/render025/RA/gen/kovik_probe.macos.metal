#pragma clang diagnostic ignored "-Wmissing-prototypes"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _14
{
    float4 _m0[1];
};

static __attribute__((noinline))
float4 _11(float _129)
{
    bool2 _234 = bool2(_129 == 54.0);
    bool2 _238 = bool2(_129 == 55.0);
    float2 _241 = select(select(float2(2.3900001049041748046875, 3.3599998950958251953125), float2(2.0799999237060546875, 3.3199999332427978515625), _234), float2(2.6600000858306884765625, 3.3199999332427978515625), _238);
    bool _149 = _129 == 57.0;
    float2 _156;
    if (_149)
    {
        float2 _153 = _241;
        _153.x = 3.6400001049041748046875;
        _156 = _153;
    }
    else
    {
        _156 = _241;
    }
    bool2 _244 = bool2(_129 == 58.0);
    bool2 _248 = bool2(_129 == 59.0);
    return float4(select(select(_156, float2(3.2400000095367431640625, 4.480000019073486328125), _244), float2(1.62000000476837158203125, 4.059999942779541015625), _248), select(select(select(select(select(float2(0.2849999964237213134765625, 0.2949999868869781494140625), float2(0.282000005245208740234375, 0.324999988079071044921875), _234), float2(0.22599999606609344482421875, 0.28299999237060546875), _238), float2(0.3849999904632568359375, 0.310000002384185791015625), bool2(_149)), float2(0.3770000040531158447265625, 0.3499999940395355224609375), _244), float2(0.4550000131130218505859375, 0.3630000054836273193359375), _248));
}

static __attribute__((noinline))
float3 _12(float _178, float _179, float _180, float2 _181, float _182, float _183)
{
    float _203 = mix(_181.x * _181.y, _182, _183);
    float3 _207 = mix(mix(float3(1.0, 0.512000024318695068359375, 0.212999999523162841796875), float3(0.519999980926513671875, 0.7200000286102294921875, 1.0), float3(smoothstep(0.4799999892711639404296875, 0.86000001430511474609375, _180) * ((_178 >= 57.0) ? 0.939999997615814208984375 : 0.2599999904632568359375))) * smoothstep(0.4600000083446502685546875, 0.689999997615814208984375, fma(0.709999978542327880859375, _179, 0.2899999916553497314453125 * _180)), float3(0.3400000035762786865234375, 0.2269999980926513671875, 0.16300000250339508056640625), float3(_183));
    float _214 = mix(1.03999996185302734375, 0.20999999344348907470703125, _183);
    return float3((_207.x * _203) * _214, (_207.y * _203) * _214, (_207.z * _203) * _214);
}

kernel void kovik_probe(constant uint* spvBufferSizeConstants [[buffer(25)]], device _14& _9 [[buffer(0)]], device _14& _10 [[buffer(1)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    constant uint& _9BufferSize = spvBufferSizeConstants[0];
    constant uint& _10BufferSize = spvBufferSizeConstants[1];
    uint _81 = (_9BufferSize - 0) / 16;
    uint _83 = (_10BufferSize - 0) / 16;
    uint _85 = 2u * gl_GlobalInvocationID.x;
    if (_85 < _81)
    {
        float4 _91 = _9._m0[_85];
        uint _93 = _85 + 1u;
        if (_93 < _81)
        {
            float4 _99 = _9._m0[_93];
            if (_85 < _83)
            {
                _10._m0[_85] = _11(_91.x);
                if (_93 < _83)
                {
                    _10._m0[_93] = float4(_12(_91.x, _91.y, _91.z, float2(_99.xy), _99.z, _99.w), _91.w);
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

