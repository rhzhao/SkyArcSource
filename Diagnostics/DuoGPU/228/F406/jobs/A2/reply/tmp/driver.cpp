#include "shim.h"
struct In{metal::float4 sun,origin,eye,paint,optics;metal::float3 p,n,dx,dy;float part,climate,fogr,seat,salt,fp;int scen;};struct Out{metal::float4 c;Tally t;};

#include <random>
#include <cstdlib>
Tally tally;float g_salt;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
int main(int argc,char**argv){int dusk=atoi(argv[1]),N=atoi(argv[2]);std::mt19937 r(228406);auto U=[&](float a,float b){return a+(b-a)*(r()>>8)/16777216.f;};
 {float a[2]={1,2};unsigned long long x=0,y=0;chain(x,0,a,1);chain(x,0,a+1,1);chain(y,0,a+1,1);chain(y,0,a,1);if(x==y){puts("order-blind trace");return 2;}}
 const float tags[]={0,1,2,3,4,5,6,11,14,24,27,29,30,31,32,33,34,35,37,38,40,42,44,45,46,47,48,49,51,52,54,55,57,58,59,60,63,64,66,67};const int T=sizeof tags/4;
 const float parts[]={3.5f,8,1,3,9,85,86,0};
 metal::float3 sun=metal::normalize(dusk?metal::float3{-.86f,.27f,.43f}:metal::float3{.45f,.72f,-.52f});
 printf("[");
 for(int sc=0;sc<8;sc++){long diff=0,rt=0,cmp=0,nan=0,rays=0,edge=0,sky[2]={0,0};
  for(int i=0;i<N;i++){In q;memset(&q,0,sizeof q);q.scen=sc;q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
   q.eye=metal::float4{U(1940,2060),U(20,900),U(-2560,-2440),U(0,500)};
   q.optics=metal::float4{sc==3?0.f:sc==4?-1.f:1.f,1,0,0};q.origin=metal::float4{0,0,0,sc==2?1.f:0.f};
   float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+metal::float3{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
   float a0=U(0,6.2831853f);metal::float3 n=metal::normalize(metal::float3{cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)});if(metal::dot(n,q.p-q.eye.xyz)>0)n=-n;
   q.part=sc==0?3.5f:parts[i%8];q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tags[(i/8)%T]};if(q.part==0||q.part==86)q.paint.w=U(0,1);
   if(sc>=5){float y=i%2?U(-.09f,.09f):-.04f+U(-1e-5f,1e-5f);if(i%3==0)y=U(-1,1);n=metal::float3{cosf(a0),0,sinf(a0)};q.p=q.eye.xyz+d*metal::normalize(metal::float3{cosf(th),y,sinf(th)});
     const float ox[]={1,1,0,-1,.5f};q.optics.x=ox[i%5];q.origin.w=(i/5)%3==0;q.paint.w=U(0,1);if(sc==6)n.x=NAN;edge+=fabsf(y+.04f)<2e-5f;}
   q.n=n;q.fp=U(.01f,3);q.seat=i%2?0.f:-6.f;q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
   if(sc==7){if(i%4==0)q.climate=NAN;if(i%4==1)q.climate=INFINITY;if(i%4==2)q.sun.w=NAN;if(i%4==3)q.sun.x=NAN;}
   q.dx=metal::float3{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=metal::float3{0,U(.01f,.5f),0};
   Out x=ref(q),y=alt(q);bool eq=true,nn=false;for(int j=0;j<4;j++){bool a=x.c[j]!=x.c[j],b=y.c[j]!=y.c[j];nn|=a;eq&=a||b?a==b:!memcmp((float*)&x.c+j,(float*)&y.c+j,4);}
   diff+=!eq;nan+=nn;rt+=x.t.rt!=y.t.rt||x.t.shadow_ray!=y.t.shadow_ray;cmp+=x.t.cmp!=y.t.cmp||x.t.compare!=y.t.compare;rays+=x.t.shadow_ray;sky[0]+=x.t.sky;sky[1]+=y.t.sky;}
  printf("%s{\"n\":%d,\"diff\":%ld,\"rt_trace\":%ld,\"compare_trace\":%ld,\"nan\":%ld,\"rays\":%ld,\"edge\":%ld,\"window_sky\":[%ld,%ld]}",sc?",":"",N,diff,rt,cmp,nan,rays,edge,sky[0],sky[1]);}
 puts("]");}
