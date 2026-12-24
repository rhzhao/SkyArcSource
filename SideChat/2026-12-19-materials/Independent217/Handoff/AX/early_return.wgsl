// 冻结 216 Arc49 的 landscape 内嵌片段。仅供静态评审。
// 插入到原第 613 行之后。同步移除原 879–893 行，保留外围分支。
 if s.part==3.5 {
    let c=s.paint.rgb;
    if s.paint.w==51. {
       let d=length(p.xz-vec2f(2462.,-3302.));
       let ripple=sin(d*3.1-g.eye.w*3.8+noise(p.xz*.77)*5.);
       return tonemap(fog(c*(.86+.18*ripple)+vec3f(.11)*pow(max(0.,ripple),9.),s.p));
    }
    if s.paint.w==52. {
       let drops=noise3(p*.93-vec3f(0.,4.1*g.eye.w,0.));
       return tonemap(fog(c*(.55+1.1*drops),s.p));
    }
    if s.paint.w==47. || s.paint.w==53. {return tonemap(fog(c*mix(4.2,.79,smoothstep(.24,.79,g.sun.w)),s.p));}
    if s.paint.w==49. {
       let ray=reflect(normalize(s.p-g.eye.xyz),n);
       let soft=sky_from(p,ray)*.092+vec3f(.008,.012,.018);
       return tonemap(fog(soft+c*(.34+.12*sat(n.y)),s.p));
    }
 }
