// Offline RGB-independent geometric check. Input in absolute world coordinates, metres.
#include <algorithm>
#include <cmath>
#include <vector>
#include <array>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <cassert>
using namespace std;
struct V { double x,y,z;
 V operator+(V b) const{return {x+b.x,y+b.y,z+b.z};}
 V operator-(V b) const{return {x-b.x,y-b.y,z-b.z};}
 V operator*(double k) const{return {x*k,y*k,z*k};}
 double dot(V b)const{return x*b.x+y*b.y+z*b.z;}
 V cross(V b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
 double at(int i)const{return i==0?x:i==1?y:z;}
 V inv()const {auto f=[](double a){return (a<0?-1.:1.)/max(abs(a),.000001);};return {f(x),f(y),f(z)};}
};
V mn(V a,V b){return {min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
V mx(V a,V b){return {max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
struct F {float pos[9],part,key,cl;V p(int i)const{return {pos[3*i],pos[3*i+1],pos[3*i+2]};}};
struct B {V lo={1e8,1e8,1e8},hi={-1e8,-1e8,-1e8};
 void grow(V a){lo=mn(lo,a);hi=mx(hi,a);}
 bool clip(V o,V ir,double &u,double &v)const{
  for(int i=0;i<3;i++){double a=(lo.at(i)-o.at(i))*ir.at(i),b=(hi.at(i)-o.at(i))*ir.at(i);u=max(u,min(a,b));v=min(v,max(a,b));}
  return v>=u;}
};
struct Node {B b;int l=-1,r=-1,k=-1,n=0;};
struct Hit {double dist;int id=-1;};
struct Acc {
 vector<F> fs;vector<Node> nodes;
 int make(int k,int m){
  int j=nodes.size();nodes.emplace_back();B b;
  for(int i=k;i<m;i++)for(int t=0;t<3;t++)b.grow(fs[i].p(t));
  nodes[j].b=b;
  if(m-k<10){nodes[j].k=k;nodes[j].n=m-k;return j;}
  auto d=b.hi-b.lo;int dim=d.x>d.y?0:1;if(d.z>d.at(dim))dim=2;
  int cut=(k+m)/2;
  nth_element(fs.begin()+k,fs.begin()+cut,fs.begin()+m,[dim](auto&f,auto&g){return f.pos[dim]+f.pos[3+dim]+f.pos[6+dim]<g.pos[dim]+g.pos[3+dim]+g.pos[6+dim];});
  int left=make(k,cut),right=make(cut,m);nodes[j].l=left; nodes[j].r=right;return j;
 }
 void add(const char *name,bool camera){
  ifstream f(name,ios::in|ios::binary);assert(f);F x;
  while(f.read((char*)&x,sizeof x)){
   if(!camera&&getenv("CLASS2")&&x.cl>2)continue;
   // Include all triangles in broad query region. Account for 1150 m rays.
   B box;for(int i=0;i<3;i++)box.grow(x.p(i));
   if(camera){
    if(box.lo.x>3100||box.hi.x<1400||box.lo.z>0||box.hi.z< -4700)continue;
    if(x.part==2||x.part==4||x.part==6||x.part>=10)continue;
   }else if(box.lo.x>3950||box.hi.x<800||box.lo.z>300||box.hi.z< -5000)continue;
   fs.push_back(x);
  }
 }
 void visit(Hit&h,int j,V o,V r,V ir,double bias)const{
  auto&n=nodes[j];double a=bias,b=h.dist;if(!n.b.clip(o,ir,a,b))return;
  if(n.l>=0){visit(h,n.l,o,r,ir,bias);visit(h,n.r,o,r,ir,bias);return;}
  for(int u=n.k;u<n.k+n.n;u++){
   auto&t=fs[u];V a=t.p(0),e=t.p(1)-a,f=t.p(2)-a;
   V l=r.cross(f),s=o-a;double denom=e.dot(l);if(abs(denom)<1e-12)continue;
   double inv=1/denom, tx=s.dot(l)*inv; if(tx<0||tx>1)continue;
   auto c=s.cross(e);double ty=r.dot(c)*inv;if(ty<0||ty+tx>1)continue;
   double z=f.dot(c)*inv;
   if(z>=bias&&z<h.dist){h={z,u};}
  }
 }
 Hit hit(V o,V r,double minD,double limit)const{Hit h{limit};visit(h,0,o,r,r.inv(),minD);return h;}
};
struct Row{float a,b,c,d;V v()const{return {a,b,c};}};
vector<Row> grid(const char*name){ifstream f(name,ios::binary);assert(f);vector<Row> rows;Row row;while(f.read((char*)&row,sizeof row))rows.push_back(row);return rows;}
Hit old(const vector<Row>&g,V o,V r){
 Hit h{1150};double x=(o.x+24576)/64,z=(o.z+24576)/64;
 int u=floor(x),v=floor(z),su=r.x<0?-1:1,sv=r.z<0?-1:1;
 double du=64/max(1e-6,abs(r.x)),dv=64/max(1e-6,abs(r.z)),nx=du*(su<0?x-u:1-x+u),nz=dv*(sv<0?z-v:1-z+v),t=0;
 if(o.y-.12>=g[u+768*v].d-8)return h;
 for(int hop=0;hop<27&&t<h.dist;hop++){
  const auto q=g[u+768*v];
  if(q.b>0&&o.y+r.y*t<q.c)for(int j=0;j<int(q.b);j++){
   int k=int(q.a)+3*j;Row shell=g[k],e=g[k+1];V a={shell.d,0,e.d},b={-e.d,0,shell.d};
   V p=o-shell.v(),v0={p.dot(a),p.y,p.dot(b)},rd={r.dot(a),r.y,r.dot(b)};
   double lo=-1e10,hi=1e10;B box{e.v()*(-1.),e.v()};
   if(box.clip(v0,rd.inv(),lo,hi)&&lo>.58&&lo<h.dist){h={lo,k}; if(lo<=966)return h;}
  }
  if(nx<nz){u+=su;t=nx;nx+=du;}else{v+=sv;t=nz;nz+=dv;}
 }
 return h;
}

int main(){
 Acc water,land;
 ifstream pipe("fallfaces.bin",ios::binary);F t;
 while(pipe.read((char*)&t,sizeof t)){
    if(t.part==7.)water.fs.push_back(t);else land.fs.push_back(t);
 }
 assert(!water.fs.empty()&&!land.fs.empty());water.make(0,water.fs.size());land.make(0,land.fs.size());
 ifstream r("fallrays.txt");
 int x,y;V p,d;
 printf("x,y,surface,front_m,land_m,water_m,height,wx,wz,water_tag,water_slope\n");
 while(r>>x>>y>>p.x>>p.y>>p.z>>d.x>>d.y>>d.z){
    auto a=water.hit(p,d,.55,1e6),b=land.hit(p,d,.55,1e6);
    auto h=min(a.dist,b.dist); assert(h<1e6);double scale=sqrt(d.dot(d));
    auto q=p+d*h;
    printf("%d,%d,%s,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.4f,%.3f\n",x,y,a.dist<b.dist?"water":"land",h*scale,b.id>=0?b.dist*scale:-1,a.id>=0?a.dist*scale:-1,q.y,q.x,q.z,a.id>=0?water.fs[a.id].key:-1,a.id>=0?water.fs[a.id].cl:-1);
 }
}
