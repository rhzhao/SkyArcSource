"""Only relative times from six historical selections. No coordinates or absolute clocks."""
import json
import receipt_check as c
from check_windows import read_paths,validate
v={label:rr for label,rr,_ in read_paths() if label in ('364-W1cut','370-dH02b-town','370-dH01b-base','370-dH04-base')}
r=c.raw('373-n373L')
def subset(rr,a,b):
    return [x for x in rr if a-1<=int(x['submission'])<=b]
def extract(rr):
    validate(rr)
    def interval(x,y,k):return round(c.t(y,k)-c.t(x,k),3)
    a=[[int(y['submission']),interval(x,y,'present'),interval(x,y,'gpu_end'),round(c.t(y,'present')-c.t(y,'gpu_end'),3),interval(x,y,'commit')] for x,y in zip(rr,rr[1:])]
    assert len(a)>0 and all(min(x[1:])>0 for x in a)
    return a
result=[extract(subset(r.values(),402,440)),extract(subset(r.values(),1428,1466)),
        extract(subset(v['370-dH02b-town'],3255,3293)),extract(v['364-W1cut']),
        extract(v['370-dH01b-base']),extract(v['370-dH04-base'])]
assert [len(v) for v in result]==[39,39,39,40,94,99]
if __name__=='__main__':print(json.dumps(result,separators=(',',':')))
