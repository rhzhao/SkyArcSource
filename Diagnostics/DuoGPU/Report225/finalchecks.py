import csv,hashlib,base64,os,json,re,collections,statistics
from pathlib import Path
B=Path(os.environ['B'])
s=(B/'index.html').read_text()
def data(s):return json.loads(s.split('id="dataset" type="application/json">')[1].split('</script>')[0])
d=data(s);assert d==data(Path('inline.html').read_text())
for i,x in enumerate(d['photos'],1):
 assert x['id']==i and x['file']==f'{i:02}.jpg'
 assert Path('small',x['file']).read_bytes()==base64.b64decode(x['src'].split(',')[1])
 assert x['sha']==hashlib.sha256(Path(x['path']).read_bytes()).hexdigest()
for f,t,h in d['audit']:assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h
for a in d['impact']:
 for p in a['photos'].split('|'):
  if p:assert Path(p).is_file()
for x in d['teams']:
 for k,*_ in x['roles']:
  assert any(r['track']==x['g'] and r['owner']==k for r in d['jobs']),k
assert {r['id'] for r in d['photos']}==set(range(1,58))
print(len(d['jobs']),len(d['teams']),len(d['audit']),len(d['impact']),len(d['pairs']))
print('counts and hashes verified')
for t in ['balF1 balF2','fDr fDreverse','d2','e1','n1','m1']:
 a,b=[statistics.mean([r['w']['1000'][0] for r in d['runs']if r['block'] in t.split() and r['letter']==letter])for letter in 'AB']
 print(t,round(a,3),round(b,3),round(100*(b-a)/a,2))
check="""<script>(async()=>{
try {
let checks=0;
const click=t=>{if(!t)throw 'not found';t.click();checks++};
for(let r of ['flight','image','team','chip','sources','home','flight']){click(document.querySelector('nav a[href="#'+r+'"]'));if(current!==r)throw 'nav'}
for(let g of ['f','solar','base']){
 go('flight/'+g);
 for(let cut of [0,500,1000,2000]){click(document.querySelector('[data-key="cut"][data-value="'+cut+'"]'));if(g!=='base')for(let i=0;i<5;i++){click(document.querySelector('[data-key="metric"][data-value="'+i+'"]'));if(/NaN|undefined|Infinity/.test(app.textContent))throw 'metric'}}
}
for(let b of blocks){go('flight/log/'+b);for(let i in getRuns(b)){click(document.querySelector('[data-key="launch"][data-value="'+i+'"]'));if(!$('tip').textContent.includes('间隔'))throw 'trace'}}
go('sources/edits');for(let m of ['material','intentional_edit','restoration']){state.mode=m;filtered('edits');if(document.querySelectorAll('tbody tr').length!==(m==='restoration'?72:96))throw 'edits'}
go('sources/archive');await loadDocs();$('query').value='不补组';$('query').oninput({target:$('query')});let p=D.audit.find(([f])=>f.endsWith('STOP-07.md'))[0];await openDoc(p);if(!$('raw').textContent.includes('停测'))throw 'archive';$('reader').close();go('home');
console.log('OK '+checks+' clicks, '+blocks.length+' blocks, archive and edit filters');
}catch(e){console.error(String(e))}
})();</script>"""
Path('threadcheck.html').write_text(Path('inline.html').read_text().replace('</body>',check+'</body>'))
