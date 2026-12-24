"""Paired Duo, only app-specific SkyTrials files from completed lab 191. No directory writes."""
from pathlib import Path
import asyncio,csv,fcntl,hashlib,json,os,re,runpy,sys,time,logging
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.house_arrest import HouseArrestService
logging.disable(logging.WARNING)
ops=Path(os.environ['H'])/'ops'
a=runpy.run_path(str(ops/'phone-archive.py'))
tool=a['tool']
D=a['D']
log=a['log']
sha=lambda x:hashlib.sha256(x).hexdigest()
def left():
 return a['until']-time.time()
async def execute(test):
 assert left()>100 and (ops.parent/'release/repeat-timing.ok').is_file()
 assert json.loads((D/'source-191-photos.json').read_text()) and __debug__
 uid,serial=tool['duo']()
 assert tool['device_build'](uid)=='192'
 async with await create_using_usbmux(serial=serial,autopair=False,connection_type='USB') as lock:
  assert lock.paired
  async with await HouseArrestService.create(lock,a['app']) as fs:
   log('connected to paired Duo, target app verified')
   root='Documents/SkyTrials'
   for key in ['Documents',root]:
    assert (await fs.stat(key))['st_ifmt']=='S_IFDIR'
   refs=json.loads((D/'source-191-photos.json').read_text())
   with (ops.parent/'results/verified/images.csv').open() as f:index={r['path']:r['sha256'] for r in csv.DictReader(f)}
   assert len(index)==1876
   data=a['inventory']()
   for total,batch,run,folder,n in data:
    if left()<100:break
    expected=refs[batch]
    directory=root+'/'+run
    assert (await fs.stat(directory))['st_ifmt']=='S_IFDIR'
    names=set(await fs.listdir(directory))
    assert 'flight.csv' in names and names<=set(expected)
    assert sha(await fs.get_file_contents(directory+'/flight.csv'))==expected['flight.csv']
    log('matching session',batch,n,len(names)-1)
    if test:
     path=sorted(names-{'flight.csv'})[0]
     assert (await fs.stat(directory+'/'+path))['st_ifmt']=='S_IFREG'
     assert sha(await fs.get_file_contents(directory+'/'+path))==expected[path]
     log('read-only matched',batch,path);return
    await archive(fs,names,expected,directory,folder,index,batch)
   assert left()>40
 assert left()>32 and tool['device_build'](uid)=='192'
 log('confirmed org.skyarc.flightlab 192')
async def archive(fs,names,expected,directory,folder,index,batch):
 assert re.fullmatch(r"Documents/SkyTrials/lab-191-1218-0[1-7][0-9]{4}-[0-9a-f]{8}",directory)
 rows=[]
 records=D/'individual'
 records.mkdir(exist_ok=True)
 with (records/(batch+'.csv')).open('a',buffering=1) as report:
  for item in sorted(names-{'flight.csv'}):
   if left()<100: break
   assert re.fullmatch(r'[0-9]{2}-[0-9]{2}-[A-Z78]-[0-9]{2}\.png',item)
   src=Path(folder)/item
   assert src.resolve()==src and src.is_file() and index[str(src)]==expected[item]==a['h'](src)
   dest=directory+'/'+item
   st=await fs.stat(dest)
   assert st['st_ifmt']=='S_IFREG' and int(st['st_size'])==src.stat().st_size
   remote=await fs.get_file_contents(dest)
   assert remote.startswith(b'\x89PNG\r\n\x1a\n') and sha(remote)==expected[item]
   if left()<97: break
   assert await fs.rm_single(dest)
   rows.append(item)
   print(item,len(remote),expected[item],sep=',',file=report)
 # Only the named files may have disappeared. Check the CSV is still there.
 assert set(await fs.listdir(directory))==names-set(rows)
 assert sha(await fs.get_file_contents(directory+'/flight.csv'))==expected['flight.csv']
 log('confirmed individual copies cleared',batch,len(rows),'remaining',len(names)-1-len(rows))
if __name__=='__main__':
 assert sys.argv[1:] in (['test'],['finish']) and __debug__
 try:
  with (ops/'device.lock').open('a') as f:
   fcntl.flock(f,fcntl.LOCK_EX)
   asyncio.run(asyncio.wait_for(execute(sys.argv[1]=='test'),timeout=left()-65))
 except Exception as e:
  import traceback
  log('stopped',type(e).__name__,[x.lineno for x in traceback.extract_tb(e.__traceback__)])
  sys.exit(1)
