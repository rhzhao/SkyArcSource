// Independent CPU reader for the eight packaged district streams. No renderer calls.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <zlib.h>
using namespace std;
using P=array<float,3>;
using Color=array<float,4>;
using Tri=array<P,3>;
using Byte=unsigned char;
static_assert(sizeof(Tri)==36 && sizeof(Color)==16);
void check(bool b,const char* why){if(!b) throw runtime_error(why);}
#include <fstream>
#include <vector>
struct Packet{
 vector<Byte> bytes;
 size_t pos=0;
 explicit Packet(string file){
  ifstream f(file,ios::binary|ios::ate);check(f.good(),"open");
  auto length=f.tellg();check(length>0 && length<128*1024*1024,"compressed size");
  vector<Byte> src((size_t)length);f.seekg(0);f.read((char*)src.data(),src.size());check(f.good(),"read");
  uLongf count=src.size()*4;
  for(;;){
   check(count<=512*1024*1024,"raw size");bytes.resize(count);
   int rc=uncompress(bytes.data(),&count,src.data(),src.size());
   if(rc==Z_OK){bytes.resize(count);break;}check(rc==Z_BUF_ERROR,"zlib");count=2*bytes.size();
  }
 }
 template<typename T>T get(){check(pos+sizeof(T)<=bytes.size(),"short record");T x;memcpy(&x,bytes.data()+pos,sizeof x);pos+=sizeof x;return x;}
 void skip(size_t stride){size_t n=get<uint32_t>();check(n<=(bytes.size()-pos)/stride,"array overrun");pos+=n*stride;}
};
using U=uint64_t;
constexpr U seed=0xcbf29ce484222325ULL;
U fnv(const void* data,size_t n,U h=seed){auto b=(const Byte*)data;for(size_t i=0;i<n;i++) h=(h^b[i])*0x100000001b3ULL;return h;}
template<typename T>U digest(const T &x){
 U h=fnv(&x,sizeof x)^0x9e3779b97f4a7c15ULL;
 h=(h^(h>>30))*0xbf58476d1ce4e5b9ULL;
 h=(h^(h>>27))*0x94d049bb133111ebULL;
 return h^(h>>31);
}
struct Bucket{
 int64_t n=0;
 U m=0;
 void add(U x,int times=1){n+=times;m+=x*times;}
};
struct Site{
 Bucket geometry[4],tier[5][4],surface[5],paint;
};
Site base,subtract,nearby,faraway,paintChange;
P offsets[3]={{0,0,0},{60,0,25},{400,0,-300}};
P lo{1813.93f,20.67f,-2637.82f},hi{1831.32f,42.63f,-2628.77f};
int where(const Tri& t){
 P p{};
 for(auto u:t)for(int k=0;k<3;++k)p[k]+=u[k]/3.0f;
 for(int j=0;j<3;j++){
  bool ok=true;
  for(int k=0;k<3;k++)ok&=p[k]>=lo[k]+offsets[j][k]-2.5f&&p[k]<=hi[k]+offsets[j][k]+2.5f;
  if(ok)return j;
 }
 return 3;
}
float sq(Byte b){float x=b/255.f;return x*x;}
P cross(const Tri &t){
 P a,b;
 for(int i=0;i<3;i++){a[i]=t[1][i]-t[0][i];b[i]=t[2][i]-t[0][i];}
 return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
}
U surface(P v,Color c){
 float d=abs(v[0])+abs(v[1])+abs(v[2]);
 for(float& x:v)x/=d;
 float x=v[0],y=v[1];
 if(v[2]<0.f){x=copysignf(1.f-abs(v[1]),v[0]);y=copysignf(1.f-abs(v[0]),v[1]);}
 unsigned a=lroundf((x+1.f)*127.5f),b=lroundf((y+1.f)*127.5f);
 check(a<256&&b<256&&c[3]<=253,"octahedron");
 c[3]=float(a|(b<<8)|((unsigned(c[3])+2)<<16));
 for(int i=0;i<3;i++)c[i]=(c[i]+c[i]+c[i])/3.f;
 return digest(c);
}
void triangle(Site& s,Tri t,int detail,int k,const Color& color,bool paint,int site){
 if(site>0)for(P& p:t)for(int j=0;j<3;j++)p[j]+=offsets[site][j];
 int w=where(t);
 if(site>=0)check(w==site,"centroid escaped");
 auto sig=digest(t);s.geometry[w].add(sig);
 if((k>=24&&k<=28)||k==31||k==51||k==52||k==47||k==46)return;
 P v=cross(t);
 if(!(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]>1e-10f))return;
 const int classes[]={0,3,2,1};
 int tier=classes[detail];
 if(tier>=2&&!(tier==2&&(k==6||k==35||k==39||k==43||k==44)))tier++;
 s.tier[tier][w].add(sig);
 U sig2=surface(v,color);s.surface[tier].add(sig2);
 if(paint){paintChange.surface[tier].add(sig2,-1);paintChange.surface[tier].add(surface(v,{1,0,1,0}));}
}
int main(int argc,char**argv){
 try{
 check(argc==9,"eight paths required");
 U h=seed;int key=0,other=0,early=0,pkts=0,paintedVertices=0;
 for(int l=1;l<=8;l++){
  Packet r(argv[l]);
  check(r.get<array<char,8>>()==array<char,8>{'K','O','V','I','K','0','0','5'},"magic");
  auto n=r.get<uint32_t>(),nv=r.get<uint32_t>(),ni=r.get<uint32_t>();
  size_t vertices=0,indices=0;
  for(size_t j=0;j<n;j++){
   auto start=r.pos;
   auto hdr=r.get<array<Byte,6>>();
   auto [m,detail,k,red,green,blue]=hdr;
   check((m==3||m==4)&&detail<4,"face");
   P p[4];for(int q=0;q<m;q++){p[q]=r.get<P>();for(float x:p[q])check(isfinite(x),"nonfinite");}
   vertices+=m;indices+=(m-2)*3;
   bool ribbon=k>=24&&k<=27;
   P attr{};if(ribbon)attr=r.get<P>();
   Color c={sq(red),sq(green),sq(blue),float(k)};
   bool target=l==6&&j>=465473&&j<=467098;
   bool hit=k==0&&red==174&&green==128&&blue==106;
   if(hit){
    check(l==6,"shared colour outside packet 6");if(target)++key;else ++other;if(j<465473)++early;
    paintedVertices+=m;
    paintChange.paint.add(digest(c),-int(m));paintChange.paint.add(digest(Color{1,0,1,0}),m);
   }
   if(target){h=fnv(r.bytes.data()+start,r.pos-start,h);check(!ribbon,"district ribbon");}
   if(!ribbon)base.paint.add(digest(c),m);
   else for(int q=0;q<m;q++)base.paint.add(digest(Color{attr[q/2],(q==0||q==3?-.5f:.5f)*attr[2],attr[2],float(k)}));
   if(target)subtract.paint.add(digest(c),m);
   for(int u=1;u+1<m;u++){
    Tri t={p[0],p[u],p[u+1]};
    triangle(base,t,detail,k,c,hit,-1);
    if(target){triangle(subtract,t,detail,k,c,false,0);triangle(nearby,t,detail,k,c,false,1);triangle(faraway,t,detail,k,c,false,2);}
   }
  }
  check(vertices==nv&&indices==ni,"header counts");
  r.skip(48);r.skip(16);r.skip(36);check(r.pos==r.bytes.size(),"packet tail");pkts++;
 }
 check(pkts==8&&h==0x12290b54ac5ee058ULL&&key==448&&other==118169&&early==27999,"identity");
 check(subtract.geometry[0].n==3245&&subtract.tier[0][0].n==843&&subtract.tier[3][0].n==180&&subtract.tier[4][0].n==2222,"mobile tiers");
 fprintf(stderr,"8 packets verified, K06 1626 records, 3245 triangles, paint %d + %d records, %d vertices\n",key,other,paintedVertices);
 puts("source,kind,tier,region,n,m");
 auto emit=[](const char *what,const char*kind,int i,int j,Bucket b){
  printf("%s,%s,%d,%s,%lld,%016llx\n",what,kind,i,array<const char*,5>{"old","near","far","rest","all"}[j],(long long)b.n,(unsigned long long)b.m);
 };
 auto dump=[&](const char* label,const Site& s){
  for(int j=0;j<4;j++){
   emit(label,"district",-1,j,s.geometry[j]);
   for(int i=0;i<5;i++)emit(label,"class",i,j,s.tier[i][j]);
  }
  emit(label,"paint",-1,4,s.paint);
  for(int i=0;i<5;i++)emit(label,"surface",i,4,s.surface[i]);
 };
 dump("base",base);dump("old",subtract);dump("near",nearby);dump("far",faraway);dump("paintDelta",paintChange);
 }catch(exception& e){fprintf(stderr,"%s\n",e.what());return 1;}
}
