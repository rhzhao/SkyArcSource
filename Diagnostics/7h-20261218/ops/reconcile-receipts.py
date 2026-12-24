import csv,os,pathlib,hashlib,collections
P=pathlib.Path
h=P(os.environ["H"]);c=h/'cleanup'
with (h/'results/verified/images.csv').open() as fh: imgs=list(csv.DictReader(fh))
receipts={(f.stem,name):(int(n),sha) for f in (c/'individual').glob('*.csv') for name,n,sha in csv.reader(f.open())}
assert len(receipts)==len(imgs)==1876 and len(set(x[0] for x in receipts))==18
assert (c/'usb-run.log').read_text().count("remaining 0")==18
assert 'confirmed org.skyarc.flightlab 192' in (c/'usb-run.log').read_text().splitlines()[-1]
disk=sum(int((c/f'{file}.log').read_text().strip().split()[-1]) for file in 'cache mac3 offscreen lab-caches retired matching'.split())
print('receipts',len(receipts),'bytes',sum(v[0] for v in receipts.values()),'observed APFS delta',disk,flush=True)
seen=set()
for r in imgs:
 f=P(r['path']);idx=(r['batch'],f.name)
 assert idx not in seen and not f.is_symlink()
 seen.add(idx)
 n,sha=receipts[idx]
 assert f.stat().st_size==n and hashlib.sha256(f.read_bytes()).hexdigest()==r['sha256']==sha,str(f)
print('Archive verified after cleanup',len(seen),'batches',len(set(x[0] for x in seen)))
