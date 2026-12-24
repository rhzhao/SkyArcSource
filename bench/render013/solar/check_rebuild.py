"""Verify the release against an independent build, ignoring only link UUID and signatures."""
import hashlib
import os
import struct
import subprocess
from pathlib import Path
import numpy as np

def header(path):
    data=np.memmap(path,dtype=np.uint8,mode='r')
    assert struct.unpack_from('<I',data,0)[0]==0xfeedfacf
    n=struct.unpack_from('<I',data,16)[0]
    i=32
    fields=[]
    for _ in range(n):
        tag,length=struct.unpack_from('<II',data,i)
        if tag==0x1b:
            assert length==24
            fields.append((i+8,i+24,'LC_UUID'))
        if tag==0x1d:
            offset,size=struct.unpack_from('<II',data,i+8)
            fields.append((offset,offset+size,'LC_CODE_SIGNATURE'))
        i+=length
    return data,fields

def verify(left,right):
    a,regions=header(left)
    b,other=header(right)
    assert regions==other and len(a)==len(b)
    changed=np.flatnonzero(a!=b)
    print(left,hashlib.sha256(a).hexdigest())
    print(right,hashlib.sha256(b).hexdigest())
    for i,j,field in regions:
        print(field,i,j,int(np.count_nonzero((changed>=i)&(changed<j))))
        changed=changed[(changed<i)|(changed>=j)]
    assert not changed.size,f'unexpected bytes at {changed[:8]}'
    print('identical outside UUID and code signature')

if __name__=='__main__':
    e=Path(os.environ['E'])
    r=Path(os.environ['R'])
    src=r/'Build185'
    alt=e/'packaging-check'
    for root in (src,alt):
        subprocess.run(['codesign','--verify','--deep','--strict',root/'MacOSX/SkyArc Apple.app'],check=True)
    for item in ('iPhoneOS/SkyArc Apple.app/SkyArcApple','MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple'):
        verify(src/item,alt/item)
        verify(e/'Build182'/item,e/'quarantine/Build184'/item)
