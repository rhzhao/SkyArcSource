#include "Flight.h"
#include <cstdio>
int main(){ for (int z=10000;z<=13600;z+=200){printf("z%5d",z); for(int x=-8200;x<=-6200;x+=200)printf(" %4.0f",groundHeight(x,z));puts("");}}
