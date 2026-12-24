from prepare import *
def main():
 src=read(Path(__file__).with_name('summary.in.html')).decode()
 data=json.loads(read(E/'core.json','add90ea711674e82c6cf7d4933b981522e6a9ef07f350eeb49f44ae7f6313728'))
 win={(a['name'],a['window']):a for a in data['windows']}
 a=[]
 for k,label in [('port','港铁'),('town','老城'),('dome','绿穹顶'),('lake','诺拉湖'),('east','东岸'),('roof','越顶')]:
  r={'label':label}
  for m,f,top in [('fps','fps',60),('gpu','med_gpu',60),('p99','p99',45)]:
   r[m]=[win[x,k][f]for x in ('02-f','09-f')]
   assert all(0<z<=top for z in r[m])
  a.append(r)
 out=src.replace('@@ROWS@@',json.dumps(a,ensure_ascii=False,separators=(',',':')))
 assert '@@'not in out and '<script>' in out
 subprocess.run(['node','--check'],input=out.split('<script>')[1].split('</script>')[0].encode(),check=True)
 if sys.argv[1:]==['final']:output(P/'summary.html',out.encode())
 elif sys.argv[1:]==[]:
  (D/'tmp/summary.html').write_text(out)
  test=out.replace('</script>',"""
for(let b of document.querySelectorAll('button')){
 b.click();let h=document.documentElement.scrollWidth;
 if(!b.matches('[aria-pressed=true]')||h>innerWidth||document.querySelectorAll('.row').length!==6||document.querySelectorAll('.bar').length!==12)throw Error('invalid '+h);
 console.log(b.dataset.k+' '+document.querySelectorAll('.value')[1].textContent+' '+h+'x'+document.body.offsetHeight);
}
</script>""")
  (D/'tmp/summary-qa.html').write_text(test)
 else:raise ValueError(sys.argv)
if __name__=='__main__':main()
