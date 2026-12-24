// GP-only uint4 attachment pass. None of these outputs are color pixels.
struct F3ValueOutput {
    metal::uint4 address [[color(0)]];
    metal::uint4 hit [[color(1)]];
    metal::uint4 first [[color(2)]];
    metal::uint4 last [[color(3)]];
};

inline F3ValueOutput f3_output(thread const GP219& gp, float mode, float view) {
    const bool illegal = mode != 219.0f || view > 0.5f || gp.n > 2u ||
                         ((gp.code >> 24u) & 7u) == 7u;
    const uint tag = 0xd7000000u | (gp.site << 20u) | (gp.n << 16u) |
                     (gp.point << 12u) | (gp.stage << 8u) | gp.reason | gp.cityFlags |
                     (illegal ? 0x80u : 0u);
    return F3ValueOutput {
        metal::uint4(tag, gp.raw, gp.first, gp.last),
        metal::uint4(gp.bound, as_type<uint>(gp.cityD), gp.code | 0xe0000000u, as_type<uint>(gp.d)),
        gp.firstValue, gp.lastValue
    };
}

typedef metal::uint4 F3Rows[1];

inline metal::uint4 f3_mask(uint raw) {
    if (!F3_KEYED) { return metal::uint4(0u); }
    metal::uint4 x = metal::uint4(raw ^ F3_SEED) ^
        metal::uint4(0x243f6a88u, 0x85a308d3u, 0x13198a2eu, 0x03707344u);
    x ^= x >> 16u;
    x *= 0x7feb352du;
    x ^= x >> 15u;
    x *= 0x846ca68bu;
    return x ^ (x >> 16u);
}

inline metal::float4 f3_restore(metal::uint4 value, uint raw) {
    metal::uint4 bits = value ^ f3_mask(raw);
    // A failed keyed diagnostic can decode arbitrary bits. Keep corrupt words
    // away from float-to-uint conversion. CPU still checks the unmodified row.
    if (F3_KEYED && (((bits.w & 0x7fffffffu) >= 0x4b800000u) ||
         metal::any((bits.xyz & 0x7f800000u) == 0x7f800000u))) {
        return metal::float4(0.0f);
    }
    return as_type<metal::float4>(bits);
}

// Only a preselected twin injection may use a different decoding key.
// Capture raw segments before decoding. Never use the reported j as the oracle.
inline bool f3_injected(uint raw, uint claimed, uint point) {
    return point != 0u && point == F3_FAULT &&
           (raw == 37u || raw == 63u) && claimed == (raw ^ 26u);
}

inline uint f3_decode_key(uint raw, uint claimed, uint point) {
    return f3_injected(raw, claimed, point) ? (raw ^ 26u) : raw;
}

struct F3Load {
    metal::uint4 value;
    uint source;
};

inline F3Load f3_fetch(device F3Rows const& page, uint bytes, uint j) {
    if (bytes == 0u || (bytes & 15u) != 0u || bytes > 0x10000000u ||
        j > 0x00ffffffu || j >= (bytes >> 4u)) {
        return F3Load {metal::uint4(0u), 0xffffffffu};
    }
    return F3Load {page[j], j};
}

inline metal::float4 f3_observe(thread GP219& gp, F3Load record, uint point) {
    const uint expected = point == 2u ? 1u : 0u;
    const uint reason = gp.n != expected ? 3u :
                        (record.source == 0xffffffffu || gp.raw >= (gp.bound >> 4u)) ? 2u :
                        record.source != gp.raw ? 1u : 0u;
    if (reason != 0u) {
        if (gp.reason == 0u) {
            gp.reason = reason;
            gp.stage = point;
        } else {
            gp.code = 0x07000000u;
        }
    }
    if (gp.n == 0u) {
        gp.point = point;
        gp.first = record.source;
        gp.firstValue = record.value;
    }
    gp.last = record.source;
    gp.lastValue = record.value;
    gp.n += 1u;
    if (reason == 2u) { return metal::float4(0.0f); }
    return f3_restore(record.value, f3_decode_key(gp.raw, record.source, point));
}
