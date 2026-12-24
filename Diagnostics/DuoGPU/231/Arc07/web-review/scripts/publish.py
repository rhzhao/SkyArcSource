from pathlib import Path
import hashlib,os,re,sys,json,shutil,uuid
Q=Path(__file__).resolve().parents[1];A=Q/'qa';S=Q/'stage';P=Path(os.environ['P']);prior=Q/'prior';manifest='SHA256SUMS'
assert P==Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU231') and P.is_dir() and S.is_dir()
assert all(os.path.ismount(m) for m in ['/Volumes/SkyArcStorage','/Volumes/VOL 2026'])
assert P.stat().st_dev==S.stat().st_dev and P.resolve()==P
def checksum(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory(p):
 found={}
 for name in p.rglob('*'):
  assert not name.is_symlink(),name
  if name.is_file()and not name.name.startswith('.'):found[name.relative_to(p).as_posix()]=name
 return found
def oldfiles():
 assert checksum(prior/manifest)=='6f57c31ad90f5672214ca63197e9b1c8667be5b5a27420164a670db2cf627627'
 files={a[66:]:a[:64] for a in (prior/manifest).read_text().splitlines()}
 assert len(files)==626 and len([k for k in files if k.startswith('originals/')])==550
 return files
ov=oldfiles();old=inventory(P);src=inventory(S)
diff=['summary.html','report.md','index.html']
assert set(old)==set(ov)|{manifest} and not set(old)-set(src)
assert all(checksum(prior/k)==checksum(old[k]) for k in diff+[manifest])
add=set(src)-set(old)
expect={'originals/%03d-%s.png'%(n,s) for n in range(276,404) for s in 'LR'}
expect.update({'closeups.html','photos.html'})
expect.update({'evidence/'+f for f in ('photo-verification.md','photo-browser.csv','photo-index.csv','review-403.csv','photo-differences.csv','photo-points.csv','all-photos.csv','x1-branch-locations.csv')})
expect.update({'evidence/probe-%s-all.npz'%n for n in [313,315,316,317]})
assert add==expect,(add-expect,expect-add)
assert not any((P/k).exists() or (P/k).is_symlink() for k in add)
assert all(json.load((A/(k+'.json')).open())['passed'] for k in ['cards5','pre5','reg5'])
assert (A/'before-publish.log').read_text().endswith('original source hashes, report links and decisions OK\n')
assert checksum(src['index.html'])==json.load((A/'pre5.json').open())['hash']
assert checksum(src['closeups.html'])==json.load((A/'cards5.json').open())['hash']
assert all(checksum(src[k]) in src['evidence/photo-verification.md'].read_text() for k in src if k.endswith('.html'))
print('Verifying original and new inventories.',flush=True)
for k,v in ov.items():assert checksum(old[k])==v,k
sv={k:checksum(src[k]) for k in sorted(src) if k!=manifest}
assert set(k for k in ov if ov[k]!=sv[k])==set(diff)
assert len(sv)==896,len(sv)
tmp=S/('.web-review-'+uuid.uuid4().hex)
tmp.write_text(''.join(v+'  '+k+'\n' for k,v in sv.items()))
os.replace(tmp,src[manifest]);sv[manifest]=checksum(src[manifest])
print('Verified',len(ov),'old files.',len(sv)-1,'new manifest entries.',len(add),'additions.',sv[manifest],flush=True)
if '--publish' not in sys.argv:sys.exit(0)
# Check for any concurrent change to destination entries before writing.
for k in diff+[manifest]:assert checksum(prior/k)==checksum(P/k)
def install(k,exists):
 f=P/k
 assert f.parent.is_dir() and f.parent.resolve()==f.parent
 temp=f.with_name('.arc07-'+uuid.uuid4().hex+'.part')
 try:
  with src[k].open('rb') as i,temp.open('xb') as o:
   shutil.copyfileobj(i,o,1024*1024)
  assert checksum(temp)==sv[k],k
  if exists:
   assert checksum(prior/k)==checksum(f) and not f.is_symlink(),k
   os.replace(temp,f)
  else:
   os.link(temp,f)
 finally:
  if temp.exists():temp.unlink()
for k in sorted(add,key=lambda u:(u.endswith('.html'),u)):install(k,False)
for k in diff+[manifest]:install(k,True)
assert set(inventory(P))==set(src)
print('Published',len(add),'new files and replaced',diff+[manifest],flush=True)

