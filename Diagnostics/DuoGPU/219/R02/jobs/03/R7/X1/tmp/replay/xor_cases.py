"""CPU counterexamples only. No consumer is authorized by a matching XOR."""
from pathlib import Path
from runpy import run_path
from struct import pack,unpack

core=run_path(str(Path(__file__).with_name('rank.py')))
encode,need,reject=map(core.get,('encode','need','reject'))
ABI=8
assert ABI!=core['ABI']
ATTEMPT=(1<<32)+9

def fold(words):
    a=b=c=d=0
    for x,y,z,w in words:
        a^=x
        b^=y
        c^=z
        d^=w
    return a,b,c,d

def write(registers):
    lanes=sorted(registers)
    parity=fold(registers[i] for i in lanes)  # before any result store
    header=bytearray(encode(lanes,ATTEMPT))
    data={j:registers[i] for j,i in enumerate(lanes)}
    if len(lanes)==256:
        header[:16]=pack('<4I',*parity)
        header[32]=1
    elif lanes:
        data[255]=parity
    return ABI,bytes(header),data

def audit(blob,valid,extent=(16,16)):
    version,header,data=blob
    need(version==ABI and len(header)==48,'layout')
    need(all(0<=i%16<extent[0] and 0<=i//16<extent[1] for i in valid),'edge')
    count=len(valid)
    need(header[32]==int(count==256),'marker')
    restored=bytearray(header)
    if count==256:
        reference=unpack('<4I',header[:16])
        restored[:16]=bytes([255])*16
        restored[32]=0
    elif count:
        reference=data.get(255)
    need(restored==encode(valid,ATTEMPT),'header')
    if count:
        need(all(j in data for j in range(count)),'missing')
        need(fold(data[j] for j in range(count))==reference,'xor')
    return True

def oracle(data,valid):
    need(all(data.get(j)==(i,3*i,5*i,7*i) for j,i in enumerate(sorted(valid))),'ownership')

def flip(data,j):
    a,b,c,d=data[j]
    data[j]=(a,b,c,d^0x80000000)

def cases():
    all_lanes=set(range(256))
    for valid,extent in [(set(),(16,16)),({255},(16,16)),(all_lanes-{0},(16,16)),
                         (all_lanes,(16,16)),({0,16,32},(1,3))]:
        regs={i:(i,3*i,5*i,7*i) for i in sorted(valid,reverse=True)}
        blob=write(regs)
        version,header,data=blob
        assert audit(blob,valid,extent)
        oracle(data,valid)
        assert len(data)==len(valid)+int(0<len(valid)<256)
        reject('layout',lambda:audit((core['ABI'],header,data),valid,extent))
        for pos in (16,33,44):
            altered=bytearray(header)
            altered[pos]^=1
            reject('header',lambda:audit((version,altered,data),valid,extent))
        if not valid:
            continue
        # Correct header and trusted parity, old bytes at one address before audit.
        flip(data,0)
        reject('xor',lambda:audit(blob,valid,extent))
        flip(data,0)
        assert audit(blob,valid,extent)
        # A write after that audit cannot be excluded by its earlier result.
        flip(data,0)
        reject('ownership',lambda:oracle(data,valid))
        flip(data,0)
        if len(valid)>=2:
            flip(data,0)
            flip(data,1)
            assert audit(blob,valid,extent)
            reject('ownership',lambda:oracle(data,valid))
            flip(data,0)
            flip(data,1)
            data[0],data[1]=data[1],data[0]
            assert audit(blob,valid,extent)
            reject('ownership',lambda:oracle(data,valid))
    full=write({i:(i,3*i,5*i,7*i) for i in all_lanes})
    reject('marker',lambda:audit(full,{0,16,32},(1,3)))
    reject('edge',lambda:audit(full,all_lanes,(1,3)))
    print('PASS XOR CPU only: 0/1(last)/255/256, 17x19 corner, version/mask/prefix/u64, fake full edge, single stale before audit')
    print('LIMIT equal two-word deltas across records and swaps preserve XOR; post-audit store bypasses prior check; ownership oracle rejects')
    for w,h in ((1536,1081),(2853,2007)):
        n=((w+15)//16)*((h+15)//16)
        print(w,h,'parity B/frame upper',32*n,'additional 16R read GB/s @45 R=P/4',round(4*w*h*45/1e9,5))

if __name__=='__main__':
    cases()
