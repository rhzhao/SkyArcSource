// CBD217 · R1 · 直线叶槽草案（W0 外提原文臂 + 胶水接线示意）
//
// 状态：静态草案。从未编译、未运行、未接入任何库。不是候选，不得直接追加到冻结库。
// 依据：D/stock/proof/M03stable/hardware.metal（217 Arc07，sha256 bdb82c79…），
//       行号为该文件行号。D = /Volumes/SkyArcStorage/Diagnostics/Sprint217。
// 用途：给 R2（S1）、R3（S2）一个可以直接对照的槽签名，给主线一个 W0 空对照的样子。
//
// 槽规则（report.md 第 4.1 节的缩写）
//   1. 形参只有按值传入的 FP32 标量和向量。不传 g、纹理、采样器、缓冲和加速结构。
//   2. 函数体是直线代码：没有 if、循环、提前 return、discard。
//   3. 不含导数，不含采样，不读 uniform。
//   4. 喂给 fract / floor / 比较门的除数常量由胶水按基线字面量传入。
//   5. 各臂只有槽函数体不同。槽外字节逐字相同（胶水指纹）。
//   6. 修饰固定为 static inline __attribute__((always_inline))，各臂相同。
//
// W0 臂 = 把基线译文的原表达式树原样搬进槽里，括号、次序和字面量都不改。
// R 臂、M0 臂、M 臂只替换下面两个函数的函数体，签名和胶水不动。

// ───────────────────────── S2 · 邻楼回光里的窗格滤波 ─────────────────────────
// 来源：building_light，hardware.metal:1805–1807 和 1813。
// WGSL：shaders/city_rays.wgsl:132–134、139。
// 触发：scene_ray 命中建筑（b.d < limit），命中面竖直（|face.y| < 0.5），
//       且 hit.color.w >= 0。
// 输入 11 个 float，加 1 个由胶水传入的节距常量。输出 1 个 float。
// 槽内没有 uniform 读取，所以与 clear_dusk 的 35 / 40 / 7 次文本特化无关。
static inline __attribute__((always_inline)) float cbd_s2_hit_window(
    metal::float3 q,        // 命中点，胶水 1793 行的 q_14
    metal::float3 face,     // 命中面法线，hit_2.face，来自 surface_hit 解码
    float hitD,             // hit_2.d
    float fp,               // 主表面像素足迹，由 landscape 的 fwidth 得到后按值传入
    float dist,             // 主表面到相机的距离，dist_2
    metal::float2 pitch     // 胶水传入 metal::float2(3.4, 3.65)
) {
    metal::float2 uv = metal::float2(metal::dot(q.xz, metal::float2(face.z, -(face.x))), q.y) / pitch;
    metal::float2 window = metal::abs(metal::fract(uv) - metal::float2(0.5));
    metal::float2 band = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
    return metal::mix(band.x * band.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (hitD / metal::max(12.0, dist)))));
}

// S2 胶水（building_light 内，其余行逐字保留）
//
//   if (metal::abs(hit_2.face.y) < 0.5) {
// -     metal::float2 uv_10 = ... / metal::float2(3.4, 3.65);                  // 1805 删
// -     metal::float2 window = ...;                                            // 1806 删
// -     metal::float2 band_1 = ...;                                            // 1807 删
//       if ((hit_2.color.w >= 1.0) && (hit_2.color.w <= 5.0)) { ... }          // 1808–1812 不动
// -     float filtered = metal::mix(band_1.x * band_1.y, 0.35, ...);           // 1813 删
// +     float filtered = cbd_s2_hit_window(q_14, hit_2.face, hit_2.d, fp, dist_2, metal::float2(3.4, 3.65));
//       metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), ...); // 1814 不动，采样留在胶水
//       ...
//
// uv_10、window、band_1 在 building_light 里只被 filtered 使用（静读 1781–1826），
// 所以把三行并到 1813 的位置不改变依赖关系。接入前要由检查器再确认一次。

// ───────────────────────── S1 · 本楼窗格覆盖率 ─────────────────────────
// 来源：district_paving 的 1–5 号立面，hardware.metal:2962、2978–2985。
// WGSL：shaders/district.wgsl:176、184–187。
// 触发：s.part == 3.5，k 为 1 到 5，|n.y| < 0.58，非夜间。RT 开关和镜像通道都会执行。
// cells 留在胶水（2961 行）。原因：floor(cells) 在 2994、2996、2997 三处直接当噪声纹理坐标，
// 除法若进槽，1 ULP 的差会让房间编号翻格。
struct CbdPane {
    metal::float2 panes;    // 之后供 3023、3024 的 sill 与 mullion 使用
    float mask;             // 之后供 3016 的 mask > 0.025 门和 surface 混合使用
    float fade;             // 之后供 2995、3000 的 room 与 lit 使用
};
static inline __attribute__((always_inline)) CbdPane cbd_s1_pane_cover(
    metal::float2 cells,    // 胶水 2961 行的 cells_1，不在槽内重算
    metal::float2 pitch,    // 胶水 2958 行的 pitch_2
    metal::float2 w,        // 胶水 2963–2974 行赋值后的 w
    float fp                // fp_6
) {
    CbdPane o;
    o.panes = metal::abs(metal::fract(cells) - metal::float2(0.5));
    metal::float2 aa = metal::clamp(metal::float2(0.55 * fp) / pitch, metal::float2(0.005), metal::float2(0.45));
    metal::float2 band = metal::float2(1.0) - metal::smoothstep(w - aa, w + aa, o.panes);
    o.fade = metal::smoothstep(0.75, 3.8, fp);
    o.mask = metal::mix(band.x * band.y, (w.x * w.y) * 4.0, o.fade);
    return o;
}

// S1 胶水（district_paving 内）
//
// -   metal::float2 panes = ...;                          // 2962 删
//     if (k_9 == 2.0) { w = ...; } ...                    // 2963–2974 不动
//     ...                                                 // 2975–2977 不动
// -   aa_1、_e439、_e441、band_2、fade_1、_e454、_e456、mask_1   // 2978–2985 删
// +   CbdPane pane = cbd_s1_pane_cover(cells_1, pitch_2, w, fp_6);
//     之后的 panes → pane.panes，mask_1 → pane.mask，fade_1 → pane.fade，其余逐字不变。
//
// 注意 3016 行的门 (g.optics.x > 0.5) && (mask_1 > 0.025) && (k != 3) 决定是否调用
// facade_glass，后者在主画面会发硬件反射查询。mask 的位级差异因此会改变射线数。
// S1 的验收必须比对门通过的像素数，不能只比颜色。

// ───────────────────────── Rust-GPU 臂的签名约定（注释，仅示意） ─────────────────────────
// 每个槽一个 Rust 函数，沿用 RA r2 与 RB 的做法：算术用 SPIR-V 指令 asm 直发，
// 关闭 spirv-opt，经计算着色器探针导出后只取函数体。本文件不重复那套构建与门禁。
//
//   pub fn cbd_s2_hit_window(q: Vec3, face: Vec3, hit_d: f32, fp: f32, dist: f32, pitch: Vec2) -> f32
//   pub fn cbd_s1_pane_cover(cells: Vec2, pitch: Vec2, w: Vec2, fp: f32) -> CbdPane   // #[repr(C)]
//
// 结构体返回值经 SPIRV-Cross 后的成员顺序、是否改成出参，都没有核对过，列为待验。
// 若被改成出参，S1 先拆成三个标量或向量返回的槽，不改胶水以外的任何东西。
