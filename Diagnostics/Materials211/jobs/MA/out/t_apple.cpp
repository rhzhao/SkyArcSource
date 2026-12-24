#include "/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render025/MA/selftest/metal_shim.h"
namespace orig {
metal::float4 kovik_pane(
    float k_2
) {
    metal::float2 pitch = metal::float2(2.39, 3.36);
    metal::float2 halfPane = metal::float2(0.285, 0.295);
    if (k_2 == 54.0) {
        pitch = metal::float2(2.08, 3.32);
        halfPane = metal::float2(0.282, 0.325);
    }
    if (k_2 == 55.0) {
        pitch = metal::float2(2.66, 3.32);
        halfPane = metal::float2(0.226, 0.283);
    }
    if (k_2 == 57.0) {
        pitch.x = 3.64;
        halfPane = metal::float2(0.385, 0.31);
    }
    if (k_2 == 58.0) {
        pitch = metal::float2(3.24, 4.48);
        halfPane = metal::float2(0.377, 0.35);
    }
    if (k_2 == 59.0) {
        pitch = metal::float2(1.62, 4.06);
        halfPane = metal::float2(0.455, 0.363);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::float4(_e48, _e49);
}

metal::float3 kovik_rooms(
    float k_3,
    metal::float3 p_44,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane(k_3);
    float u_8 = metal::dot(metal::xz(p_44), metal::normalize(metal::float2(n_14.z, -(n_14.x)) + metal::float2(0.00001)));
    metal::float2 uv_20 = metal::float2(u_8, p_44.y - ((k_3 == 59.0) ? 42.69 : 22.25)) / _e4.xy();
    metal::float2 aa_2 = metal::clamp(metal::float2(0.47 * fp_8) / _e4.xy(), metal::float2(0.008), metal::float2(0.405));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::float2(0.5));
    metal::float2 cover_1 = metal::float2(1.0) - metal::smoothstep(_e4.zw() - aa_2, _e4.zw() + aa_2, f_7);
    float mean = (4.0 * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64, 3.2, fp_8);
    metal::float2 seed_2 = metal::floor(metal::xz(p_44) * 0.014);
    float _e70 = noise(metal::floor(uv_20 * metal::float2((k_3 == 59.0) ? 0.22 : 0.5, 1.0)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise(metal::floor(uv_20) + metal::float2(311.0, 151.0), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46, 0.69, (0.71 * _e70) + (0.29 * _e76));
    metal::float3 shade_4 = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, _e76) * ((k_3 >= 57.0) ? 0.94 : 0.26));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);
}


}
namespace mod {
metal::float4 kovik_pane(
    float k_2
) {
    // MA-P1 kovik_pane: branchless, packed float4(pitch.xy(), halfPane.zw()), bit-exact.
    metal::float4 ma_r = metal::float4(2.39, 3.36, 0.285, 0.295);
    ma_r = (k_2 == 54.0) ? metal::float4(2.08, 3.32, 0.282, 0.325) : ma_r;
    ma_r = (k_2 == 55.0) ? metal::float4(2.66, 3.32, 0.226, 0.283) : ma_r;
    ma_r = (k_2 == 57.0) ? metal::float4(3.64, 3.36, 0.385, 0.31) : ma_r;
    ma_r = (k_2 == 58.0) ? metal::float4(3.24, 4.48, 0.377, 0.35) : ma_r;
    ma_r = (k_2 == 59.0) ? metal::float4(1.62, 4.06, 0.455, 0.363) : ma_r;
    return ma_r;
}

metal::float3 kovik_rooms(
    float k_3,
    metal::float3 p_44,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane(k_3);
    float u_8 = metal::dot(metal::xz(p_44), metal::normalize(metal::float2(n_14.z, -(n_14.x)) + metal::float2(0.00001)));
    metal::float2 uv_20 = metal::float2(u_8, p_44.y - ((k_3 == 59.0) ? 42.69 : 22.25)) / _e4.xy();
    metal::float2 aa_2 = metal::clamp(metal::float2(0.47 * fp_8) / _e4.xy(), metal::float2(0.008), metal::float2(0.405));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::float2(0.5));
    metal::float2 cover_1 = metal::float2(1.0) - metal::smoothstep(_e4.zw() - aa_2, _e4.zw() + aa_2, f_7);
    float mean = (4.0 * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64, 3.2, fp_8);
    metal::float2 seed_2 = metal::floor(metal::xz(p_44) * 0.014);
    float _e70 = noise(metal::floor(uv_20 * metal::float2((k_3 == 59.0) ? 0.22 : 0.5, 1.0)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise(metal::floor(uv_20) + metal::float2(311.0, 151.0), noise_tex, repeat_samp);
    // MA-P2 kovik_rooms tail: FP32, same algorithm, folded constants and scalar factors.
    float ma_lt = metal::saturate(metal::fma(_e70, 3.0869565f, metal::fma(_e76, 1.2608696f, -2.0f)));
    float level = (ma_lt * ma_lt) * metal::fma(-2.0f, ma_lt, 3.0f);
    float ma_st = metal::saturate(metal::fma(_e76, 2.6315789f, -1.2631579f));
    float ma_s = (ma_st * ma_st) * metal::fma(-2.0f, ma_st, 3.0f);
    metal::float3 ma_d = (k_3 >= 57.0f) ? metal::float3(-0.4512f, 0.19552f, 0.73978f) : metal::float3(-0.1248f, 0.05408f, 0.20462f);
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    float ma_w = mask_2 * metal::fma(blur, -0.83f, 1.04f);
    float ma_a = (level * (1.0f - blur)) * ma_w;
    return metal::fma(ma_d, metal::float3(ma_s * ma_a), metal::fma(metal::float3(1.0f, 0.512f, 0.213f), metal::float3(ma_a), metal::float3(0.34f, 0.227f, 0.163f) * (blur * ma_w)));
}


}
namespace otail {
metal::float3 tail(float _e70, float _e76, float k_3, metal::float2 cover_1, float mean, float blur) {
    float level = metal::smoothstep(0.46, 0.69, (0.71 * _e70) + (0.29 * _e76));
    metal::float3 shade_4 = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, _e76) * ((k_3 >= 57.0) ? 0.94 : 0.26));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::float3(0.34, 0.227, 0.163), blur) * mask_2) * metal::mix(1.04, 0.21, blur);
}


}
namespace mtail {
metal::float3 tail(float _e70, float _e76, float k_3, metal::float2 cover_1, float mean, float blur) {
    // MA-P2 kovik_rooms tail: FP32, same algorithm, folded constants and scalar factors.
    float ma_lt = metal::saturate(metal::fma(_e70, 3.0869565f, metal::fma(_e76, 1.2608696f, -2.0f)));
    float level = (ma_lt * ma_lt) * metal::fma(-2.0f, ma_lt, 3.0f);
    float ma_st = metal::saturate(metal::fma(_e76, 2.6315789f, -1.2631579f));
    float ma_s = (ma_st * ma_st) * metal::fma(-2.0f, ma_st, 3.0f);
    metal::float3 ma_d = (k_3 >= 57.0f) ? metal::float3(-0.4512f, 0.19552f, 0.73978f) : metal::float3(-0.1248f, 0.05408f, 0.20462f);
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    float ma_w = mask_2 * metal::fma(blur, -0.83f, 1.04f);
    float ma_a = (level * (1.0f - blur)) * ma_w;
    return metal::fma(ma_d, metal::float3(ma_s * ma_a), metal::fma(metal::float3(1.0f, 0.512f, 0.213f), metal::float3(ma_a), metal::float3(0.34f, 0.227f, 0.163f) * (blur * ma_w)));
}


}

#include <cstdio>
#include <random>
#include <limits>
int main(){
  std::mt19937 rng(2111219);
  std::uniform_real_distribution<float> U(0.f,1.f);
  const float ks[]={53.f,54.f,55.f,56.f,57.f,58.f,59.f,60.f,56.5f,-0.0f,1e9f,std::numeric_limits<float>::quiet_NaN()};
  long n=0, pane_bad=0; double maxabs=0, maxrel=0;
  metal::texture2d<float, metal::access::sample> t; metal::sampler s;
  for(float k: ks){
#ifdef __FAST_MATH__
    if(k!=k) continue;
#endif
    metal::float4 a=orig::kovik_pane(k), b=mod::kovik_pane(k);
    if(memcmp(&a,&b,sizeof a)) pane_bad++;
  }
#ifdef __FAST_MATH__
  const int NK=11; // fast-math: NaN inputs are undefined behaviour, skip NaN k
#else
  const int NK=12;
#endif
  // tail-only: identical inputs into both tails (isolates the rewritten region)
  double tabs=0, trel=0; long tn=0;
  for(int i=0;i<2000000;i++){
    float k=ks[i%NK]; float ea=U(rng), eb=U(rng);
    if(i%7==0) ea=0.46f+0.23f*U(rng)*0.02f; if(i%11==0) eb=(i&1)?0.48f:0.86f;
    metal::float2 cv(U(rng),U(rng)); if(i%5==0) cv=metal::float2(1.f);
    float mean=4.f*0.226f*0.283f+U(rng)*0.4f, bl=(i%3==0)?0.f:(i%3==1?1.f:U(rng));
    metal::float3 a=otail::tail(ea,eb,k,cv,mean,bl), b=mtail::tail(ea,eb,k,cv,mean,bl);
    float av[3]={a.x,a.y,a.z}, bv[3]={b.x,b.y,b.z};
    for(int c=0;c<3;c++){ double d=std::fabs((double)av[c]-bv[c]); if(!(d<=tabs)) tabs=(d==d)?d:1e30;
      double r=d/std::fmax(1e-4,std::fabs((double)av[c])); if(r>trel) trel=r; }
    tn++;
  }
#ifdef __FAST_MATH__
  int full=0; // fast-math reorders the shared prefix per copy -> floor()/cell flips; full compare is strict-only
#else
  int full=1;
#endif
  for(int i=0;full && i<400000;i++){
    float k=ks[i%NK];
    metal::float3 p((U(rng)-.5f)*4000.f, U(rng)*160.f, (U(rng)-.5f)*4000.f);
    float th=U(rng)*6.2831853f; metal::float3 nn(std::cos(th),0.f,std::sin(th));
    float fp = (i&3)==0 ? U(rng)*0.8f : (i&3)==1 ? 0.49f+U(rng)*2.8f : (i&3)==2 ? U(rng)*U(rng)*6.f : 3.2f*U(rng)+0.6f;
    metal::float3 a=orig::kovik_rooms(k,p,nn,fp,t,s), b=mod::kovik_rooms(k,p,nn,fp,t,s);
    float av[3]={a.x,a.y,a.z}, bv[3]={b.x,b.y,b.z};
    for(int c=0;c<3;c++){ double d=std::fabs((double)av[c]-bv[c]);
      if(!(d<=maxabs)) maxabs = (d==d)? d : 1e30;
      double r=d/std::fmax(1e-4,std::fabs((double)av[c])); if(r>maxrel) maxrel=r; }
    n++;
  }
  printf("{\"tail_samples\":%ld,\"tail_max_abs\":%.3e,\"tail_max_rel\":%.3e,\"full_samples\":%ld,\"pane_bitexact_fail\":%ld,\"rooms_max_abs\":%.3e,\"rooms_max_rel\":%.3e}\n",tn,tabs,trel,n,pane_bad,maxabs,maxrel);
  return pane_bad!=0 || maxabs>2e-5 || tabs>2e-5;
}
