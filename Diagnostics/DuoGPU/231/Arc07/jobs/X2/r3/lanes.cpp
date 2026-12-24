// Lane and SIMD-group counts for a fixture in main.rs's vertex format. CPU model, not hardware counters.
// Tile 32x32, 8 quads per SIMD group. Forward packs visible quads of a tile in submission order.
// A group's cost is the number of dear shading classes it holds: 1 brick, 2 wood (each runs in turn), base and metal free.
#include <cstdio>
#include <vector>
#include <map>
#include <cmath>
#include <algorithm>
typedef long long ll;const int W=128,H=96;std::vector<float> V;struct T{ll x[3],y[3],A;float w[3];};
T tri(int k){T t;for(int i=0;i<3;i++){float*q=&V[(k*3+i)*11];t.w[i]=q[3];t.x[i]=llrint((double(q[0])/q[3]+1)*.5*W*256);t.y[i]=llrint((1-double(q[1])/q[3])*.5*H*256);}t.A=(t.x[1]-t.x[0])*(t.y[2]-t.y[0])-(t.y[1]-t.y[0])*(t.x[2]-t.x[0]);return t;}
bool at(const T&t,int x,int y,double*b){ll X=x*256+128,Y=y*256+128;bool in=t.A!=0;int s=t.A>0?1:-1;for(int i=0;i<3;i++){int j=(i+1)%3;ll dx=t.x[j]-t.x[i],dy=t.y[j]-t.y[i],e=dx*(Y-t.y[i])-dy*(X-t.x[i]);b[(i+2)%3]=double(e)/t.A;e*=s;dx*=s;dy*=s;in&=e>0||(e==0&&(dy<0||(dy==0&&dx>0)));}return in;}
int cls(float w){float r=rintf(w);if(r==43||r==44)return 2;return r>=38&&r<=45?1:0;}
int main(int c,char**v){FILE*f=fopen(v[1],"rb");fseek(f,0,2);long n=ftell(f);rewind(f);V.resize(n/4);if(fread(V.data(),1,n,f)!=(size_t)n)return 1;int N=n/132-2;
 std::vector<int> o(W*H,-1);std::vector<float> z(W*H,0);ll frag=0,passes=0;
 for(int k=0;k<N;k++){T t=tri(k);ll lx=std::max(0ll,(*std::min_element(t.x,t.x+3)>>8)-1),hx=std::min<ll>(W-1,(*std::max_element(t.x,t.x+3)>>8)+1),ly=std::max(0ll,(*std::min_element(t.y,t.y+3)>>8)-1),hy=std::min<ll>(H-1,(*std::max_element(t.y,t.y+3)>>8)+1);
  for(int y=ly;y<=hy;y++)for(int x=lx;x<=hx;x++){double b[3];if(!at(t,x,y,b))continue;frag++;float d=(float(b[0])*(.55f/t.w[0])+float(b[1])*(.55f/t.w[1]))+float(b[2])*(.55f/t.w[2]);if(d>=z[y*W+x]){z[y*W+x]=d;o[y*W+x]=k;passes++;}}}
 ll px=0,fl=0,rl=0,fd=0,rd=0,fg=0,rg=0,fgd=0,rgd=0;
 for(int ty=0;ty<H;ty+=32)for(int tx=0;tx<W;tx+=32){std::vector<std::pair<int,int>> F;std::vector<std::vector<int>> R;
  for(int m=0;m<256;m++){int qx=0,qy=0;for(int b=0;b<4;b++){qx|=(m>>(2*b)&1)<<b;qy|=(m>>(2*b+1)&1)<<b;}std::map<int,int> s;std::vector<int> kinds;for(int j=0;j<4;j++){int k=o[(ty+qy*2+(j>>1))*W+tx+qx*2+(j&1)];if(k>=0){px++;s[k]++;kinds.push_back(cls(V[k*33+10]));}}
   for(auto&e:s){F.push_back({e.first,m});int a=cls(V[e.first*33+10]);fl+=4;fd+=a?4:0;}if(kinds.size()){R.push_back(kinds);rl+=4;for(int a:kinds)rd+=a>0;}}
  std::sort(F.begin(),F.end());auto cost=[](std::vector<int> k){std::sort(k.begin(),k.end());k.erase(std::unique(k.begin(),k.end()),k.end());int s=0;for(int a:k)s+=a>0;return s;};
  for(size_t i=0;i<F.size();i+=8){std::vector<int> k;for(size_t j=i;j<std::min(F.size(),i+8);j++)k.push_back(cls(V[F[j].first*33+10]));fg++;fgd+=cost(k);}
  for(size_t i=0;i<R.size();i+=8){std::vector<int> k;for(size_t j=i;j<std::min(R.size(),i+8);j++)k.insert(k.end(),R[j].begin(),R[j].end());rg++;rgd+=cost(k);}}
 printf("{\"triangles\":%d,\"fragments\":%lld,\"depth_passes_in_order\":%lld,\"visible_px\":%lld,\"f_lanes\":%lld,\"x_lanes\":%lld,\"f_dear_lanes\":%lld,\"x_dear_px\":%lld,\"f_groups\":%lld,\"x_groups\":%lld,\"f_dear_groups\":%lld,\"x_dear_groups\":%lld}\n",N,frag,passes,px,fl,rl,fd,rd,fg,rg,fgd,rgd);}
