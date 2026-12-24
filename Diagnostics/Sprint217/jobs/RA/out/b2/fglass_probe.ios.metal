#pragma clang diagnostic ignored "-Wmissing-prototypes"

#include <metal_stdlib>
#include <simd/simd.h>

using namespace metal;

struct _14
{
    float4 _m0[1];
};

static __attribute__((noinline))
float3 _12(float3 _248, float3 _249, float3 _250, float3 _251, float3 _252, float _253, float _254, bool _255, float _256, float3 _257, bool _258, float3 _259, float _260, float _261, float _262, float3 _263, float3 _264, float _265, float _266, float2 _267)
{
    float _285 = fma(0.944999992847442626953125, powr(1.0 - fast::clamp(abs(fma(_248.z, _249.z, fma(_248.x, _249.x, _248.y * _249.y))), 0.0, 1.0), 5.0), 0.054999999701976776123046875);
    float _306;
    if (_258)
    {
        _306 = 0.0;
    }
    else
    {
        _306 = powr(fast::clamp(fma(_250.z, _259.z, fma(_250.x, _259.x, _250.y * _259.y)), 0.0, 1.0), 1650.0 / fma(fast::min(_254, 3.0), 2.0, 1.0));
    }
    float _308 = fma(0.23000000417232513427734375, _260, 0.2800000011920928955078125);
    float _320 = 1.0 - smoothstep(0.0489999987185001373291015625, 0.083999998867511749267578125, _252.x);
    float _329;
    if (_261 > 0.5)
    {
        _329 = fma(0.38999998569488525390625, _320, 0.25);
    }
    else
    {
        _329 = fma(0.180000007152557373046875, _320, 0.1500000059604644775390625);
    }
    float _331 = fma(0.709999978542327880859375, _256, 0.5);
    float3 _344 = mix(float3(fma(_252.x, _308, 0.0089999996125698089599609375) * _331, fma(_252.y, _308, 0.01600000075995922088623046875) * _331, fma(_252.z, _308, 0.02099999971687793731689453125) * _331), _257 * fma(-_262, fma(-0.519999980926513671875, smoothstep(0.0, 0.4600000083446502685546875, _256), 0.430000007152557373046875), 1.0), float3(mix(_329, 0.964999973773956298828125, _285)));
    float _365 = smoothstep(0.0, 0.070000000298023223876953125, fma(_249.z, _264.z, fma(_249.x, _264.x, _249.y * _264.y)));
    float _370 = fma(1.60000002384185791015625, _285, 0.689999997615814208984375);
    float _371 = (((_263.x * _306) * _253) * _365) * _370;
    float _372 = (((_263.y * _306) * _253) * _365) * _370;
    float _373 = (((_263.z * _306) * _253) * _365) * _370;
    float3 _456;
    if (_255)
    {
        float _390 = 1.0 - _265;
        float _392 = smoothstep(0.10300000011920928955078125, 0.13099999725818634033203125, _252.x) * (_390 * _390);
        float _396 = 1.0 - _285;
        _456 = float3(fma(0.62999999523162841796875 * _392, _396, fma(_371, _266, _344.x)), fma(0.3400000035762786865234375 * _392, _396, fma(_372, _266, _344.y)), fma(0.14000000059604644775390625 * _392, _396, fma(_373, _266, _344.z)));
    }
    else
    {
        float _414;
        if (abs(_249.x) > abs(_249.z))
        {
            _414 = _251.z;
        }
        else
        {
            _414 = _251.x;
        }
        float2 _421 = abs(fract(float2(_414, _251.y) / _267) - float2(0.5));
        float _426 = fast::max(0.01200000010430812835693359375, (_254 / _267.x) * 0.5);
        float _439 = fast::max(0.01200000010430812835693359375, (_254 / _267.y) * 0.5);
        _456 = mix(_344 + float3(_371 * _266, _372 * _266, _373 * _266), float3(0.0240000002086162567138671875, 0.03599999845027923583984375, 0.05099999904632568359375), float3((0.670000016689300537109375 * fast::max((1.0 - smoothstep(0.0089999996125698089599609375 - _426, 0.0089999996125698089599609375 + _426, abs(_421.x))) * fast::clamp(0.0089999996125698089599609375 / _426, 0.0, 1.0), (1.0 - smoothstep(0.0089999996125698089599609375 - _439, 0.0089999996125698089599609375 + _439, abs(_421.y))) * fast::clamp(0.0089999996125698089599609375 / _439, 0.0, 1.0))) * (1.0 - smoothstep(0.1500000059604644775390625, 0.560000002384185791015625, _254))));
    }
    return _456;
}

kernel void fglass_probe(constant uint* spvBufferSizeConstants [[buffer(25)]], device _14& _10 [[buffer(0)]], device _14& _11 [[buffer(1)]], uint3 gl_GlobalInvocationID [[thread_position_in_grid]])
{
    constant uint& _10BufferSize = spvBufferSizeConstants[0];
    constant uint& _11BufferSize = spvBufferSizeConstants[1];
    uint _80 = (_10BufferSize - 0) / 16;
    uint _84 = 7u * gl_GlobalInvocationID.x;
    if (_84 < _80)
    {
        uint _92 = _84 + 1u;
        if (_92 < _80)
        {
            uint _100 = _84 + 2u;
            if (_100 < _80)
            {
                uint _108 = _84 + 3u;
                if (_108 < _80)
                {
                    uint _116 = _84 + 4u;
                    if (_116 < _80)
                    {
                        uint _124 = _84 + 5u;
                        if (_124 < _80)
                        {
                            uint _132 = _84 + 6u;
                            if (_132 < _80)
                            {
                                if (0u < _80)
                                {
                                    if (1u < _80)
                                    {
                                        if (2u < _80)
                                        {
                                            if (3u < _80)
                                            {
                                                if (4u < _80)
                                                {
                                                    if (5u < _80)
                                                    {
                                                        if (6u < _80)
                                                        {
                                                            if (7u < _80)
                                                            {
                                                                float3 _238 = _12(float3(_10._m0[_84].xyz), float3(_10._m0[_92].xyz), float3(_10._m0[_100].xyz), float3(_10._m0[_108].xyz), float3(_10._m0[_116].xyz), _10._m0[_84].w, _10._m0[_92].w, _10._m0[_100].w > 0.5, _10._m0[_108].w, float3(_10._m0[_124].xyz), _10._m0[_116].w > 0.5, float3(_10._m0[_132].xyz), _10._m0[_124].w, _10._m0[_132].w, ((device float*)&_10._m0[0u])[3u], float3(((device float*)&_10._m0[1u])[3u], ((device float*)&_10._m0[2u])[3u], ((device float*)&_10._m0[3u])[3u]), float3(_10._m0[_100].xzy), ((device float*)&_10._m0[4u])[3u], ((device float*)&_10._m0[5u])[3u], float2(((device float*)&_10._m0[6u])[3u], ((device float*)&_10._m0[7u])[3u]));
                                                                if (gl_GlobalInvocationID.x < ((_11BufferSize - 0) / 16))
                                                                {
                                                                    _11._m0[gl_GlobalInvocationID.x] = float4(_238, 1.0);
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
        else
        {
        }
    }
    else
    {
    }
}

