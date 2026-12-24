
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <random>
typedef float float2 __attribute__((ext_vector_type(2)));
typedef float float3 __attribute__((ext_vector_type(3)));
typedef float float4 __attribute__((ext_vector_type(4)));
typedef int bool2 __attribute__((ext_vector_type(2)));
static float2 mk2(float a){return float2{a,a};} static float2 mk2(float a,float b){return float2{a,b};}
static float3 mk3(float a){return float3{a,a,a};} static float3 mk3(float a,float b,float c){return float3{a,b,c};}
static float4 mk4(float2 a,float2 b){return float4{a.x,a.y,b.x,b.y};}
static bool2 mkb2(bool b){return bool2{b?-1:0,b?-1:0};}
static float2 select(float2 a,float2 b,bool2 c){return float2{c.x?b.x:a.x,c.y?b.y:a.y};}
static float mix(float a,float b,float t){return a+(b-a)*t;}
static float3 mix(float3 a,float3 b,float3 t){return a+(b-a)*t;}
static float3 mix(float3 a,float3 b,float t){return a+(b-a)*t;}
static float smoothstep(float e0,float e1,float x){float t=fminf(fmaxf((x-e0)/(e1-e0),0.0f),1.0f);return t*t*(3.0f-2.0f*t);}
static float4 orig_pane(
    float k_3
) {
    float2 pitch = mk2(2.39f, 3.36f);
    float2 halfPane = mk2(0.285f, 0.295f);
    if (k_3 == 54.0f) {
        pitch = mk2(2.08f, 3.32f);
        halfPane = mk2(0.282f, 0.325f);
    }
    if (k_3 == 55.0f) {
        pitch = mk2(2.66f, 3.32f);
        halfPane = mk2(0.226f, 0.283f);
    }
    if (k_3 == 57.0f) {
        pitch.x = 3.64f;
        halfPane = mk2(0.385f, 0.31f);
    }
    if (k_3 == 58.0f) {
        pitch = mk2(3.24f, 4.48f);
        halfPane = mk2(0.377f, 0.35f);
    }
    if (k_3 == 59.0f) {
        pitch = mk2(1.62f, 4.06f);
        halfPane = mk2(0.455f, 0.363f);
    }
    float2 _e48 = pitch;
    float2 _e49 = halfPane;
    return mk4(_e48, _e49);
}
static float3 orig_tail(float k_4, float _e70, float _e76, float2 cover_1, float mean, float blur) {
    float level = smoothstep(0.46f, 0.69f, (0.71f * _e70) + (0.29f * _e76));
    float3 shade_4 = mix(mk3(1.0f, 0.512f, 0.213f), mk3(0.52f, 0.72f, 1.0f), smoothstep(0.48f, 0.86f, _e76) * ((k_4 >= 57.0f) ? 0.94f : 0.26f));
    float mask_2 = mix(cover_1.x * cover_1.y, mean, blur);
    return (mix(shade_4 * level, mk3(0.34f, 0.227f, 0.163f), blur) * mask_2) * mix(1.04f, 0.21f, blur);
}
// render025 RA Rust-GPU P（SPIRV-Cross 产物 sha256 f860b15ce423e941…；机械适配：改名、去 noinline、加 ）
static float4 skyarc_rgpu_kovik_pane(float _129)
{
    bool2 _234 = mkb2(_129 == 54.0f);
    bool2 _238 = mkb2(_129 == 55.0f);
    float2 _241 = select(select(mk2(2.3900001049041748046875f, 3.3599998950958251953125f), mk2(2.0799999237060546875f, 3.3199999332427978515625f), _234), mk2(2.6600000858306884765625f, 3.3199999332427978515625f), _238);
    bool _149 = _129 == 57.0f;
    float2 _156;
    if (_149)
    {
        float2 _153 = _241;
        _153.x = 3.6400001049041748046875f;
        _156 = _153;
    }
    else
    {
        _156 = _241;
    }
    bool2 _244 = mkb2(_129 == 58.0f);
    bool2 _248 = mkb2(_129 == 59.0f);
    return mk4(select(select(_156, mk2(3.2400000095367431640625f, 4.480000019073486328125f), _244), mk2(1.62000000476837158203125f, 4.059999942779541015625f), _248), select(select(select(select(select(mk2(0.2849999964237213134765625f, 0.2949999868869781494140625f), mk2(0.282000005245208740234375f, 0.324999988079071044921875f), _234), mk2(0.22599999606609344482421875f, 0.28299999237060546875f), _238), mk2(0.3849999904632568359375f, 0.310000002384185791015625f), mkb2(_149)), mk2(0.3770000040531158447265625f, 0.3499999940395355224609375f), _244), mk2(0.4550000131130218505859375f, 0.3630000054836273193359375f), _248));
}
static float3 skyarc_rgpu_kovik_rooms_tail(float _178, float _179, float _180, float2 _181, float _182, float _183)
{
    float _203 = mix(_181.x * _181.y, _182, _183);
    float3 _207 = mix(mix(mk3(1.0f, 0.512000024318695068359375f, 0.212999999523162841796875f), mk3(0.519999980926513671875f, 0.7200000286102294921875f, 1.0f), mk3(smoothstep(0.4799999892711639404296875f, 0.86000001430511474609375f, _180) * ((_178 >= 57.0f) ? 0.939999997615814208984375f : 0.2599999904632568359375f))) * smoothstep(0.4600000083446502685546875f, 0.689999997615814208984375f, fma(0.709999978542327880859375f, _179, 0.2899999916553497314453125f * _180)), mk3(0.3400000035762786865234375f, 0.2269999980926513671875f, 0.16300000250339508056640625f), mk3(_183));
    float _214 = mix(1.03999996185302734375f, 0.20999999344348907470703125f, _183);
    return mk3((_207.x * _203) * _214, (_207.y * _203) * _214, (_207.z * _203) * _214);
}


static bool same(float a,float b){ if(std::isnan(a)&&std::isnan(b)) return true; uint32_t x,y; memcpy(&x,&a,4); memcpy(&y,&b,4); return x==y; }
static long ulp(float a,float b){ int32_t x,y; memcpy(&x,&a,4); memcpy(&y,&b,4); if(x<0)x=INT32_MIN-x; if(y<0)y=INT32_MIN-y; long d=(long)x-(long)y; return d<0?-d:d; }
int main(){
  const float ks[]={0.f,-0.f,40.f,53.f,54.f,nextafterf(54.f,55.f),55.f,56.f,57.f,nextafterf(57.f,0.f),58.f,59.f,60.f,61.f,NAN,INFINITY,-INFINITY};
  long pane_n=0,pane_bad=0;
  for(float k:ks){ float4 a=orig_pane(k), b=skyarc_rgpu_kovik_pane(k); for(int i=0;i<4;i++){pane_n++; if(!same(a[i],b[i])) pane_bad++;} }
  std::mt19937 rng(20261219u); std::uniform_real_distribution<float> U(-0.05f,1.05f), V(0.f,1.f);
  long n=0,bad=0,maxu=0; double maxabs=0;
  for(float k:ks) for(int it=0; it<200000; it++){
    float s=U(rng), bl=U(rng), bz = it%10==0 ? (float)(it/10%3)*0.5f : V(rng);
    float2 cv{V(rng),V(rng)}; if(it%7==0) cv=float2{1.f,1.f};
    float4 pn=orig_pane(k); float mean=(4.0f*pn.z)*pn.w;
    float3 a=orig_tail(k,s,bl,cv,mean,bz), b=skyarc_rgpu_kovik_rooms_tail(k,s,bl,cv,mean,bz);
    for(int i=0;i<3;i++){ n++; if(!same(a[i],b[i])){ bad++; long u=ulp(a[i],b[i]); if(u>maxu)maxu=u; double d=fabs((double)a[i]-b[i]); if(d>maxabs)maxabs=d; } }
  }
  printf("{\"pane_values\":%ld,\"pane_mismatch\":%ld,\"tail_values\":%ld,\"tail_mismatch\":%ld,\"tail_max_ulp\":%ld,\"tail_max_abs\":%.3e}\n",pane_n,pane_bad,n,bad,maxu,maxabs);
  return 0;
}
