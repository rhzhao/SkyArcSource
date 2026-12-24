// A precise per-call prediction of the only permitted event differences.
// Keep all argument words (including resource identities) and their order.
static int skippedPairs, keptPairs, movedReads, rtHits, exactHorizon, smallPositive;
static bool verifyEvents(const char *label, const Trace& a, const Trace& b) {
    int seq[64], count=0;
    for(int i=0;i<a.used;++i) seq[count++]=i;
#if F6_ZERO
    if(strstr(label,"/air_fs") || strstr(label,"/skin_fs")) {
        for(int i=0;i<a.used;++i) if(a.kind[i]==13) {
            if(i+2>=a.used || a.kind[i+1]!=7 || a.kind[i+2]!=7) return false;
            float y;
            memcpy(&y,&a.words[a.start[i]+2],sizeof(y));
            if(y==0.f) ++exactHorizon;
            if(y>0.f && y<0.0001f) ++smallPositive;
            if(metal::clamp(y*12.f,0.f,1.f)==0.f) {
                for(int j=i+1;j<count-2;++j) seq[j]=j+2;
                count-=2; ++skippedPairs;
            } else ++keptPairs;
            break;
        }
    }
#elif F6_LIFETIME
    if(strstr(label,"/deck_fs") && a.used>2 && a.kind[0]==5) {
        // fwidth -> two noise reads -> optional deck_light -> sky ->
        // optional night_air_reflection/city_ray -> tonemap. Only the
        // material group moves, with no permutations within either group.
        if(a.kind[1]!=7 || a.kind[2]!=7) return false;
        int sky=a.kind[3]==18 ? 4:3;
        if(a.kind[sky]!=13) return false;
        int after=sky+1;
        if(a.kind[after]==14 || a.kind[after]==19) { ++after; ++rtHits; }
        if(after+1!=a.used || a.kind[after]!=24) return false;
        int k=1;
        for(int i=sky;i<after;i++) seq[k++]=i;
        for(int i=1;i<sky;i++) seq[k++]=i;
        ++movedReads;
    }
#endif
    if(count!=b.used) return false;
    for(int j=0;j<count;++j) {
        int i=seq[j];
        uint an=(i+1<a.used?a.start[i+1]:a.n)-a.start[i];
        uint bn=(j+1<b.used?b.start[j+1]:b.n)-b.start[j];
        if(an!=bn || memcmp(a.words+a.start[i],b.words+b.start[j],an*sizeof(uint))) return false;
    }
    return true;
}
