inline float kovik_mask(metal::float2 f, metal::float2 w, metal::float2 aa,
                        float avg, float blur) {
    using namespace metal;
    float4 packed0(f, w);
    float4 packed1(aa, avg, blur);
    float _91 = packed0.z - packed1.x;
    float _100 = fast::min(fast::max((packed0.x - _91) / ((packed0.z + packed1.x) - _91), 0.0), 1.0);
    float _108 = packed0.w - packed1.y;
    float _117 = fast::min(fast::max((packed0.y - _108) / ((packed0.w + packed1.y) - _108), 0.0), 1.0);
    return fma(fma(-(_100 * _100), fma(-2.0, _100, 3.0), 1.0) * fma(-(_117 * _117), fma(-2.0, _117, 3.0), 1.0), 1.0 - packed1.w, packed1.z * packed1.w);
}
