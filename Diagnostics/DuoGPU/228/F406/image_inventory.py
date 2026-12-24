"""List original full-size frames, recording earlier exact matches and flagging new ones."""
from collect import *
from collections import defaultdict
def verify(k):
    seen={}
    for j in range(4,k+1):
        files=(P/f'R{j}'/'key.csv')
        for q in rows(files):
            image=q['scene']+'-'+q['arm']
            digest=q['sha']
            require(digest==sha(Path(os.environ['OUT'])/'originals'/(image+'.png')),'delivery original')
            if j==k:yield dict(file=image+'.png',identical_to=(seen[digest]+'.png')if digest in seen else None,sha256=digest)
            seen.setdefault(digest,image)
if __name__=='__main__':
    k=int(sys.argv[1])
    qs=list(verify(k))
    f=P/f'R{k}'/'image-index.csv'
    if not f.exists():output(f,qs)
    print('new originals',[r['file']for r in qs if not r['identical_to']])
