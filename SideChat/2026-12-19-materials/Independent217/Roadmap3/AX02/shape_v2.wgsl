// AX02 Roadmap3 附件 · 族入口形状第二版（伪代码，未编译、未接入）。
// 取代 ../../AX02/family_entries_draft.wgsl 的形状。前稿保留原样，不再推荐。
//
// 前稿的问题：前缀里按 paint.w 逐片元返回之后再调用 landscape(f)，
// 而 landscape 开头有 district_normal 的 dpdx/dpdy（district.wgsl:4）和 fwidth（scene.wgsl:611）。
// 这等于把求导放进了非统一控制流。Handoff/AX/README.md 已指出，成立。
//
// 第二版规则：
//   1. 序言只算一次，且在任何依赖片元值的分支之前。
//   2. 主体不再含序言里的求导，改为接收 p、n、footprint。
//   3. 入口 = 序言 → 夜间返回 → 无日照前缀 → 主体。落空仍回到主体，入口仍是全函数。
//   4. hills() 自带 fwidth（scene.wgsl:155），基线里就在分支内调用（616、827）。
//      这是基线行为，原样保留，不修、不搬。

// —— 第 0 步（只改参数的对照，R2-0）：把 landscape 拆成序言 + 主体，行为不变 ——
fn landscape(s:Surface)->vec4f{
   let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);   // 606–607 原文
   var n=district_normal(s.n,s.local,s.part==3.5);                        // 608，含 dpdx/dpdy
   if s.part==3.5 && s.paint.w>=53.9 && s.paint.w<60.1 && dot(n,s.local)>0. {n=-n;}  // 610
   let footprint=max(.01,length(fwidth(s.local)));                        // 611
   if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}  // 613，at_night 只读 uniform
   return landscape_lit(s,p,n,footprint);                                 // 614 起的原文整体搬入
}
// landscape_lit 内原 608 行的 `let dist=length(s.p-g.eye.xyz);` 随主体搬入，不是导数。

// —— 第 1 步（单项入口，R2-2）：只认材质 49，其余材质由第一轮直方图决定是否加入 ——
@fragment fn facade_sky49_fs(s:Surface)->@location(0) vec4f{
   var f=s;f.part=3.5;
   let p=f.local+(g.eye.xyz+g.origin.xyz);
   var n=district_normal(f.n,f.local,true);
   if f.paint.w>=53.9 && f.paint.w<60.1 && dot(n,f.local)>0. {n=-n;}
   let footprint=max(.01,length(fwidth(f.local)));
   if at_night(){return tonemap(fog(night_scene(f,p,n,footprint),f.p));}
   if f.paint.w==49. {                                                    // 889–893 原文，判定不变
      let ray=reflect(normalize(f.p-g.eye.xyz),n);
      let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);
      return tonemap(fog(soft+f.paint.rgb*(.34+.12*sat(n.y)),f.p));
   }
   return landscape_lit(f,p,n,footprint);                                 // 落空：无求导
}

// 静态核对清单（读生成的 MSL 即可，不需要运行）：
//   a. 入口内联后的求导指令只出现在第一个依赖 paint.w 的条件跳转之前，
//      例外只有 hills() 内那一处，且位置与基线相同。
//   b. landscape_lit 内不再出现 dfdx / dfdy / fwidth（hills 除外）。
//   c. sky_from、fog、tonemap、noise 全部使用显式 LOD 采样（common.wgsl:27–36 为 textureSampleLevel），
//      没有隐式求导。sky_from 函数体未通读，须补核。
//   d. tracer.intersect 计数仍为 5，opaque.intersect 仍为 1（pipeline.rs 的断言）。
