"""Check handoff against the exact web encoder, with synthetic data, without running any game."""
from pathlib import Path
from read_votes import decode,q,deck_id,checksum,choices,groups
import json,csv,subprocess
dl=json.loads((q/'qa/downloads.json').read_text())
sample=Path(dl['dir'])
draft=decode((sample/'Arc07-draft-01.json').read_text())
assert not draft['sealed'] and set(draft)=={'deck','completed','sealed','source'} and draft['completed']==1
full=decode((sample/'Arc07-final-24.json').read_text())
table=list(csv.DictReader((sample/'Arc07-quality.csv').open(encoding='utf-8-sig')))
assert len(table)==24
for row in full['cases']:
    entry=table[int(row['id'])-1]
    assert row['candidate']==int(entry['候选分']) and row['reference']==int(entry['参照分'])
s=(q/'scripts/ballot.js').read_text()
t=(q/'scripts/results.js').read_text()
snippet='const DECK=new Array(24).fill(0),ID='+json.dumps(deck_id)+';\n'
snippet+=s[s.index('const N='):s.index('let state=empty()')]
snippet+=s[s.index('function packCRC'):s.index('async function readPack')]
snippet+=t[t.index('function payload'):t.index('function downloadFile')]
snippet+=t[t.index('function code('):t.index('function copyBox(')]
snippet+=r"""
for(let i=0;i<125;i++){
 let s=empty();s.locked=(i%2===0);
 if(s.locked)GKEYS.forEach((k,j)=>s.decisions[k]=choices[(i+j)%4]);
 s.saved=Date.now();s.at=i%24;
 s.answers=s.answers.map((a,j)=>{
  if(!s.locked&&j>=i%25)return a;
  const z=(i*17+j*7)%13;
  if(z===0)return {...a,mode:'motion',motion:true};
  const X=1+(j+i)%5, Y=1+(j*2+i)%5;
  return {mode:z<5?'same':'diff',X,Y:z<5?X:Y,motion:z%2===1,note:'测试｜✨ \\n" '+j};
 });console.log(JSON.stringify([wrap(s),code(s),s.answers.filter(complete).length]));
}
"""
inputs=subprocess.check_output(['node','-e',snippet],text=True).splitlines()
assert len(inputs)==125
for line in inputs:
    raw,code,count=json.loads(line)
    f=decode(raw); c=decode(code)
    assert f['completed']==c['completed']==count and f['sealed']==c['sealed']
    f.pop('source');c.pop('source')
    if f['sealed']:
        for name in ('cases','controls'):
            for record in f[name]:record['note']=''
    assert f==c
def invalid(d):
    try: decode(d)
    except (TypeError,ValueError,KeyError):return
    raise AssertionError('invalid accepted')
invalid(code[:-1]);invalid(code+'0');invalid(raw.replace('"locked": true','"locked": false'))
def signed(s):return s+'-'+checksum(s)
body=code[:-9]
for d in ['---','S12','M11','D06','Z33']:
    invalid(signed(body[:17]+d+body[20:]))
invalid(signed(body.replace(deck_id,'0'*10)))
invalid(signed(body[:-1]+'4'))
invalid(signed(body[:-12]))
result=dict(synthetic=True,web_to_console_roundtrips=125,invalid_denied=11,draft_hidden=True,rows_checked_against_csv=len(full['cases']),controls_excluded=len(full['controls']))
(q/'qa/response-handoff.json').write_text(json.dumps(result,indent=2)+'\n')
print(result)
