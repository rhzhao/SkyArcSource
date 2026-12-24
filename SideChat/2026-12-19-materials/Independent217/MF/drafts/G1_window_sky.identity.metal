// Independent217 MF 草案，未编译、未运行。示范“整函数替换”模块体的书写格式。
// 槽位 G1 window_sky，身份改写。对照原文：D/baseline/hardware.metal 2708–2714（216 Arc49 A）。
//
// 文件内容是函数体，不含签名和外层花括号。签名永远取自目标库的实际声明。
// @名字@ 绑定同序形参，名字为 Naga 形参去掉 _数字 后缀（p_40 → p，dir_1 → dir）。
// 资源形参（g、noise_tex、repeat_samp、twilight_map）无后缀，直接书写，检查器核对它们确在签名里。
// 求和顺序、幂次与 sat 位置照抄原文，默认 fast-math 下仍不保证逐比特一致，须出图核对。

    metal::float4 sun = g.sun;
    float facing = sat(metal::dot(@dir@, sun.xyz));
    float disc = ((0.454 * metal::pow(facing, 23.0)) + (0.81 * metal::pow(facing, 162.0))) + (1.02 * metal::pow(facing, 920.0));
    metal::float3 sky = sky_from(@p@, @dir@, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 tint = sunColor(g);
    float shade = sat(@exposure@);
    return metal::max(metal::float3(0.0), sky - ((tint * disc) * (1.0 - shade)));

// 本体读取 g.sun 整个向量但只用 .xyz。若写成 sun.w 就绕开了 clear_dusk 的文本折叠，
// 检查器 F2 规则会拒收（见 report §4 反例 2）。
