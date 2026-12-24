#include <metal_stdlib>
struct LodMorph { metal::packed_half3 step; ushort group; uint tint; };
static_assert(sizeof(LodMorph) == 12, "LodMorph size must be 12");
static_assert(__builtin_offsetof(LodMorph, step) == 0, "step offset 0");
static_assert(__builtin_offsetof(LodMorph, group) == 6, "group offset 6");
static_assert(__builtin_offsetof(LodMorph, tint) == 8, "tint offset 8");
