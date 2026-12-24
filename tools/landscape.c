// Build deterministic terrain, a tileable detail map and two lit cloud volumes.
// cc -O3 tools/landscape.c -o .build/bake -lm && .build/bake
#include <stdlib.h>
#include <stdio.h>
#include <stdint.h>
#include <math.h>
#define N 1025
#define K 512
#define MIN(a,b) fminf(a,b)
#define MAX(a,b) fmaxf(a,b)
static uint16_t height[N*N];
static unsigned char detail[K*K*4], sky[K*K*2], mask[(N-1)*(N-1)];
static float r[256*256];
static inline float sat(float x){return MAX(0,MIN(x,1));}
static inline float curve(float f){return f*f*(3-2*f);}
static inline float smooth(float a,float b,float x){return curve(sat((x-a)/(b-a)));}
static inline float lerp(float a,float b,float t){return a+(b-a)*t;}
static inline float hash(int x,int y){return r[((x&255)<<8)+(y&255)];}
static inline float noise2(float x,float y,int n){
 int a=(int)floorf(x),b=(int)floorf(y);
 float s=curve(x-a),t=curve(y-b);
 int c=(a+1)&n,d=(b+1)&n;a&=n;b&=n;
 return lerp(lerp(hash(a,b),hash(c,b),s),lerp(hash(a,d),hash(c,d),s),t);
}
static inline float f(float x,float y){return noise2(x,y,255)*2-1;}
static inline float fract(float x,float y,int oct){
 float v=0,w=0.57;
 for(int i=0;i<oct;i++){
   v+=w*f(x,y);float t=x*1.66-y*1.21;x=x*1.21+y*1.66;y=t;w*=0.5;
 }return v;
}
static float oval(float x,float y,float a,float b,float w,float h) {
 return hypotf((x-a)/w,(y-b)/h);
}
static float ground(float x,float z){
 float u=x+1.29*fract(x*.53+9,z*.55,5)+.15*fract(x*3,z*3,4);
 float v=z+.97*fract(z*.62,x*.48,5);
 float river=.85*sinf(v*.88)+.44*sinf(v*1.78+.6);
 float left=-u-2.10+river-2*smooth(4,10,v);
 float right=u-3.2-river*.95;
 float coast=MAX(MAX(left,right),MAX(-v-10.3,v-11.4));
 float land=smooth(-.45,4.05,coast);
 float amp=.13+1.08*smooth(-.12,2.25,coast);
 float base=MAX(-.225,MIN(.39,coast*.40));
 float a=(x+.45*fract(x,z,5))*.61,b=(z+.56*fract(z,x,4))*.61;
 float ridges=0,w=.66,weight=1;
 for(int i=0;i<8;i++){
   float n=(1-fabsf(f(a+21.6,b+9.7)));
   n*=.53+.47*n*weight;ridges+=w*n;weight=sat(n*2.1+.25);
   float t=a*1.74+b*1.1;b=b*1.74-a*1.1;a=t;w*=.515;
 }
 float mass=MAX(0,1-oval(u,v,-4.1,-1.5,3.4,3.1))*1.05+
            MAX(0,1-oval(u,v,-6.5,-4.6,3.2,5.1))*1.3+
            MAX(0,1-oval(u,v,5.8,-5.5,3,4))*1.53;
 float h=base+land*(.69+1.00*fract(x*.29,z*.23,6))+
         amp*(.89*ridges-.21+.41*fract(x*.9,z*.85,6)) + mass;
 h=h>.06?.06+(h-.06)*.74:h;
 // Thin subsidiary ridges and couloirs cut across the larger glacial forms.
 float crag=smooth(.55,1.18,h);
 if(crag>0){
   float ledge=x+.24*z+.11*fract(x*4,z*3,4);
   float cut=fabsf(fract(ledge*6.1,z*1.54,5));
   h+=crag*(.175*(.37-cut)+.112*fract(x*4.5,z*4.8,5));
 }
 // Offshore rocks, a small archipelago, then two flat, smoothly joined peninsulas.
 float small=MIN(oval(u,v,-.74,-3.35,.60,1.48),oval(u,v,.28,-6.45,.61,.77));
 small=MIN(small,oval(u,v,1.9,-7.24,.82,.38));
 small=MIN(small,oval(u,v,-.71,2.75,.65,1.42));
 h=MAX(h,.35*(1-small)+.17*fract(x*3,z*3,5));
 float port=oval(x,z,2.53,-3.0,1.60,2.42);
 float isle=MAX((fabsf(x-1.16f)-.25)*1.1,fabsf(z-6.2f)-1.75);
 h=MAX(h,MIN(.051,.54*(1.13-port)+fract(x*3,z*3,5)*.086));
 h=lerp(h,.022,smooth(.99,.78,port));
 h=MAX(h,.061-.35*MAX(0,isle)+.042*fract(x*3,z*3,4));
 h=lerp(h,.024,smooth(.24,0,isle));
 return MAX(-.25,MIN(h,3.81))*1000;
}
static void landscape(void){
 for(int j=0;j<N;j++)for(int i=0;i<N;i++){
   float h=ground((i-512)*.032f,(j-512)*.032f);
   height[j*N+i]=(uint16_t)lroundf((h+256)*16);
 }
 // Thermal erosion softens sharp single-vertex spires.
 static uint16_t alt[N*N];
 for(int k=0;k<2;k++){
   for(int j=1;j<N-1;j++)for(int i=1;i<N-1;i++){
     int u=j*N+i;
     float mean=(height[u-1]+height[u+1]+height[u-N]+height[u+N])*.25f;
     alt[u]=lerp(height[u],mean,.54f*smooth(70,260,height[u]/16.f-256));
   }
   for(int j=1;j<N-1;j++)for(int i=1;i<N-1;i++)height[j*N+i]=alt[j*N+i];
 }
 // Soft directional visibility for a low sun on the north-west horizon.
 for(int j=0;j<N-1;j++)for(int i=0;i<N-1;i++){
   int h=height[j*N+i];float shadow=0;
   for(int k=1;k<255;k+=k/15+1){
     int x=i-(int)(k*.36f+.5);if(x<0||j<k)break;
     float dh=(height[(j-k)*N+x]-h)/16.f;
     shadow=MAX(shadow,smooth(-6-k*1.6,10+k*1.5,dh-k*6.4));
   }
   mask[j*(N-1)+i]=255*shadow;
 }
}
static void tiled(void){
 for(int j=0;j<K;j++)for(int i=0;i<K;i++){
   float a=(float)i/K,b=(float)j/K,w=.54,s=0,ridge=0;
   for(int m=8;m<=512;m*=2){
    float k=noise2(a*m,b*m,m-1);
    s+=w*k;ridge+=w*fabsf(2*k-1);w*=.52;
   }
   int q=4*(j*K+i);detail[q]=255*sat(s);detail[q+1]=255*sat(ridge);
   detail[q+2]=255*noise2(a*128,b*128,127);
   detail[q+3]=255*noise2(a*512,b*512,511);
 }
}
static float n3(float x,float y,float z){
 int k=(int)floorf(z);
 return lerp(f(x+k*33,y+k*67),f(x+(k+1)*33,y+(k+1)*67),curve(z-k));
}
static float billows(float x,float y,float z,int m){
 float b=-5;
 const float spheres[][4]={{0,.09,0,.47},{-.35,.03,.09,.35},{.32,.02,-.06,.32},
 {-.57,-.045,.0,.24},{.51,-.04,.1,.26},{.69,-.08,.0,.16},{-.73,-.10,-.02,.112},
 {.19,.26,0,.25},{-.15,-.03,.27,.27},{-.45,.14,-.14,.22}};
 for(int i=0;i<10;i++){
  float a=x-spheres[i][0],c=y-spheres[i][1]*(m==2?.36:1)-.12*hash(i,m),d=z-spheres[i][2];
  b=MAX(b,spheres[i][3]*(1+.17*hash(i+m,14)-.12)-sqrtf(a*a+c*c+d*d));
 }
 if(b<-.235)return 0;
 float n=0,w=.135;x=x*4.9+m*16;y*=5.1;z*=4.8;
 for(int i=0;i<6;i++){
    n+=w*(fabsf(n3(x,y,z))-.36);w*=.56;x*=2.13;y*=2.04;z*=2.07;
 }
 return sat((b+n)*16)*smooth(-.39,-.22,y/5.1/powf(2.04,6)+n*.37);
}
#define V 112
static float density[K*(K/2)*V],illum[K*(K/2)*V];
static void clouds(int m){
 int size=K*K/2;
 for(int k=0;k<V;k++)for(int y=0;y<K/2;y++)for(int x=0;x<K;x++){
   int i=k*size+y*K+x;
   density[i]=billows((x-256.f)/244.f,(y-105.f)/218.f,(k-56.f)/94.f,m);
 }
 // Light integration from above and to the right, then front-to-back extinction.
 for(int k=V-1;k>=0;k--)for(int y=K/2-1;y>=0;y--)for(int x=K-1;x>=0;x--){
    int i=k*size+y*K+x;
    illum[i]=(k>=V-1||x>=K-3||y>=K/2-3?0:illum[i+size+2*K+3])+.16*density[i];
 }
 for(int y=0;y<K/2;y++)for(int x=0;x<K;x++){
   float t=1,L=0;
   for(int k=0;k<V&&t>.004;k++){
     int i=k*size+y*K+x;
     float d=density[i]; if(!d)continue;
     float a=1-expf(-.175*d);
     float light=.62*expf(-illum[i]*.76)+.19*expf(-illum[i]*.12)+.31*y/256.f;
     L+=a*t*light;t*=1-a;
   }
   int p=(m*size+y*K+x)*2;
   sky[p]=255*sat(L/MAX(1-t,.0001));sky[p+1]=255*sat(1-t);
 }
}
// Packed 3D density and optical depth to the sky. Integrate extinction along
// the live view ray in the fragment shader, in addition to this sky visibility.
#define WX 128
#define WY 64
#define WZ 64
static unsigned char field[WX*WY*WZ*2];
static void volume(void){
 for(int k=0;k<WZ;k++)for(int i=0;i<WX;i++){
   float optical=0;
   for(int j=WY-1;j>=0;j--){
     int q=2*(i+WX*(j+k*WY));
     float d=billows((i-63.5)/60.,(j-24.)/49.,(k-31.5)/49.,1);
     field[q]=lroundf(255*sat(d));field[q+1]=lroundf(255*expf(-optical*.19));
     optical+=d;
   }
 }
}
static void writefile(char *name,void *data,int len){
 FILE *fp=fopen(name,"wb");if(!fp){perror(name);exit(1);}
 fwrite(data,1,len,fp);fclose(fp);
}
int main(void){
 uint32_t seed=1023;
 for(int i=0;i<65536;i++){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;r[i]=(seed>>8)/16777216.f;}
 landscape();tiled();volume();
 writefile("assets/billows.bin",field,sizeof(field));
 writefile("assets/terrain.bin",height,sizeof(height));
 writefile("assets/shadow.bin",mask,sizeof(mask));
 writefile("assets/noise.bin",detail,sizeof(detail));
 for(int i=0;i<2;i++)clouds(i);
 writefile("assets/clouds.bin",sky,sizeof(sky));
}
