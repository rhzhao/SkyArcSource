"""Verify every blind item, including duplicate byte streams, against the pinned manifest."""
from initial import HOME, BLIND, read_index, dims
import csv, hashlib, sys
EXPECTED="f1762b404f46173b26935e86a15b3db08a38ad4878d15dbce799c9f1ae97067d"

def digest(buf):
    return hashlib.sha256(buf).hexdigest()

def entries():
    assert digest((BLIND/"index.csv").read_bytes())==EXPECTED, "REJECT index"
    return read_index()

def checked(rec,side):
    b=(BLIND / rec[side]).read_bytes()
    if digest(b)!=rec[side+"_sha"]:
        raise ValueError("REJECT SHA256 "+rec[side])
    w,h=dims(rec)
    if rec['group']!='K' and len(b)!=4*w*h:
        raise ValueError("REJECT byte length "+rec[side])
    return b

def verify():
    rows=entries()
    rejected=0
    total=0
    with (HOME/"sha.csv").open("w",newline="") as f:
        out=csv.writer(f)
        out.writerow(('id','side','name','bytes','expected_sha256','actual_sha256','status'))
        for r in rows:
            for s in "LR":
                try:
                    b=checked(r,s)
                    out.writerow([r['id'],s,r[s],len(b),r[s+'_sha'],digest(b),'OK'])
                    total+=len(b)
                except Exception as exc:
                    out.writerow([r['id'],s,r[s],'',r[s+'_sha'],'',"REJECT "+str(exc)])
                    rejected+=1
    print('index.sha256',EXPECTED,'items',2*len(rows),'rejected',rejected,'checked_bytes',total)
    if rejected: sys.exit('reject')
if __name__=='__main__':
    verify()
