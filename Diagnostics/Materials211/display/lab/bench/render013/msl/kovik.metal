// district.wgsl 417–427. Keep AA, average and blur shared with the frame.
inline float kovik_mask(metal::float2 f, metal::float2 w, metal::float2 aa,
                        float avg, float blur) {
    metal::float2 cover = metal::float2(1.0) - metal::smoothstep(w - aa, w + aa, f);
    return metal::mix(cover.x * cover.y, avg, blur);
}
