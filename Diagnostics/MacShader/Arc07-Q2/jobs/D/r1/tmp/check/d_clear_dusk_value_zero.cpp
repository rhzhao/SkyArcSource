#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics;};struct Log{int n;struct{int k;float v[8],near;}r[64];};extern Log g_log;struct Out{metal::float4 c;};
inline void raylog(int k,const float*v,float near){if(g_log.n>=64)__builtin_trap();auto&r=g_log.r[g_log.n++];r.k=k;memcpy(r.v,v,32);r.near=near;}

#include <random>
#include <cstdlib>
Tally tally;float g_salt;Log g_log;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int c,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(210722);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,31.5f,32,32.4f,33,34,35,36.6f,37,38,40,42,44,45,46,47,48,49,50,51,52,53,54,55,57,58,58.6f,59,60,62.6f,63,64,65,66,67};int T=sizeof tags/4;
 long diff=0,nonfinite=0,raydiff=0,idle=0,skipped=0,rays=0,kept=0,all=0;
 for(int k=0;k<T;k++)for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);
   metal::float3 sun=dusk?metal::float3{-.46f,.162f,-1.f}:metal::float3{.63f,.92f,.42f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin.w=i%11==0;q.optics=i%13==0?0.f:i%29==0?-1.f:1.f;
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};
   if(i%7==0){n=metal::normalize(metal::float3{-sun.z,0,sun.x});float e[]={0.f,1e-7f,-1e-7f,1e-6f,-1e-6f,-9e-6f,-1.1e-5f,1e-3f,-1e-3f};n+=sun*e[(i/7)%9];}
   q.n=metal::normalize(n);if(metal::dot(q.n,q.p-q.eye.xyz)>0)q.n=-q.n;
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=(float)(i%3);q.fogr=i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q);static Log a;a=g_log;Out y=alt(q);const Log&b=g_log;all++;rays+=a.n;kept+=b.n;
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;diff+=memcmp(&x.c,&y.c,16)!=0;
   // Independent rule: only shadow rays to the city set may vanish, and only on back-lit glass.
   float t=rintf(tags[k]);float nl=metal::dot(q.n,sun);bool glass=t==32||t==37||t==59||t==63;
   static Log w;w.n=0;for(int j=0;j<a.n;j++)if(a.r[j].k>2)w.r[w.n++]=a.r[j];
   auto same=[&](const Log&u){return u.n==b.n&&!memcmp(u.r,b.r,sizeof(u.r[0])*u.n);};
   bool full=same(a),cut=same(w);bool may=glass&&nl<-9e-6f,must=glass&&nl<-1.2e-5f;
   raydiff+=!( (full&&!must)||(cut&&may)||(full&&cut) );idle+=may;skipped+=a.n-b.n;}
 printf("{\"cases\":%ld,\"nonfinite\":%ld,\"pixel_diff\":%ld,\"ray_rule_breaks\":%ld,\"backlit_glass\":%ld,\"rays_F\":%ld,\"rays_out\":%ld,\"skipped\":%ld}\n",all,nonfinite,diff,raydiff,idle,rays,kept,skipped);}
