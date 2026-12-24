// Same inputs as fix/driver.cpp (its source is included, not copied), but keeps every differing case and measures HDR values properly.
// usage: trace dusk cases set rows.jsonl ids|- tag...      ids: file of case numbers that are written even if equal
#define main fix_main
#include "../fix/driver.cpp"
#undef main
#include "extra.h"
#include <climits>
#include <set>
float g_probe[32];
static const unsigned UNSET=0x7fc0deadu;
static unsigned bits(float f){unsigned u;memcpy(&u,&f,4);return u;}
static void clear(){for(int j=0;j<32;j++)memcpy(&g_probe[j],&UNSET,4);}
static float tone(float c){float x=fmaxf(0.f,c*1.02f);return fminf(fmaxf((x*((2.51f*x)+.03f))/((x*((2.43f*x)+.59f))+.14f),0.f),1.f);}   // F's tonemap()
static float srgb(float v){return v<=.0031308f?12.92f*v:1.055f*powf(v,1.f/2.4f)-.055f;}
static long q8(float v){return lrintf(fminf(fmaxf(v,0.f),1.f)*255.f);}
static long ulps(float a,float b){int x,y;memcpy(&x,&a,4);memcpy(&y,&b,4);long p=x<0?(long)INT_MIN-x:x,q=y<0?(long)INT_MIN-y:y;return labs(p-q);}
static void put(FILE*f,const char*k,const void*p,int n){float v[4];memcpy(v,p,4*n);fprintf(f,"\"%s\":[",k);for(int j=0;j<n;j++)fprintf(f,"%s%u",j?",":"",bits(v[j]));fprintf(f,"],");}

int main(int c,char**v){
 if(c<7)return 2;
 bool dusk=atoi(v[1]);long N=atol(v[2]);std::string set=v[3];std::set<long> pick;
 if(set!="glass"&&set!="glass_y"){fprintf(stderr,"unknown set\n");return 2;}
 if(std::string(v[5])!="-"){FILE*p=fopen(v[5],"r");if(!p)return 3;long x;while(fscanf(p,"%ld",&x)==1)pick.insert(x);fclose(p);}
 FILE*f=fopen(v[4],"w");if(!f)return 3;
 long all=0,diff=0,trace=0,byte=0,bad=0,hidden=0,tmbyte=0,tmsrgb=0,sat=0,wulp=0,rows=0;double worst=0,rel=0,tmworst=0,top=0;
 for(int k=6;k<c;k++)for(int i=0;i<N;i++){In q;base(q,i,dusk,(float)atof(v[k]));
  if(set=="glass_y")glass_y(q,i);else if(i%7==0)near_aircraft(q);
  float pr[2][32];g_miss=false;g_helper=false;clear();Out x=ref(q);memcpy(pr[0],g_probe,sizeof g_probe);clear();Out y=alt(q);memcpy(pr[1],g_probe,sizeof g_probe);
  long id=(k-6)*N+i;all++;bool eq=true,old=false,tb=false,ts=false,over=false,allsat=true,fin=true;
  for(int j=0;j<4;j++){float a=x.c[j],b=y.c[j];bool same=bits(a)==bits(b);eq&=same;if(!std::isfinite(a)||!std::isfinite(b)){fin=false;continue;}
   if(fabs((double)a)>top)top=fabs((double)a);if(same)continue;
   double e=fabs((double)a-(double)b),m=fmax(fabs((double)a),fabs((double)b));if(e>worst)worst=e;if(m>0&&e/m>rel)rel=e/m;long u=ulps(a,b);if(u>wulp)wulp=u;
   old|=q8(a)!=q8(b);over|=a>1.f&&b>1.f;
   float s=q.mode==3?tone(a):a,t=q.mode==3?tone(b):b;double g=fabs((double)s-(double)t);if(g>tmworst)tmworst=g;tb|=q8(s)!=q8(t);ts|=q8(srgb(s))!=q8(srgb(t));allsat&=s==1.f&&t==1.f;}
  bad+=!fin;diff+=!eq;byte+=old;hidden+=!eq&&over&&!old;tmbyte+=tb;tmsrgb+=ts;sat+=!eq&&fin&&allsat;trace+=x.t.trace!=y.t.trace;
  if(eq&&!pick.count(id))continue;
  rows++;fprintf(f,"{\"id\":%ld,\"i\":%d,\"tag\":%s,",id,i,v[k]);put(f,"F",&x.c,4);put(f,"X",&y.c,4);
  put(f,"sun",&q.sun,4);put(f,"origin",&q.origin,4);put(f,"eye",&q.eye,4);put(f,"paint",&q.paint,4);put(f,"p",&q.p,3);put(f,"n",&q.n,3);put(f,"dx",&q.dx,3);put(f,"dy",&q.dy,3);
  put(f,"ho",&q.ho,3);put(f,"hf",&q.hf,3);put(f,"hc",&q.hc,4);put(f,"hd",&q.hd,1);put(f,"hfp",&q.hfp,1);
  put(f,"part",&q.part,1);put(f,"climate",&q.climate,1);put(f,"fogr",&q.fogr,1);put(f,"seat",&q.seat,1);put(f,"salt",&q.salt,1);put(f,"optics_x",&q.optics_x,1);put(f,"flap",&q.flap,1);put(f,"canopy",&q.canopy,1);
  fprintf(f,"\"mode\":%d,\"framed\":%d,\"probe\":[",q.mode,(int)q.flag);
  for(int r=0;r<2;r++){fprintf(f,"%s[",r?",":"");for(int j=0;j<32;j++)fprintf(f,"%s%u",j?",":"",bits(pr[r][j]));fprintf(f,"]");}fprintf(f,"]}\n");}
 fclose(f);
 printf("{\"cases\":%ld,\"diff\":%ld,\"trace\":%ld,\"worst\":%.9g,\"byte\":%ld,\"nonfinite\":%ld,\"worst_ulp\":%ld,\"worst_rel\":%.4g,\"largest\":%.9g,\"hidden\":%ld,\"tone_worst\":%.4g,\"tone_byte\":%ld,\"tone_srgb_byte\":%ld,\"tone_saturated\":%ld,\"rows\":%ld}\n",
  all,diff,trace,worst,byte,bad,wulp,rel,top,hidden,tmworst,tmbyte,tmsrgb,sat,rows);
 return 0;
}
