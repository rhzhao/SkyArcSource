import csv,os,sys
L=os.environ['L']
def q(v,p): v=sorted(v); return v[min(len(v)-1,int(p*len(v)))]
for r in sys.argv[1:]:
    rows=list(csv.DictReader(open(f'{L}/runs/{r}/live.csv')))
    n=len(rows)
    done=next((i for i,x in enumerate(rows) if x['pages']=='23'),None)
    parts=[(0,n//2),(n//2,n)] if done is None or done<30 or n-done<30 else [(0,done),(done,n)]
    print(r,'all ready at',None if done is None else round(done/60,2),'s; first at',next((round(i/60,2) for i,x in enumerate(rows) if x['pages']!='0'),None))
    for a,b in parts+[(0,n)]:
        x=rows[a:b]; f=lambda k:[float(i[k]) for i in x]
        print('  %4d-%4d gpu p50 %.2f p99 %.2f max %.2f | cpu p50 %.2f p99 %.2f max %.2f | late max %.2f n>2ms %d | publish max %.2f tris %.2fM'%(a,b,q(f('gpu_ms'),.5),q(f('gpu_ms'),.99),max(f('gpu_ms')),q(f('encode_ms'),.5),q(f('encode_ms'),.99),max(f('encode_ms')),max(f('late_ms')),sum(i>2 for i in f('late_ms')),max(f('publish_ms')),f('main_tris')[-1]/1e6))
