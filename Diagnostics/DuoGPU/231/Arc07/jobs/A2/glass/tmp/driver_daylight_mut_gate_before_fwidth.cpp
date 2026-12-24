#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,optics_x,flap,canopy;};struct Out{metal::float4 c;Tally t;long l[6];};extern long leafc[6];extern bool g_miss,g_helper;namespace metal{inline bool simd_is_helper_thread(){return g_helper;}}

#include <random>
#include <vector>
#include <cstdlib>
Tally tally;float g_salt;long leafc[6];bool g_miss,g_helper;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);int refmiss=atoi(argv[3]);long L[2][6]={};std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={32,37,59,63};int T=sizeof tags/4;
 long bad=0,nonfinite=0,all=0;printf("{\"tags\":{");
 for(int k=0;k<T;k++){long diff=0,back=0,down=0,saveS=0;Tally a={},b={};long glassBack=0;Tally ab={},bb={};
  for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);
   metal::float3 sun=dusk?metal::float3{-.86f,.27f,.43f}:metal::float3{.45f,.72f,-.52f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin=metal::float4{0,0,0,0};
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};if(i%17==0)n=metal::normalize(metal::float3{-sun.z,0,sun.x});q.n=metal::normalize(n);
   if(metal::dot(q.n,q.p-q.eye.xyz)>0)q.n=-q.n;
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   q.optics_x=1;q.flap=i%2?0.f:1.f;q.canopy=i%3?1.f:0.f;if(i%7==0){q.origin.xyz=q.p+q.n*U(3,9)+metal::float3{U(-3,3),U(-3,3),U(-3,3)};q.eye.xyz-=q.origin.xyz;q.canopy=0;}g_miss=false;g_helper=false;Out x=ref(q);g_helper=refmiss;In w=q;w.dx=w.dy=metal::float3{0,0,0};Out y=alt(w);{static int once=0;bool df=false;for(int j=0;j<3;j++)df|=fabsf(x.c[j]-y.c[j])>1.f/255;if(df&&!once++)fprintf(stderr,"tag %g fwidth %.3f rgb %.4f %.4f %.4f -> %.4f %.4f %.4f\n",tags[k],(double)metal::length(metal::abs(q.dx)+metal::abs(q.dy)),x.c[0],x.c[1],x.c[2],y.c[0],y.c[1],y.c[2]);}g_helper=false;all++;for(int j=0;j<6;j++){L[0][j]+=x.l[j];L[1][j]+=y.l[j];}
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;
   bool eq=true;for(int j=0;j<4;j++)eq&=!memcmp((float*)&x.c+j,(float*)&y.c+j,4);
   diff+=!eq;metal::float3 nn=q.n;bool bk=metal::dot(nn,sun)<=0;back+=bk;
   #define ADD(D,S) D.shadow_ray+=S.shadow_ray;D.reflect_ray+=S.reflect_ray;D.sample+=S.sample;D.compare+=S.compare;D.read+=S.read;D.sky+=S.sky;
   ADD(a,x.t)ADD(b,y.t)if(bk){ADD(ab,x.t)ADD(bb,y.t)}
  }
  bad+=diff;printf("%s\"%g\":{\"n\":%d,\"back\":%ld,\"diff\":%ld,\"shadow_rays\":[%ld,%ld],\"reflect_rays\":[%ld,%ld],\"samples\":[%ld,%ld],\"compares\":[%ld,%ld],\"window_sky\":[%ld,%ld]}",k?",":"",tags[k],N,back,diff,a.shadow_ray,b.shadow_ray,a.reflect_ray,b.reflect_ray,a.sample,b.sample,a.compare,b.compare,a.sky,b.sky);}
 printf("},\"leaf\":[[%ld,%ld,%ld,%ld,%ld,%ld],[%ld,%ld,%ld,%ld,%ld,%ld]]",L[0][0],L[0][1],L[0][2],L[0][3],L[0][4],L[0][5],L[1][0],L[1][1],L[1][2],L[1][3],L[1][4],L[1][5]);printf(",\"cases\":%ld,\"nonfinite\":%ld,\"diff\":%ld}\n",all,nonfinite,bad);}
