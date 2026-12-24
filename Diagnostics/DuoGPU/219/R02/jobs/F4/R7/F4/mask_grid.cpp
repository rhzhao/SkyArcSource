struct Site {unsigned gx,gy,x,y,sx,sy,bit;};
static Site address;
static bool recorded;
static void recordCell(float2 grid,uint2 cell,uint2 sub,unsigned bit) {
    assert(sub.x<6 && sub.y<6 && bit<36);
    address={bits(grid.x),bits(grid.y),cell.x,cell.y,sub.x,sub.y,bit};
    recorded=true;
}
static float2 roundedGrid(float2 p) {
    volatile float x=p.x+2048.f, z=p.y+7168.f;
    return v2(x/64.f,z/64.f);
}
static float2 fusedGrid(float2 p) {
    return v2(std::fma(p.x,1.f/64.f,32.f),std::fma(p.y,1.f/64.f,112.f));
}
// Deliberately wrong: FP32 multiplication before subtracting the cell.
static float2 wrongSub(float2 grid) {
    volatile float x=grid.x*6.f,z=grid.y*6.f;
    return v2(x,z)-floor(grid)*6.f;
}
