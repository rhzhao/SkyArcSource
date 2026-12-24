#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint;metal::float3 p,n,dx,dy;metal::float2 occ;float part,climate,fogr,seat,salt;};struct Out{metal::float4 c;Tally t;};

#include <random>
#include <vector>
#include <cstdlib>
Tally tally;float g_salt;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 float tags[]={0.0000f,1.0000f,2.0000f,3.0000f,4.0000f,5.0000f,6.0000f,7.0000f,8.0000f,9.0000f,10.0000f,11.0000f,12.0000f,13.0000f,14.0000f,15.0000f,16.0000f,17.0000f,18.0000f,19.0000f,20.0000f,21.0000f,22.0000f,23.0000f,24.0000f,25.0000f,26.0000f,27.0000f,28.0000f,29.0000f,30.0000f,31.0000f,32.0000f,33.0000f,34.0000f,35.0000f,36.0000f,37.0000f,38.0000f,39.0000f,40.0000f,41.0000f,42.0000f,43.0000f,44.0000f,45.0000f,46.0000f,47.0000f,48.0000f,49.0000f,50.0000f,51.0000f,52.0000f,53.0000f,54.0000f,55.0000f,56.0000f,57.0000f,58.0000f,59.0000f,60.0000f,61.0000f,62.0000f,63.0000f,64.0000f,65.0000f,66.0000f,67.0000f,68.0000f,22.5000f,22.8000f,23.2000f,23.4999f,23.5000f,23.8000f,24.2000f,24.4999f,24.5000f,24.8000f,25.2000f,25.4999f,25.5000f,25.8000f,26.2000f,26.4999f,26.5000f,26.8000f,27.2000f,27.4999f,27.5000f,27.8000f,28.2000f,28.4999f,28.5000f,28.8000f,29.2000f,29.4999f,29.5000f,29.8000f,30.2000f,30.4999f,30.5000f,30.8000f,31.2000f,31.4999f,31.5000f,31.8000f,32.2000f,32.4999f,32.5000f,32.8000f,33.2000f,33.4999f,33.5000f,33.8000f,34.2000f,34.4999f,34.5000f,34.8000f,35.2000f,35.4999f,35.5000f,35.8000f,36.2000f,36.4999f,36.5000f,36.8000f,37.2000f,37.4999f,37.5000f,37.8000f,38.2000f,38.4999f,38.5000f,38.8000f,39.2000f,39.4999f,39.5000f,39.8000f,40.2000f,40.4999f,40.5000f,40.8000f,41.2000f,41.4999f,41.5000f,41.8000f,42.2000f,42.4999f,42.5000f,42.8000f,43.2000f,43.4999f,43.5000f,43.8000f,44.2000f,44.4999f,44.5000f,44.8000f,45.2000f,45.4999f,45.5000f,45.8000f,46.2000f,46.4999f,46.5000f,46.8000f,47.2000f,47.4999f,47.5000f,47.8000f,48.2000f,48.4999f,48.5000f,48.8000f,49.2000f,49.4999f,49.5000f,49.8000f,50.2000f,50.4999f,50.5000f,50.8000f,51.2000f,51.4999f,51.5000f,51.8000f,52.2000f,52.4999f,52.5000f,52.8000f,53.2000f,53.4999f,53.5000f,53.8000f,54.2000f,54.4999f,54.5000f,54.8000f,55.2000f,55.4999f,55.5000f,55.8000f,56.2000f,56.4999f,56.5000f,56.8000f,57.2000f,57.4999f,57.5000f,57.8000f,58.2000f,58.4999f,58.5000f,58.8000f,59.2000f,59.4999f,59.5000f,59.8000f,60.2000f,60.4999f,60.5000f,60.8000f,61.2000f,61.4999f,61.5000f,61.8000f,62.2000f,62.4999f,62.5000f,62.8000f,63.2000f,63.4999f,63.5000f,63.8000f,64.2000f,64.4999f,64.5000f,64.8000f,65.2000f,65.4999f,65.5000f,65.8000f,66.2000f,66.4999f,66.5000f,66.8000f,67.2000f,67.4999f,1.3500f,2.4000f,5.4900f,0.5100f};int T=sizeof tags/4;
 long bad=0,nonfinite=0,all=0;printf("{\"tags\":{");
 for(int k=0;k<T;k++){long diff=0,back=0,down=0,saveS=0;Tally a={},b={};long glassBack=0;Tally ab={},bb={};
  for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);
   metal::float3 sun=dusk?metal::float3{-.86f,.27f,.43f}:metal::float3{.45f,.72f,-.52f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};q.origin=metal::float4{0,0,0,0};
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};if(i%17==0)n=metal::normalize(metal::float3{-sun.z,0,sun.x});q.n=metal::normalize(n);
   if(metal::dot(q.n,q.p-q.eye.xyz)>0)q.n=-q.n;
   q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
   q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[k]};q.part=3.5f;q.occ=metal::float2{U(0,1),U(0,1)};q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q),y=alt(q);all++;
   bool fin=true;for(int j=0;j<4;j++)fin&=std::isfinite(x.c[j]);nonfinite+=!fin;
   bool eq=true;for(int j=0;j<4;j++)eq&=!memcmp((float*)&x.c+j,(float*)&y.c+j,4);
   diff+=!eq;metal::float3 nn=q.n;bool bk=metal::dot(nn,sun)<=0;back+=bk;
   #define ADD(D,S) D.shadow_ray+=S.shadow_ray;D.reflect_ray+=S.reflect_ray;D.sample+=S.sample;D.compare+=S.compare;D.read+=S.read;D.sky+=S.sky;
   ADD(a,x.t)ADD(b,y.t)if(bk){ADD(ab,x.t)ADD(bb,y.t)}
  }
  bad+=diff;printf("%s\"%.4f\":{\"n\":%d,\"back\":%ld,\"diff\":%ld,\"shadow_rays\":[%ld,%ld],\"reflect_rays\":[%ld,%ld],\"samples\":[%ld,%ld],\"compares\":[%ld,%ld],\"window_sky\":[%ld,%ld]}",k?",":"",tags[k],N,back,diff,a.shadow_ray,b.shadow_ray,a.reflect_ray,b.reflect_ray,a.sample,b.sample,a.compare,b.compare,a.sky,b.sky);}
 printf("},\"cases\":%ld,\"nonfinite\":%ld,\"diff\":%ld}\n",all,nonfinite,bad);}
