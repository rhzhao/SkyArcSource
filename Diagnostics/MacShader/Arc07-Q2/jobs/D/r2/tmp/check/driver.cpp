#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics;};struct Log{int n;struct{int k;float v[8],near;}r[64];};extern Log g_log;struct Out{metal::float4 c;};
inline void raylog(int k,const float*v,float near){if(g_log.n>=64)__builtin_trap();auto&r=g_log.r[g_log.n++];r.k=k;for(int i=0;i<8;i++){uint32_t b=bitsof(v+i);memcpy(r.v+i,&b,4);}r.near=near;}

#include <random>
#include <cstdlib>
Tally tally;float g_salt;Log g_log;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out cost(const In&);Out alt(const In&);
using metal::float3;
static bool sentinel(float3 n){return n.x==.6f&&n.y==-.8f&&n.z==0.f;}
static float3 shade(const In&q,bool&flip){                 // district_normal, then the 53.9..60.1 flip
 float3 l=q.p-q.eye.xyz,n;flip=false;
 if(sentinel(q.n)){float3 f=metal::cross(q.dy,q.dx);n=f*(1.f/sqrtf(fmaxf(1e-18f,metal::dot(f,f))));if(!(metal::dot(n,-l)>=0.f))n=-n;}
 else n=metal::normalize(q.n);
 if(q.paint.w>=53.9f&&q.paint.w<60.1f&&metal::dot(n,l)>0.f){n=-n;flip=true;}
 return n;}
static bool same4(const Out&x,const Out&y){for(int j=0;j<4;j++){float a=x.c[j],b=y.c[j];if(memcmp(&a,&b,4)&&!(a!=a&&b!=b))return false;}return true;}
static bool finite4(const Out&x){for(int j=0;j<4;j++)if(!std::isfinite((float)x.c[j]))return false;return true;}
int main(int c,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]),ray=atoi(argv[3]),noise=atoi(argv[4]);std::mt19937 r(221222);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,31.5f,31.999998f,32,32.4f,32.5f,32.500004f,33,34,35,36.5f,36.500004f,36.6f,37,37.499996f,37.5f,38,40,42,44,45,46,47,47.000004f,48,49,50,51,52,53,53.95f,54,55,57,58,58.5f,58.500004f,58.6f,59,59.499996f,59.5f,60,62.5f,62.500004f,62.6f,63,63.499996f,63.5f,64,65,66,67};int T=sizeof tags/4;
 long all=0,diff=0,bad=0,nonF=0,nonNew=0,idle=0,idleDn=0,idleFlip=0,idleSun=0,degen=0,edgeIdle=0,edgeLive=0,raysF=0,rays=0,sF=0,s=0,cF=0,cc=0;
 for(int k=0;k<T;k++)for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);int kind=r()%8;
   float3 sun=dusk?float3{-.46f,.162f,-1.f}:float3{.63f,.92f,.42f};sun=metal::normalize(sun);bool other=r()%3==0;
   if(other){float y=U(0,1);y=.01f+.99f*y*y;float a=U(0,6.2831853f),h=sqrtf(fmaxf(0.f,1-y*y));sun=metal::normalize(float3{cosf(a)*h,y,sinf(a)*h});}
   q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin.w=r()%11==0;{int o=r()%29;q.optics=o<3?0.f:o==3?-1.f:1.f;}
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=r()%2?0.f:-6.f;
   float a0=U(0,6.2831853f);float3 n={cosf(a0),r()%4?0.f:U(-.9f,.9f),sinf(a0)};
   q.dx=float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=float3{0,U(.01f,.5f),0};
   if(kind==5||kind==6){float e[]={0.f,1e-7f,-1e-7f,1e-6f,-1e-6f,-9e-6f,-9.9e-6f,-1e-5f,-1e-5f,-1e-5f,-1.01e-5f,-1.1e-5f,1e-5f,1e-3f,-1e-3f};
     n=metal::normalize(float3{-sun.z,0,sun.x});if(r()%2)n=metal::normalize(n+metal::cross(n,sun)*U(-2,2));n+=sun*e[r()%15];}
   n=metal::normalize(n);if(r()%2&&metal::dot(n,q.p-q.eye.xyz)>0)n=-n;      // half stay as stored, so 59 must flip on its own
   if(kind==6){int u=(int)(r()%5)-2;for(;u>0;u--)n.x=nextafterf(n.x,2.f);for(;u<0;u++)n.x=nextafterf(n.x,-2.f);}
   if(kind==4)n*=U(.2f,1.f);                                              // interpolated, not unit length
   if(kind==3||kind==7){n=float3{.6f,-.8f,0.f};q.dx=float3{U(-.4f,.4f),U(-.4f,.4f),U(-.4f,.4f)};q.dy=float3{U(-.4f,.4f),U(-.4f,.4f),U(-.4f,.4f)};}
   bool dead=false;if(kind==7&&r()%4==0){dead=true;if(r()%2)q.dx=q.dy=float3{0,0,0};else n=float3{0,0,0};}
   q.n=n;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=(float)(r()%3);q.fogr=r()%5?0.f:U(1000,16000);q.salt=(float)(r()%97);
   bool flip;float3 m=shade(q,flip);float t=rintf(tags[k]),nl=metal::dot(m,sun);bool glass=t==32||t==37||t==59||t==63,off=glass&&nl<-1.0e-5f;
   tally=Tally{};cost(q);Tally tc=tally;
   tally=Tally{};Out x=ref(q);static Log a;a=g_log;Tally ta=tally;
   tally=Tally{};Out y=alt(q);const Log&b=g_log;Tally tb=tally;
   all++;raysF+=a.n;rays+=b.n;sF+=ta.sample;s+=tb.sample;cF+=ta.compare;cc+=tb.compare;
   diff+=!same4(x,y);bool fx=finite4(x),fy=finite4(y);if(dead)degen++;else nonF+=!fx;nonNew+=fx&&!fy;
   // Only city shadow rays (kinds 1, 2) and only the two explicit noise calls may go, and only when off.
   static Log w;w.n=0;for(int j=0;j<a.n;j++)if(a.r[j].k>2||!(off&&ray))w.r[w.n++]=a.r[j];
   bool ok=w.n==b.n&&!memcmp(w.r,b.r,sizeof(w.r[0])*w.n);
   bool cut=off&&noise;ok&=tb.sum==ta.sum-(cut?tc.sum:0)&&tb.sample==ta.sample-(cut?tc.sample:0)&&tb.compare==ta.compare&&tb.read==ta.read;
   bad+=!ok;idle+=off;idleDn+=off&&sentinel(q.n);idleFlip+=off&&flip;idleSun+=off&&other;
   if(glass&&fabsf(nl+1e-5f)<3e-7f){if(off)edgeIdle++;else edgeLive++;}}
 printf("{\"cases\":%ld,\"pixel_diff\":%ld,\"rule_breaks\":%ld,\"nonfinite_F\":%ld,\"nonfinite_new\":%ld,\"idle\":%ld,\"idle_derivative_normal\":%ld,\"idle_flipped_59\":%ld,\"idle_other_sun\":%ld,\"degenerate\":%ld,\"edge_idle\":%ld,\"edge_live\":%ld,\"rays_F\":%ld,\"rays_skipped\":%ld,\"samples_F\":%ld,\"samples_skipped\":%ld,\"compares_skipped\":%ld}\n",
  all,diff,bad,nonF,nonNew,idle,idleDn,idleFlip,idleSun,degen,edgeIdle,edgeLive,raysF,raysF-rays,sF,sF-s,cF-cc);}
