"""render019 · 手写 MSL 甲 · 建筑直射太阳阴影替换。

apply(src) 接收完整基准 MSL（0.10.15/solar/A.metal，冻结 188），
把 town_sun 整段替换为同目录 shadow.metal（新增 town_occluder + 手写 town_sun），
返回整份代码。不改绑定、不动其他函数；基准不符时断言失败。
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent

ORIGINAL = 'float town_sun(\n    metal::float3 p_22,\n    float dist_4,\n    constant Globals& g,\n    metal::raytracing::primitive_acceleration_structure nativeScene,\n    device type_15 const& surfaceColors,\n    device type_15 const& blocks,\n    constant _mslBufferSizes& _buffer_sizes\n) {\n    bool _e2 = at_night(g);\n    if (_e2) {\n        return 1.0;\n    }\n    if ((dist_4 > 3250.0) || metal::any(metal::abs(p_22.xz) >= metal::float2(24576.0))) {\n        return 1.0;\n    }\n    metal::uint2 cell_1 = static_cast<metal::uint2>((p_22.xz + metal::float2(24576.0)) / metal::float2(64.0));\n    metal::float4 _e29 = blocks[cell_1.x + (768u * cell_1.y)];\n    metal::float2 bounds = _e29.zw;\n    uint limits = static_cast<uint>(bounds.x);\n    float _e40 = g.sun.w;\n    bool _e48 = sunset(g);\n    uint packed_1 = _e48 ? (static_cast<uint>(bounds.y) >> 12u) : ((_e40 > 0.5) ? (limits & 4095u) : (limits >> 12u));\n    if (p_22.y >= (static_cast<float>(packed_1) - 8.0)) {\n        return 1.0;\n    }\n    metal::float4 _e64 = g.sun;\n    CityHit _e67 = city_query(p_22 + metal::float3(0.0, 0.12, 0.0), _e64.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);\n    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, _e67.d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_4)));\n}\n'


def apply(src: str) -> str:
    assert src.count(ORIGINAL) == 1, "shadow: town_sun 基准段须恰好出现一次"
    body = (HERE / "shadow.metal").read_text(encoding="utf-8")
    if not body.endswith("\n"):
        body += "\n"
    return src.replace(ORIGINAL, body, 1)


if __name__ == "__main__":
    import sys

    sys.stdout.write(apply(sys.stdin.read()))
