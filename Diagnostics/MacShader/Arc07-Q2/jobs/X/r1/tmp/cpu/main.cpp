// F forward vs X2 single-pass deferred on one submitted triangle list. CPU only.
// usage: x2cpu in.bin out.bin [rt=1]
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <atomic>
#include "shim.h"
using metal::site;
#include INC
using namespace metal; typedef long long ll;
struct Tri{int xy[3][2];float w[3];float p[3][3];float n[3][3];float paint[3][4];int kind;}; // kind 1 facade, 0 other opaque
struct Head{int magic,W,H,T,cx,cy,fw,fh;float eye[4],origin[4],sun[4],right[3],up[3],look[3];};
static Head h; static std::vector<Tri> T; static Globals g; static X2View view;
static Image noiseI,heightI,skyI,twI; static raytracing::Scene scene; static std::vector<float4> surf,blocks,veh;
static _mslBufferSizes sizes;
#define RES texture2d<float,access::sample>{&noiseI},sampler{},texture2d<float,access::sample>{&heightI},texture2d<float,access::sample>{&twI},depth2d<float,access::sample>{},sampler{},texture2d<float,access::sample>{&skyI},depth2d<float,access::sample>{},veh.data(),nullptr,&scene,surf.data(),nullptr,texture2d<float,access::sample>{&skyI},blocks.data(),depth2d<float,access::sample>{},sizes

static ll crs(ll ax,ll ay,ll bx,ll by){return ax*by-ay*bx;}
static float3 bary(const Tri&t,int x,int y,ll*e=nullptr,ll*A=nullptr){ // X1's snapped edge form
  ll px=x*256+128,py=y*256+128,E[3];ll ar=crs(t.xy[1][0]-t.xy[0][0],t.xy[1][1]-t.xy[0][1],t.xy[2][0]-t.xy[0][0],t.xy[2][1]-t.xy[0][1]);
  for(int i=0;i<3;i++){int j=(i+1)%3;E[i]=crs(t.xy[j][0]-t.xy[i][0],t.xy[j][1]-t.xy[i][1],px-t.xy[i][0],py-t.xy[i][1]);}
  if(e)for(int i=0;i<3;i++)e[i]=E[i];if(A)*A=ar;
  return mkfloat3(float(double(E[1])/ar),float(double(E[2])/ar),float(double(E[0])/ar));}
static bool covered(const Tri&t,int x,int y,float3&bc){ll e[3],A;bc=bary(t,x,y,e,&A);if(!A)return false;ll s=A>0?1:-1;
  for(int i=0;i<3;i++){int j=(i+1)%3;ll dx=(t.xy[j][0]-t.xy[i][0])*s,dy=(t.xy[j][1]-t.xy[i][1])*s,v=e[i]*s;if(!(v>0||(v==0&&(dy<0||(dy==0&&dx>0)))))return false;}return true;}
template<int K> static void lerp3(const Tri&t,float3 bc,const float(&a)[3][K],float*o){float q[3];for(int i=0;i<3;i++)q[i]=bc[i]/t.w[i];float d=q[0]+q[1]+q[2];
  for(int k=0;k<K;k++)o[k]=((q[0]*a[0][k]+q[1]*a[1][k])+q[2]*a[2][k])/d;}
struct Lane{facade_fsInput v;float4 pos;};
static Lane lane(const Tri&t,float3 bc,int x,int y,float z){float p[3],l[3],n[3],c[4],rel[3][3];for(int i=0;i<3;i++)for(int k=0;k<3;k++)rel[i][k]=t.p[i][k]-h.eye[k];
  lerp3(t,bc,t.p,p);lerp3(t,bc,rel,l);lerp3(t,bc,t.n,n);lerp3(t,bc,t.paint,c);
  return {{mkfloat3(p[0],p[1],p[2]),mkfloat3(n[0],n[1],n[2]),mkfloat4(c[0],c[1],c[2],c[3]),mkfloat3(l[0],l[1],l[2]),0.f,mkfloat2(0.f)},mkfloat4(x+h.cx+.5f,y+h.cy+.5f,z,1.f)};}
static void open(const Tri&t,const Lane&a,int x,int y){float rel[3][3],ax[3],ay[3];for(int i=0;i<3;i++)for(int k=0;k<3;k++)rel[i][k]=t.p[i][k]-h.eye[k];
  lerp3(t,bary(t,x^1,y),rel,ax);lerp3(t,bary(t,x,y^1),rel,ay);float3 l=a.v.local;
  quad.value=l;quad.dx=(mkfloat3(ax[0],ax[1],ax[2])-l)*((x&1)?-1.f:1.f);quad.dy=(mkfloat3(ay[0],ay[1],ay[2])-l)*((y&1)?-1.f:1.f);quad.open=true;}
static uint32_t srgb8(float4 c){uint32_t r=0xff000000u;for(int i=0;i<3;i++){double v=std::min(1.f,std::max(0.f,c[i]));v=v<=.0031308?v*12.92:1.055*pow(v,1/2.4)-.055;r|=uint32_t(lrint(v*255))<<(8*i);}return r;}
template<class F>static Count par(int n,F f){std::atomic<int> k{0};std::vector<std::thread> th;std::vector<Count> c(8);for(int i=0;i<8;i++)th.emplace_back([&,i]{count={};for(int y;(y=k++)<n;)f(y);c[i]=count;});Count s{};for(int i=0;i<8;i++){th[i].join();s.tex+=c[i].tex;s.ray+=c[i].ray;s.imp+=c[i].imp;for(int k=0;k<4;k++)s.at[k]+=c[i].at[k];}return s;}
// attachment formats, as the fixed-function store would round them
static float half(float x){return float(__fp16(x));} static float sn16(float x){return float(lrintf(clamp(x,-1.f,1.f)*32767.f))/32767.f;}
static X2G24 store(X2G24 q){for(int i=0;i<4;i++)q.tint[i]=half(q.tint[i]);q.n.x=sn16(q.n.x);q.n.y=sn16(q.n.y);return q;}

int main(int c,char**v){
  FILE*f=fopen(v[1],"rb");if(!f||fread(&h,sizeof h,1,f)!=1||h.magic!=0x58324732)return 2;T.resize(h.T);if(fread(T.data(),sizeof(Tri),h.T,f)!=(size_t)h.T)return 2;fclose(f);
  bool rt=c<4||atoi(v[3]);int W=h.W,H=h.H,N=W*H;
  memset(&g,0,sizeof g);auto f4=[](float*a){return mkfloat4(a[0],a[1],a[2],a[3]);};
  g.eye=f4(h.eye);g.origin=f4(h.origin);g.sun=f4(h.sun);g.size=mkfloat4(h.fw,h.fh,0,0);int mode=atoi(v[3]);g.optics=mkfloat4(mode==1?1.f:mode==0?0.f:-1.f,1,0,0);g.flap.w=1; // quad: no landing gear ground path
  for(int i=0;i<4;i++)g.vp[i][i]=g.inv[i][i]=g.body[i][i]=g.light[i][i]=g.district[i][i]=1;g.light[0]=mkfloat4(.05f,0,0,0);g.light[1]=mkfloat4(0,.05f,0,0);g.light[2]=mkfloat4(0,0,1e-4f,0);
  g.pavement.inner[0]=mkfloat4(1160,6200,47,1620);g.pavement.inner[1]=mkfloat4(116,17,174,1640);g.pavement.inner[2]=mkfloat4(1190,370,0,0);g.parallel_field=mkfloat4(300,1538,780,32);g.leaf_center=mkfloat4(0,0,0,0);
  // move the eye-relative frame next to the aircraft so its shadow cone meets the walls
  if(c>4){float3 a=mkfloat3(h.eye[0],h.eye[1],h.eye[2]);int j=h.T/2;for(int k=0;k<3;k++)a[k]=(T[j].p[0][k]+T[j].p[1][k]+T[j].p[2][k])/3;for(auto&t:T)for(int i=0;i<3;i++)for(int k=0;k<3;k++)t.p[i][k]-=a[k];for(int k=0;k<3;k++){h.eye[k]-=a[k];g.eye[k]-=a[k];h.origin[k]+=a[k];g.origin[k]+=a[k];}}
  view.right=mkfloat4(h.right[0],h.right[1],h.right[2],0);view.up=mkfloat4(h.up[0],h.up[1],h.up[2],0);view.look=mkfloat4(h.look[0],h.look[1],h.look[2],0);
  uint seed=7;auto rnd=[&]{seed=seed*1664525u+1013904223u;return float(seed>>8)/16777216.f;};
  auto img=[&](Image&i,int w,int hh,auto fn){i.w=w;i.h=hh;i.px.resize(w*hh);for(int y=0;y<hh;y++)for(int x=0;x<w;x++)i.px[y*w+x]=fn(x,y);};
  img(noiseI,256,256,[&](int,int){return mkfloat4(rnd(),rnd(),0,1);});img(heightI,512,512,[&](int x,int y){return mkfloat4(6+4*sinf(x*.7f)*cosf(y*.9f),0,0,0);});
  img(skyI,64,64,[&](int,int){return mkfloat4(rnd()*.1f,rnd()*.1f,rnd()*.1f,1);});img(twI,16,16,[&](int,int){return mkfloat4(0,0,0,0);});
  blocks.assign(768*768+16384+8,mkfloat4(0,0,16777215.f,0));g.canopy_origin.x=16384.f+768*768;veh.assign(4096,mkfloat4(0));sizes={uint(768*768*16),uint(h.T*16+16),4096*16};
  float3 O=g.origin.xyz;for(auto&t:T){float3 p[3];for(int i=0;i<3;i++)p[i]=mkfloat3(t.p[i][0],t.p[i][1],t.p[i][2])+O;scene.t.push_back({p[0],p[1],p[2]});
    float3 m=cross(p[1]-p[0],p[2]-p[0]);float s=fabsf(m.x)+fabsf(m.y)+fabsf(m.z);m=s>0?m/s:mkfloat3(0,1,0);float2 q=m.xy;if(m.z<0)q=mkfloat2(copysignf(1-fabsf(m.y),m.x),copysignf(1-fabsf(m.x),m.y));
    surf.push_back(mkfloat4(t.paint[0][0],t.paint[0][1],t.paint[0][2],float(uint(lrintf((q.x+1)*127.5f))|uint(lrintf((q.y+1)*127.5f))<<8|uint(lrintf(t.paint[0][3])+2)<<16)));}
  scene.build();
  // ---- visibility: reverse Z, >=, submission order (exactly what the depth unit keeps)
  std::vector<float> z(N,0),zF(N,0);std::vector<int> own(N,-1),ownF(N,-1);std::vector<unsigned char> sten(N,0),order(N,0);
  ll frags=0,passes=0,passesF=0,quadsAll=0;
  for(int k=0;k<h.T;k++){const Tri&t=T[k];int lo[2],hi[2];for(int j=0;j<2;j++){int a=std::min({t.xy[0][j],t.xy[1][j],t.xy[2][j]}),b=std::max({t.xy[0][j],t.xy[1][j],t.xy[2][j]});lo[j]=std::max(0,(a-128+255)>>8);hi[j]=std::min((j?H:W)-1,(b-128)>>8);}
    if(lo[0]>hi[0]||lo[1]>hi[1])continue;std::vector<int> qs;
    for(int y=lo[1];y<=hi[1];y++)for(int x=lo[0];x<=hi[0];x++){float3 b;if(!covered(t,x,y,b))continue;frags++;qs.push_back((y>>1)*65536+(x>>1));float d=(b.x*(.55f/t.w[0])+b.y*(.55f/t.w[1]))+b.z*(.55f/t.w[2]);int i=y*W+x;
      if(d>zF[i]){zF[i]=d;ownF[i]=k;}if(d>=z[i]){if(t.kind)order[i]=1;z[i]=d;own[i]=k;sten[i]=t.kind;passes++;passesF+=t.kind;}}
    std::sort(qs.begin(),qs.end());quadsAll+=std::unique(qs.begin(),qs.end())-qs.begin();}
  ll under=0,strict=0;for(int i=0;i<N;i++){under+=order[i]&&!sten[i];strict+=ownF[i]!=own[i];}
  ll vis=0,fquads=0,squads=0;for(int i=0;i<N;i++)vis+=own[i]>=0&&sten[i];
  for(int y=0;y<H;y+=2)for(int x=0;x<W;x+=2){int s[4],n=0;for(int j=0;j<4;j++){int xx=x+(j&1),yy=y+(j>>1);if(xx<W&&yy<H&&own[yy*W+xx]>=0&&sten[yy*W+xx])s[n++]=own[yy*W+xx];}std::sort(s,s+n);fquads+=std::unique(s,s+n)-s;squads+=n>0;}
  // ---- F forward: every surviving facade pixel through f1_landscape with live derivatives
  auto pixel=[&](int i,auto fn){int k=own[i];if(k<0||!sten[i])return;const Tri&t=T[k];Lane a=lane(t,bary(t,i%W,i/W),i%W,i/W,z[i]);open(t,a,i%W,i/W);fn(a,t);quad.open=false;};
  std::vector<uint32_t> F(N,0xff000000u);std::vector<float4> Fl(N,mkfloat4(0));
  Count cf=par(H,[&](int y){for(int x=0;x<W;x++)pixel(y*W+x,[&](Lane&a,const Tri&){Surface s=x2_surface(a.v,a.pos);float4 r=f1_landscape(s,g,RES);Fl[y*W+x]=r;F[y*W+x]=srgb8(r);});});
  // ---- X2 raster stage writes only G-buffer bytes; the screen stage sees only G-buffer + stencil
  std::vector<X2G60> A(N);std::vector<X2G24> B(N);std::vector<X2G24> Bf(N); // Bf = 24 layout before format rounding
  par(H,[&](int y){for(int x=0;x<W;x++)pixel(y*W+x,[&](Lane&a,const Tri&){auto q=x2_store60(a.v,g);A[y*W+x]={q.a,q.b,q.c,q.d};auto r=x2_store24(a.v,g,view);Bf[y*W+x]={r.t,r.raw,r.tint,r.n};B[y*W+x]=store(Bf[y*W+x]);});});
  auto screen=[&](auto fn,std::vector<uint32_t>&o,std::vector<float4>&l){return par(H,[&](int y){for(int x=0;x<W;x++){int i=y*W+x;if(sten[i]!=1)continue;X2Screen s{mkfloat4(x+h.cx+.5f,y+h.cy+.5f,0,1)};l[i]=fn(i,s);o[i]=srgb8(l[i]);}});};
  FILE*out=fopen(v[2],"wb");auto put=[&](const void*p,size_t n){fwrite(p,1,n,out);};put(F.data(),N*4);
  printf("{\n\"W\":%d,\"H\":%d,\"triangles\":%d,\"coverage_fragments\":%lld,\"sequential_depth_passes\":%lld,\"sequential_facade_passes\":%lld,\"visible_facade_pixels\":%lld,\"coverage_quads\":%lld,\"visible_facade_quads\":%lld,\"screen_quads\":%lld,\n\"facade_shaded_then_covered\":%lld,\"owner_changes_if_strict_greater\":%lld,\n",W,H,h.T,frags,passes,passesF,vis,quadsAll,fquads,squads,under,strict);
  printf("\"forward\":{\"texture_reads\":%ld,\"ray_queries\":%ld},\n",cf.tex,cf.ray);
  auto test=[&](const char*name,auto fn,bool last=false){std::vector<uint32_t> o(N,0xff000000u);std::vector<float4> l(N,mkfloat4(0));Count q=screen(fn,o,l);ll d1=0,d2=0,bits=0;int mx=0;for(int i=0;i<N;i++){int m=0;for(int j=0;j<4;j++)m=std::max(m,abs(int(o[i]>>(8*j)&255)-int(F[i]>>(8*j)&255)));mx=std::max(mx,m);d1+=m>0;d2+=m>1;if(sten[i]==1)bits+=memcmp(&l[i],&Fl[i],16)!=0;}
    printf("\"%s\":{\"diff_pixels\":%lld,\"diff_over_1\":%lld,\"max_diff\":%d,\"float_bits_differ\":%lld,\"texture_reads\":%ld,\"ray_queries\":%ld}%s\n",name,d1,d2,mx,bits,q.tex,q.ray,last?"\n}":",");put(o.data(),N*4);};
  auto r24=[&](X2G24 q,X2Screen s){return x2_resolve24(s,q,view,g,RES).member_50;};
  auto r60=[&](X2G60 q,X2Screen s){return x2_resolve60(s,q,g,RES).member_50;};
  {std::vector<uint32_t> o(N,0);std::vector<float4> l(N,mkfloat4(0));Count q=screen([&](int i,X2Screen s){return r60(A[i],s);},o,l);
 std::string e=std::string(v[2])+".f32";FILE*k=fopen(e.c_str(),"wb");fwrite(Fl.data(),16,N,k);fwrite(l.data(),16,N,k);fwrite(sten.data(),1,N,k);fclose(k);
 fprintf(stderr,"{\"sites\":[%ld,%ld,%ld,%ld],\"implicit\":%ld,\"tex\":%ld,\"ray\":%ld}",q.at[0],q.at[1],q.at[2],q.at[3],q.imp,q.tex,q.ray);}return 0;
  test("G48_p_from_local",[&](int i,X2Screen s){auto q=A[i];q.a.xyz=q.b.xyz+g.eye.xyz;return r60(q,s);});
  test("G24",[&](int i,X2Screen s){return r24(B[i],s);});
  // one lossy field at a time, everything else exact
  test("loss_position",[&](int i,X2Screen s){auto q=A[i];float2 ndc=((s.pos.xy/g.size.xy)*mkfloat2(2.f,-2.f))+mkfloat2(-1.f,1.f);float3 l=((view.look.xyz+view.right.xyz*ndc.x)+view.up.xyz*ndc.y)*B[i].t;q.b.xyz=l;q.a.xyz=l+g.eye.xyz;return r60(q,s);});
  test("loss_normal",[&](int i,X2Screen s){auto q=A[i];q.c.xyz=x2_unfold(B[i].n);return r60(q,s);});
  test("loss_tint",[&](int i,X2Screen s){auto q=A[i];q.c.w=B[i].tint.x;q.d=B[i].tint.yz;return r60(q,s);});
  test("loss_footprint",[&](int i,X2Screen s){auto q=A[i];q.a.w=B[i].tint.w;return r60(q,s);});
  // deliberate mistakes that must be caught
  test("bad_rint_material",[&](int i,X2Screen s){auto q=A[i];q.b.w=metal::rint(q.b.w);return r60(q,s);});
  test("bad_half_material",[&](int i,X2Screen s){auto q=A[i];q.b.w=half(q.b.w);return r60(q,s);});
  test("bad_half_position",[&](int i,X2Screen s){auto q=A[i];for(int k=0;k<3;k++){q.a[k]=half(q.a[k]);q.b[k]=half(q.b[k]);}return r60(q,s);});
  test("bad_screen_derivative",[&](int i,X2Screen s){auto q=A[i];int x=i%W,y=i/W;auto at=[&](int xx,int yy){return A[std::min(yy,H-1)*W+std::min(xx,W-1)].b.xyz;};q.a.w=max(.01f,length(abs(at(x^1,y)-q.b.xyz)+abs(at(x,y^1)-q.b.xyz)));return r60(q,s);},true);
  put(own.data(),N*4);put(sten.data(),N);put(z.data(),N*4);std::vector<float> raw(N,0);for(int i=0;i<N;i++)if(sten[i]==1)raw[i]=A[i].b.w;put(raw.data(),N*4);fclose(out);}
