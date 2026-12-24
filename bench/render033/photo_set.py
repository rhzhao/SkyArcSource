"""One explicitly selected sequence of still captures. No timing; cool between camera flights."""
from session225 import *
from climate import measure
def run(group,skipfirst=False):
    for i,case in enumerate(group):
        if i or not skipfirst:
            if i:time.sleep(170 if group[i-1][4]==2 else 90)
            with lock():measure('cancel','before-'+case[0])
        seq([case])
if __name__=='__main__':
    group=[]
    for a in sys.argv[1:]:
        q,p,kind=a.split('.')
        assert kind in ('settled','live') and int(q) in (1,2) and int(p) in (0,1)
        group+=photos(int(q),int(p),kind=='settled')
    run(group)
