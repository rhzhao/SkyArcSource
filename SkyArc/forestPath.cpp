#include "../Core/Flight.h"
#include <cstdio>
#include <cmath>
#include <algorithm>
int main(){
for(int x=-7400;x<=-5700;x+=100){
 float best=0;int start=0;
 for(int z=7000;z<10900;z+=50){
 float h=groundHeight(x,z),v=0,least=9999,most=0;
 for(int t=0;t<1800;t+=20){
 float alt=groundHeight(x,z+t);least=std::min(least,alt);most=std::max(most,alt);
 if(t<500) v+=100-std::abs(alt-h);
 }
 if(most-h>60 || h>430 || most>580 || least<30) continue;
 if(v>best){best=v;start=z;}
 }
 if(start){printf("x %d z %d y%.0f heights: ",x,start,groundHeight(x,start)+98);
 for(int t=0;t<2701;t+=180)printf("%.0f ",groundHeight(x,start+t));puts("");}
}
}
