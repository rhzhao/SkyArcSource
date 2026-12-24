from reader import *
import array
import math,numpy as np
from hashlib import sha256
if not __debug__: raise RuntimeError('verification requires asserts')
fields=['timestamp','counter-id','value','accelerator-id','sample-index','ring-buffer-index']
types=['event-time','uint32','fixed-decimal','uint64','uint32','uint32']
# IDs share one XML namespace per result node. Keep the raw integer lanes lossless.
def stream(path,accel):
 ticks=array.array('q');pcts=array.array('d');digest=sha256()
 with path.open('rb')as file:
  before,sep,b=file.readline().partition(b'<row>')
  while not sep:
   line=file.readline()
   if not line or len(before)>65536:raise ValueError('missing header or truncated table')
   a,sep,b=line.partition(b'<row>');before+=a
  root=ET.fromstring(before+b'</node></trace-query-result>')
  assert root.tag=='trace-query-result' and len(root)==1 and root[0].tag=='node'
  s=root[0].find('schema')
  assert s.get('name')=='gpu-counter-value' and [x.text for x in s.findall('.//mnemonic')]==fields
  assert [x.text for x in s.findall('.//engineering-type')]==types
  # Strict one-node contract. Additional nodes, reordered cells or truncated rows are refused.
  ids=array.array('q',[0]);floats=array.array('d',[0.]);tags=bytearray([0])
  def decode(line):
   row=ET.fromstring(line);assert row.tag=='row' and len(row)==6
   values=[]
   for el,tag in zip(row,types):
    assert el.tag==tag
    numtype=2 if tag=='fixed-decimal' else 1
    if 'ref' in el.attrib:
     idx=int(el.get('ref'));assert 0<idx<len(ids) and tags[idx]==numtype
     v=(floats if numtype==2 else ids)[idx]
    else:
     idx=int(el.get('id'));assert idx==len(ids)
     v=float(el.text) if numtype==2 else int(el.text)
     tags.append(numtype);ids.append(v if numtype==1 else 0);floats.append(v if numtype==2 else 0.)
    values.append(v)
   t,kind,value,dev,seq,ring=values
   assert seq==len(ticks) and kind==ring==0 and dev==accel and 0<=value<=100
   if ticks:assert t>ticks[-1]
   ticks.append(t);pcts.append(value)
  digest.update(before+sep+b)
  decode(sep+b)
  tail=b''
  for line in file:
   digest.update(line)
   if line.startswith(b'<row>') and not tail:decode(line)
   else:
    tail+=line
    if len(tail)>1024: raise ValueError('malformed body or unexpected node')
  assert tail.strip()==b'</node></trace-query-result>' and len(ticks)>1
 return np.asarray(ticks),np.asarray(pcts),digest.hexdigest()
def main():
 out=M/sys.argv[1];out.mkdir()
 info=list(raw('gpu-counter-info'));assert len(info)==1
 a=info[0];assert a['name']=='RT Unit Active' and a['type']=='Percentage' and int(a['counter-id'])==0
 t,p,key=stream(M/'gpu-counter-value.xml',int(a['accelerator-id']))
 diff=np.diff(t);delta=int(np.median(diff));assert delta==2750 and diff.min()==delta
 for k,b in [('time_ns',t),('pct',p)]:
  np.save(out/(k+'.npy'),b)
  assert np.array_equal(b,np.load(M/'rt'/(k+'.npy'),mmap_mode='r'))
 info=dict(samples=len(t),sha256=key,start=int(t[0]),stop=int(t[-1]),interval_ns=delta,holes=int((diff>delta).sum()),missing_ns=int((diff-delta).sum()),longest_interval=int(diff.max()),scope='whole device',original_arrays_identical=True)
 (out/'origin.json').write_text(json.dumps(info,indent=2));print(info)
if __name__=='__main__': main()
