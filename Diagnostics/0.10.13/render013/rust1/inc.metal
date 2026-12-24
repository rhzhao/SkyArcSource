inline float pane_mask(metal::float2 panes, metal::float2 w, metal::float2 pitch, float fp) {
    using namespace metal;
    float4 packed0(panes, w);
    float3 packed1(pitch, fp);
    float _36 = 0.550000011920928955078125 * packed1.z;
    float _39 = fast::min(fast::max(_36 / packed1.x, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _42 = fast::min(fast::max(_36 / packed1.y, 0.004999999888241291046142578125), 0.449999988079071044921875);
    float _43 = packed0.z - _39;
    float _49 = fast::min(fast::max((packed0.x - _43) / ((packed0.z + _39) - _43), 0.0), 1.0);
    float _55 = packed0.w - _42;
    float _61 = fast::min(fast::max((packed0.y - _55) / ((packed0.w + _42) - _55), 0.0), 1.0);
    float _71 = fast::min(fast::max((packed1.z - 0.75) * 0.3278688490390777587890625, 0.0), 1.0);
    float _72 = _71 * _71;
    float _74 = fma(-2.0, _71, 3.0);
    return fma(fma(-(_49 * _49), fma(-2.0, _49, 3.0), 1.0) * fma(-(_61 * _61), fma(-2.0, _61, 3.0), 1.0), fma(-_72, _74, 1.0), ((packed0.z * packed0.w) * 4.0) * (_72 * _74));
}
