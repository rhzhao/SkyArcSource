    float _e7;
    float dx;
    float dz;
    metal::float3 mfW_values = metal::float3(0.0);
    if (water && mfW_t12_cross(h_4.xz, height_tex, mfW_values)) {
        _e7 = mfW_values.x;
        dx = mfW_values.y;
        dz = mfW_values.z;
    } else {
        _e7 = bed(h_4.xz, height_tex);
        metal::float2 step = metal::float2(16.0, 0.0);
        float _e13 = bed(h_4.xz + step, height_tex);
        float _e16 = bed(h_4.xz - step, height_tex);
        dx = _e13 - _e16;
        float _e21 = bed(h_4.xz + step.yx, height_tex);
        float _e25 = bed(h_4.xz - step.yx, height_tex);
        dz = _e21 - _e25;
    }
