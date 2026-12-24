"""Verify all indexed files before proceeding to the numerical audit."""
import csv
from hashlib import sha256
from prelim import rows, HERE, BLIND

def run():
    checks=[]
    for row in rows():
        for side in 'LR':
            path=BLIND/row[side]
            expected=row[side+'_sha']
            try:
                assert not path.is_symlink() and path.is_file()
                data=path.read_bytes()
                length=len(data)
                digest=sha256(data).hexdigest()
                if row['group']!='K':
                    assert length==1536*1081*4
                assert digest==expected
            except Exception as err:
                raise RuntimeError(f"REJECT {row[side]}") from err
            checks.append((row['id'],side,row[side],length,expected,digest,'OK'))
    assert len(checks)==540
    with (HERE/'integrity.csv').open('w',encoding='utf8',newline='') as fp:
        writer=csv.writer(fp)
        writer.writerow(('id','side','filename','bytes','expected_sha256','observed_sha256','check'))
        writer.writerows(checks)
    print(len(checks),'verified,',sum(item[3] for item in checks),'bytes')
if __name__=='__main__':
    run()
