// Sparse snapshot of a single receiver cell. Replay only the street call's
// memory order. All other consumers still see the same immutable input.
constexpr unsigned cells=768*768, cap=32;
struct Visit {
    bool active,reached;
    unsigned nreads,addresses[1+3*cap],skipped;
    float3 result,n,color;
    float vis;
};
static Visit visit;
struct type_15 {
    unsigned tile=0,first=cells,count=0,lamps=0,version=1,mask=0;
    float4 row[3*cap]={};
    void add(float3 center,float3 half,float2 axis,float tag=1.f) {
        assert(count<cap);
        row[3*count]=v4(center,axis.x);
        row[3*count+1]=v4(half,axis.y);
        row[3*count+2]=v4(0);row[3*count+2].w=tag;
        ++count;
    }
    unsigned base() const {return first+count*3+lamps;}
    float4 operator[](unsigned i) const {
        if(visit.active) {
            assert(visit.nreads<1+3*cap);
            visit.addresses[visit.nreads++]=i;
        }
        if(i<cells) {
            assert(!visit.active || tile==i);
            return {float(first),tile==i?float(count)+float(lamps)/256.f:0.f,16777215.f,0};
        }
        if(i>=base()) {
            assert(!visit.active && i-base()<16384u);
            return {0,0,float(mask),float(mask)};
        }
        assert(i>=first && i<first+3*count);
        return row[i-first];
    }
};
