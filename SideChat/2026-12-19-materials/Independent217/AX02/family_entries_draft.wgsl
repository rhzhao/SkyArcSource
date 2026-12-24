// AX02 草案 · 全函数族入口（未编译、未接入）。
// 拟追加位置：graphics/native_shaders.rs 中 facade_fs / facade_clip_fs / terrain_fs
// 的同一段 push_str（216 冻结树 193–205 行），与它们同级。
//
// 规则：族入口 = 「原判定原表达式的前缀」 + 「落空则调用通用 landscape」。
// 前缀只允许搬运不依赖 vis、light、jet 的分支。落空路径与 facade_fs 逐字相同。
// 所以任何三角形进任何族入口，结果都与 facade_fs 相同，分派表只影响快慢。

// 族 1 · Unshadowed：47 49 51 52 53。
// 下面五个分支逐字取自 scene.wgsl 606–613（序言）与 879–893（分支体），
// 判定仍用原来的 s.paint.w==… 精确比较，不改成 round，不假设插值恰为整数。
@fragment fn facade_unshadowed_fs(s:Surface)->@location(0) vec4f{
   var f=s;f.part=3.5;
   // —— 与 landscape() 开头相同的序言，导数在任何分支之前求值 ——
   let p=f.local+(g.eye.xyz+g.origin.xyz);
   var n=district_normal(f.n,f.local,true);
   if f.paint.w>=53.9 && f.paint.w<60.1 && dot(n,f.local)>0. {n=-n;}
   let footprint=max(.01,length(fwidth(f.local)));
   if at_night(){return tonemap(fog(night_scene(f,p,n,footprint),f.p));}
   let c=f.paint.rgb;
   // —— 前缀：不读 vis / light 的四个早退分支 ——
   if f.paint.w==51. {
      let d=length(p.xz-vec2f(2462.,-3302.));
      let ripple=sin(d*3.1-g.eye.w*3.8+noise(p.xz*.77)*5.);
      return tonemap(fog(c*(.86+.18*ripple)+vec3f(.11)*pow(max(0.,ripple),9.),f.p));
   }
   if f.paint.w==52. {
      let drops=noise3(p*.93-vec3f(0.,4.1*g.eye.w,0.));
      return tonemap(fog(c*(.55+1.1*drops),f.p));
   }
   if f.paint.w==47. || f.paint.w==53. {return tonemap(fog(c*mix(4.2,.79,smoothstep(.24,.79,g.sun.w)),f.p));}
   if f.paint.w==49. {
      let ray=reflect(normalize(f.p-g.eye.xyz),n);
      let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);
      return tonemap(fog(soft+c*(.34+.12*sat(n.y)),f.p));
   }
   // —— 落空：混合材质三角形、插值非整数、表过期、误分派，全部回到原路径 ——
   return landscape(f);
}

// 已知代价，须在接入时单列上报（Contract/Author 的三类读取计数约定）：
//   1. 本入口新增 1 处 g.sun.w 读取（47/53 分支）。clear_dusk 的常量折叠是整库文本替换，
//      结果仍正确，但 native_shaders.rs 里对读取次数的断言需要同步，不得删断言。
//   2. 追加入口会改变 7 库文本。关断 = 构建键缺省时不追加，7 库与基线逐字节相同。
//   3. 前缀与 landscape() 内同名分支是两份文本。若改用共享函数消除重复，
//      会改动基线 landscape 的结构，属于另一项候选，不在本稿范围。
//   4. landscape() 落空路径会重算序言（p、n、footprint）。只发生在落空像素上。
//
// 族 2–6（Kovik / Glass / Wall / Metal / Paving）都消费 light*vis，没有可搬的免费前缀。
// 它们的入口只有在 report.md §5 的 J5 条件成立后才写，本稿不提供。
