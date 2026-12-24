// AX01 草案 · Apple tile 内可见性缓冲 · 2026-12-19
// 未编译、未运行。仅表达数据流与接口，供后续对照。不得接入构建。
// 参照：冻结 216 Arc49 的 shaders/scene.wgsl (place, landscape)、district.wgsl (district_normal)、
//       src/apple/scene.rs:1136 "Survey and flight"。
// 约定：Surface、Globals g、place()、unpack_survey()、landscape 本体均来自现有生成的 MSL，
//       这里不重写，只写新增的三个入口和重建辅助函数。

#include <metal_stdlib>
using namespace metal;

// ---- 每帧表 ---------------------------------------------------------------
struct DrawEntry {            // 16 B，下标 = slot，slot 0 保留
    uint   index_first;       // 本次 draw 的首索引
    uint   vertex_base;       // 目前恒 0
    ushort geometry;          // 几何目录下标
    uchar  format;            // 0 Survey 28 B, 1 Facade 24 B, 2 Vertex 44 B
    uchar  flags;             // bit0: 入口强制 part = 3.5   bit1: 倒影裁剪入口
    uint   generation;        // 快照代号，仅诊断
};
struct GeometryRef {          // 参数缓冲中的指针对
    const device uchar *vertices;
    const device uint  *indices;
};

// ---- tile 内附件（128 bit / 像素） -----------------------------------------
struct VisTargets {
    half4 lit       [[color(0)]];   // BGRA8Unorm_sRGB，保存
    uint  prim      [[color(1)]];   // R32Uint，memoryless
    float footprint [[color(2)]];   // R32Float，memoryless
    uint  tag       [[color(3)]];   // R32Uint，memoryless：slot | format<<16
};

// ---- 可见性入口 ------------------------------------------------------------
struct VisOut {
    float4 clip [[position, invariant]];
    float3 local;                   // 与 Surface.local 同式，只为硬件 fwidth
    float  world_y;                 // 仅倒影裁剪使用
    uint   slot [[flat]];
};

// 立面流。settlement 流同理，换解包函数。baseInstance = slot。
[[vertex]] VisOut facade_vis_vs(/* FacadeIn a [[stage_in]], */ uint iid [[instance_id]])
{
    // Surface s = place(unpack_survey(pack_facade(a)));   // 与 facade_vs 完全相同的调用
    // return { s.clip, s.local, s.p.y + g.origin.y, iid };
    return {};
}

[[fragment]] VisTargets vis_fs(VisOut in, uint pid [[primitive_id]] /*, uint format 常量*/)
{
    VisTargets o;
    o.lit = half4(0);                                   // 解析时覆盖
    o.prim = pid;
    // scene.wgsl:611 同式。位于函数顶层，一致控制流。
    o.footprint = max(0.01f, length(fwidth(in.local)));
    o.tag = in.slot /* | format << 16 */;
    return o;
}

// 倒影通道的裁剪入口：与 mirror_land_fs / facade_clip_fs 同一判定，用同一插值量。
[[fragment]] VisTargets vis_clip_fs(VisOut in, uint pid [[primitive_id]])
{
    if (in.world_y < 0.0f) discard_fragment();
    VisTargets o; o.lit = half4(0); o.prim = pid;
    o.footprint = max(0.01f, length(fwidth(in.local)));   // discard 之后仍对 varying 求导，与前向同
    o.tag = in.slot;
    return o;
}

// 所有保留前向的入口：返回值追加 prim = 0, footprint = 0, tag = 0。

// ---- 重建 ------------------------------------------------------------------
// 齐次重心坐标。列为三个顶点的 clip.xyw。返回伴随矩阵，供多点求值。
static float3x3 bary_basis(float4 a, float4 b, float4 c)
{
    float3 p0 = a.xyw, p1 = b.xyw, p2 = c.xyw;
    // adj(M) 的三行分别是 p1×p2, p2×p0, p0×p1
    return transpose(float3x3(cross(p1, p2), cross(p2, p0), cross(p0, p1)));
}
static float3 bary_at(float3x3 A, float2 ndc)
{
    float3 l = A * float3(ndc, 1.0f);
    return l / (l.x + l.y + l.z);                        // 透视正确，可外延到三角形之外
}
static float2 ndc_of(float2 frag, float2 size)           // frag 为像素中心 (x+.5, y+.5)
{
    return float2(frag.x / size.x * 2.0f - 1.0f, 1.0f - frag.y / size.y * 2.0f);
}

// 面法线。Q 模式：复现 cross(dpdy(p), dpdx(p)) 的有限差分。N 模式：几何法线。
// 两者方向平行，district_normal 随后按朝向眼睛翻面，因此只差舍入。
static float3 face_q(float3 la, float3 lb, float3 lc, float3x3 A, float2 frag, float2 size)
{
    float2 q  = floor(frag * 0.5f) * 2.0f + 0.5f;        // 2×2 块左上像素中心
    float2 sx = float2(frag.x, frag.y);                  // “细”导数：取本像素所在行/列
    float  dx = (frag.x > q.x) ? -1.0f : 1.0f;
    float  dy = (frag.y > q.y) ? -1.0f : 1.0f;
    float3 l0 = bary_at(A, ndc_of(sx, size));
    float3 lx = bary_at(A, ndc_of(sx + float2(dx, 0), size));
    float3 ly = bary_at(A, ndc_of(sx + float2(0, dy), size));
    float3 p0 = la * l0.x + lb * l0.y + lc * l0.z;
    float3 ddx_ = ((la * lx.x + lb * lx.y + lc * lx.z) - p0) * dx;
    float3 ddy_ = ((la * ly.x + lb * ly.y + lc * ly.z) - p0) * dy;
    return cross(ddy_, ddx_);
}
static float3 face_n(float3 la, float3 lb, float3 lc)
{
    return cross(lb - la, lc - la);                      // 符号由调用方按朝向眼睛统一
}

// ---- 解析入口 --------------------------------------------------------------
// 全屏单三角形，深度测试 Always、不写深度。位于全部不透明绘制之后、透明绘制之前。
// 硬件求交入口与加速结构绑定与现有 land_fs 相同。
[[fragment]] half4 resolve_fs(float4 pos [[position]],
                              half4 lit  [[color(0)]],
                              uint  prim [[color(1)]],
                              float fp   [[color(2)]],
                              uint  tag  [[color(3)]]
                              /*, const device DrawEntry *draws, const device GeometryRef *directory,
                                  现有全部 uniform、纹理、加速结构绑定 */)
{
    uint slot = tag & 0xffffu;
    if (slot == 0u) return lit;                          // 前向像素原样写回。不 discard
    // DrawEntry d = draws[slot];
    // GeometryRef geo = directory[d.geometry];
    // uint i0 = geo.indices[d.index_first + 3u * prim + 0u] + d.vertex_base;  (i1, i2 同理)
    // Surface a = place(unpack(geo.vertices, i0, d.format));                  (b, c 同理)
    // float3x3 A = bary_basis(a.clip, b.clip, c.clip);
    // float3 l = bary_at(A, ndc_of(pos.xy, g.size.xy));
    // Surface s;
    //   // 差分形式：三顶点值相同时结果逐位等于 a（report.md 第二部分 C1，材质号精确比较依赖这一点）
    //   s.p = a.p + l.y*(b.p - a.p) + l.z*(c.p - a.p);   n, paint, local, occlusion 同理
    //   s.part = a.part;                     // flat。provoking vertex 约定待验
    //   if (d.flags & 1) s.part = 3.5;       // 与 facade_fs 相同的折叠
    // float3 face = face_q(a.local, b.local, c.local, A, pos.xy, g.size.xy);   // 或 face_n
    // return half4(landscape_explicit(s, face, fp));
    return lit;
}

// landscape_explicit 由生成步骤从 landscape 的同一份文本得到，仅三处替换：
//   district.wgsl:4   let f=cross(dpdy(p),dpdx(p));            → let f=face;
//   scene.wgsl:611    let footprint=max(.01,length(fwidth(s.local)));  → let footprint=fp;
//   scene.wgsl:155    hills() 内同式                             → 传入 fp
// 每处替换沿用 native_shaders.rs 的 assert!(source.contains(from)) 防漂移。
