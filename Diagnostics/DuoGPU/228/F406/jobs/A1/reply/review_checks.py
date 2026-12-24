"""Counterexamples for the response. No MSL edits, no hardware operation."""
import json
import math
import struct
from verify import ROOT, LIBS, check
from make_probe import bits

def rank_gap(a,b):
    # Independent CPU model of ordered binary32 distance, including signed zero.
    def rank(x):
        magnitude=x&0x7fffffff
        if magnitude>=0x7f800000: return None
        return -magnitude-1 if x>>31 else magnitude
    left,right=rank(a),rank(b)
    return 0xffffffff if left is None or right is None else abs(left-right)

def contacts(x):
    # Current split at paint.w exactly 0/40/46/48. A hypothetical merge
    # would keep the raw interval, never substitute rint(x) in this guard.
    hot=x in (0.,40.,46.,48.)
    hot_lookup=hot and x in (46.,48.)
    cold_lookup=not hot and (24.<=x<=28. or x in (46.,48.))
    merged=24.<=x<=28. or x==46. or x==48.
    check(int(hot_lookup)+int(cold_lookup)==int(merged),'overlap or missing lookup')
    if merged:
        k=round(x)
        check(24<=k<=28 or k in (46,48),'wrong routed code')
        check(not(1<=k<=5 or x==31 or x in (47,49,51,52,53) or
                  x in (33,34,35) or 38<=x<=45 or k==64 or 54<=k<=60 or
                  k in (32,37,63)),'early completion overlaps contact')
    return int(merged)

def main():
    for lib in LIBS:
        src=(ROOT/'A1'/(lib+'.metal')).read_text()
        scope=src[src.index('inline F1Surface f1_forward('):src.index('\nmetal::float4 landscape(')]
        check(scope.count('street_contact(p_72, dist_16, blocks, _buffer_sizes);')==2,'contact sites')
        check(scope.count('if ((((s_22.paint.w >= 24.0) && (s_22.paint.w <= 28.0)) || (s_22.paint.w == 46.0)) || (s_22.paint.w == 48.0)) {')==1,'cold guard')
        check(scope.count('else if ((s_22.paint.w == 48.0) || (s_22.paint.w == 46.0)) {')==1,'hot guard')
        check('if ((((material_1 >= 1.0) && (material_1 <= 5.0)) && (metal::abs(_e2559) < 0.58)) || (s_22.paint.w == 31.0)) {' in scope,'completion guard')
    values=[-0.,math.nan,math.inf,-math.inf]
    for i in range(-512,513):
        lo=bits(i/4)
        values.extend(struct.unpack('<f',struct.pack('<I',n))[0] for n in [lo-1,lo,lo+1] if n>=0)
    count=sum(contacts(x) for x in values)
    counterexamples={}
    for raw in (23.75,28.25,46.25,47.75):
        check(contacts(raw)==0 and (24<=round(raw)<=28 or round(raw) in (46,48)),'negative missed')
        counterexamples[raw]='extra lookup under rounded guard'
    gaps=[(bits(0.),bits(-0.),1),(bits(40.),bits(40.)+1,1),
          (bits(-40.),bits(-40.)+1,1),(0,0,0),(bits(math.inf),bits(math.inf),0xffffffff),
          (0x7fc00000,bits(1.),0xffffffff),(0x00000001,0x80000001,3)]
    for a,b,expected in gaps:
        check(rank_gap(a,b)==rank_gap(b,a)==expected,'binary32 order')
    data={'model':'CPU predicates and rank oracle, no GPU execution',
          'contact_case_count':len(values),'contact_active':count,
          'rounded_guard_counterexamples':counterexamples,'binary32_oracle_cases':gaps}
    (ROOT/'review_checks.json').write_text(json.dumps(data,indent=2)+'\n')
    print('PASS',len(values),'contact cases, four rounded-guard failures, seven binary32 oracle tests')
if __name__=='__main__':main()
