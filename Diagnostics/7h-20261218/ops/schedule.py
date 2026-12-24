from pathlib import Path
import os
root=Path(os.environ['H'])/'ops'
def trial(f,prefix,k,shots,arms,mode='stages',sec='2.7',n=10):
    assert len(set(arms))==len(arms) and 'A' in arms
    shift=((k-1)//2)%len(arms)
    seq=arms[shift:]+arms[:shift]
    ids=shots.split(',')
    shift=((k-1)//2)%len(ids)
    ids=ids[shift:]+ids[:shift]
    rev=not k%2
    if rev:seq=seq[::-1];ids=ids[::-1]
    path=prefix+('Phase' if mode=='stages' else 'Fly' if mode=='flight' else 'Fixed')
    print(path+str(k),mode,','.join(ids),seq,('--samples '+str(n) if mode=='stages' else '--seconds '+sec)+(' --reverse' if rev else ''),file=f)
def flight(f,prefix,k,shots,arms,sec='2.7'):trial(f,prefix,k,shots,arms,'flight',sec)
def counts(f,prefix,k,shots,arms):trial(f,prefix,k,shots,arms)
def generation():
    with (root/'night.jobs').open('x') as f:
        for k in range(1,7):
            counts(f,'dark',k,'49,48,54','AJLMONX')
            counts(f,'tall',k,'07,21,35','AJLM')
            counts(f,'after',k,'35,34,39','ABF')
            flight(f,'dark',k,'49,48,54','AJLMONX','2.5')
            flight(f,'tall',k,'07,21,35','AJLM','2.5')
            flight(f,'after',k,'35,34,39','ABF','2.5')
        for k in range(7,11):
            flight(f,'dark',k,'49,48,54','ANX','2.5')
            flight(f,'after',k,'35,34,39','ABF','2.5')
if __name__=='__main__':generation()
