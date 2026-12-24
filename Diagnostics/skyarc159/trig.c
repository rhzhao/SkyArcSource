#include <math.h>
#include <stdio.h>
extern void __sincosf(float, float*, float*);
int main(void){int n=0;
for(int i=-100000;i<100000;i++){float x = i*.000001f;float s,c; __sincosf(x,&s,&c); if (s!=sinf(x) || c!=cosf(x)){if(n<2) printf("%.12f %.12f %.12f %.12f %.12f\n",x,s,c,sinf(x),cosf(x));n++;}}
printf("diff:%d\n",n);}
