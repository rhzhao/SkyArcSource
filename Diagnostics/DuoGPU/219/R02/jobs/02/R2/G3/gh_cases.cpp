    // Input precision and visibility boundaries. The player camera stays by
    // the glass while the reflected point can be far outside the frustum.
    float2 sites[]={{0,0},{8,8},{2160,-2430},{2160+1730*.71f,-2430},{2160,-2430-3370*1.22f},
                    {-24576,-24576},{24576,24576},{-24560,24560},{24560,-24560},
                    {-8192.0009765625f,8207.998046875f},{-16368.0009765625f,-8176.0009765625f},{25000,-25000}};
    float distances[]={6.f,6.001f,500.f,1100.f,2350.f,3200.f,8200.f,12600.f};
    float angles[]={-.99f,0.f,nextafterf(.78f,0.f),.78f,nextafterf(.78f,1.f)};
    float heights[]={-1.f,0.f,nextafterf(.2f,0.f),.2f,nextafterf(.2f,1.f),nextafterf(90.f,0.f),90.f,1340.f,1860.f};
    uint grids[]={2,1025,3073,4097};
    for(auto site:sites) for(float d:distances) for(float angle:angles)
    for(float height:heights) for(uint grid:grids){
        f=Fixture{}; f.g.canopy_origin.z=1.f;
        f.dir={-sqrtf(1.f-angle*angle),angle,0};
        f.normal={0,0,1};
        f.pos=float3{site.x,-3.f,site.y+.11f}-f.dir*d;
        f.g.eye=metal::v4(f.pos+float3{0,0,120},0.f);
        f.land={d,56};metal::grid=grid;metal::fixedHeight=height;
        metal::rev=1+(n%41);f.g.sun.w=(n%3)*.5f;f.g.climate.x=(n%5)*.25f;
        if(d>6.f && d<500.f) f.wall(d,3);
        Log v=check("grid-clamp-offscreen");
        if(angle>.78f) REQUIRE(v.final.kind!=4);
        else REQUIRE(v.final.kind==4);
    }
    f=Fixture{};metal::fixedHeight=-1.f;metal::grid=3073;metal::rev=8;
    f.land={2400,51}; f.wall(27,6);
    check("occluded-offscreen-slope",3,6);
    f.count=0; Log first=check("remove-occluder",4,51);
    metal::rev=9; Log second=check("change-elevation-same-id",4,51);
    REQUIRE(!equal_rgb(first.color,second.color));
    metal::rev=8; REQUIRE(equal_rgb(first.color,check("undo-elevation",4,51).color));
    f.wall(27,6);check("rebuild-occluder",3,6);
    for(int i=0;i<3;i++) REQUIRE(visit[i]>0);
    printf("PASS GH equals R1-G, cases=%d, land12/16/20=%d/%d/%d, A-air-RGB-deltas=%d\n",
            n,visit[0],visit[1],visit[2],airDelta);
