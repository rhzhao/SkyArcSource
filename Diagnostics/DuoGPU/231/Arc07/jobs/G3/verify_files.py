"""Phase one. Validate all 540 original files before allowing comparison."""
import csv
from g3view import HERE, index, SIDES, read, digest
def verify_files():
    rows=index()
    failed=[]
    with (HERE/'sha.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f)
        w.writerow(('id','group','seq','side','file','length','expected_sha256','sha256','status'))
        for row in rows:
            for side in SIDES:
                expected=row[side+'_sha']
                try:
                    raw=read(row,side)
                    actual=digest(raw)
                    n=len(raw)
                    status='ok' if expected==actual else 'hash mismatch'
                except (ValueError,OSError) as e:
                    n=actual=''
                    status=str(e)
                w.writerow((row['id'],row['group'],row['seq'],side,row[side],n,expected,actual,status))
                if status!='ok': failed.append(row[side])
    if failed: raise RuntimeError('reject '+str(failed))
    print('index SHA256 and',2*len(rows),'original SHA256 OK',flush=True)
    return rows
if __name__=='__main__': verify_files()
