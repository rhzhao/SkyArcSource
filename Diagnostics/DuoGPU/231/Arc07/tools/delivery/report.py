"""Publish only the approved archival data set. All numbers in the tables are read back from evidence."""
from prepare import *
import re,records
from urllib.parse import urlsplit,unquote
source=Path(__file__).with_name('report.in.md')
H=Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230')
def table(head,data):
 n=len(head)
 assert data and all(len(a)==n for a in data)
 return '\n'.join('| '+' | '.join(str(a)for a in r)+' |'for r in [head,['---']*n,*data])
def check(t,final):
 assert not re.search(r'@[A-Z]+@',t)
 assert '；' not in t
 a=re.findall(r'\]\(([^)]+)\)',t)
 for url in a:
  f=Path(unquote(urlsplit(url).path))
  if not final and f in (P/'index.html',D/'archive/verification.md'):continue
  assert f.is_absolute() and f.is_file(),f
 for lin in t.splitlines():
  if lin.startswith('|'):
   if lin.startswith('| ---'):continue
   assert lin.count('|')>=4 and lin.endswith('|'),lin
 print(len(a),'links checked;',len(t),'characters')
def make(final=False):
 def csv(name):return rows(read(E/(name+'.csv')))
 doc=read(source).decode()
 def sub(a,b):
  nonlocal doc
  assert doc.count('@'+a+'@')==1
  doc=doc.replace('@'+a+'@',b)
 data=json.loads(read(E/'core.json','add90ea711674e82c6cf7d4933b981522e6a9ef07f350eeb49f44ae7f6313728'))
 ref=['02-f','09-f']
 win={(a['name'],a['window']):a for a in data['windows']}
 cuts={(a['name'],a['cut_ms']):a for a in data['cuts']}
 def pair(d,k,what,dec=None):
  a=[d[n,k][what]for n in ref]
  return ' / '.join(str(i)if dec is None else f'{i:.{dec}f}'for i in a)
 a=[]
 for t in [0,500,1000,2000]:
  a.append([['全程','≥ 0.5 秒','**≥ 1 秒**','','≥ 2 秒'][t//500],pair(cuts,t,'frames'),pair(cuts,t,'fps',3),pair(cuts,t,'p95_ms',3),pair(cuts,t,'p99_ms',3),pair(cuts,t,'worst')])
 sub('CUTS',table(['截点　02 / 09','呈现帧','FPS','P95 ms','P99 ms','最慢秒帧数'],a))
 routes=[('port','港铁'),('town','老城'),('dome','绿穹顶'),('lake','诺拉湖'),('east','东岸 CBD'),('roof','越顶'),('low','低空'),('away','远离')]
 sub('ROUTE',table(['分区　02 / 09','实际 FPS','P99 ms','GPU 命令中位 ms'],[[v,pair(win,k,'fps',2),pair(win,k,'p99',3),pair(win,k,'med_gpu',3)]for k,v in routes]))
 codes={'f':'旧 F','facade-color':'常量立面色','half-blocks':'保留半数地块','wall-constant':'墙面常量','facade-no-rt':'立面查询固定响应','no-planar':'关闭平面倒影','color-half':'常量色＋半地块'}
 tr={r['name']:r for r in data['trials']}
 a=[]
 for v in data['ledger']:
  n=v['name'];start=v['start'][11:19];i=n[:2]
  name={'10':'旧 F 独立轨迹','11':'无参数普通启动'}.get(i)or codes[v['mode']]
  if n not in tr:
   a.append([i,start,name,'0 → 1'if i in ('01','08')else'—','—','—',{'10':'仅定位','11':'恢复 A'}.get(i,'整趟排除')])
  else:
   s=win[n,'town']
   a.append([i,start,name,tr[n]['thermal'],f"{s['fps']:.3f}",f"{s['med_gpu']:.3f}",f"{s['uploads']} 笔上传"])
 sub('LAUNCHES',table(['号','PST','改动','热态码','老城 FPS','老城 GPU 中位 ms','老城记录或处置'],a))
 labels={'P1A':'P1A 定点','P1B':'P1B 定点','TILE':'按地块切段','229-FT':'历史 FT','HLP5':'HLP 五定点','F-repeat':'F 定点重画','F-motion':'F 连续重画','HLP-motion':'HLP 连续帧'}
 a=csv('blind-series')
 assert sum(int(k['pixels']) for k in a)==4212
 sub('BLIND',table(['来源','图对','有差异的图对','差点合计'],[[labels[l['test']],l['pairs'],l['different'],l['pixels']]for l in a]))
 a=csv('display-files')
 desc=['575 主色','575 后处理','322 主色','322 后处理','558 反射记录对应主色']
 body=[]
 for i,r in enumerate(json.loads(read(E/'display.json'))[-5:]):
  n=i+271;lr=a[2*(n-1):2*n]
  assert int(r['id'])==n and [z['png']for z in lr]==[f'originals/{n}-{s}.png'for s in 'LR']
  body.append([str(n),desc[i],*[f"[{n}-{z['side']} 第 {int(z['rep'])+1} 遍]({P/z['png']})"for z in lr],r['count'],r['peak']])
 sub('PLATES',table(['编号','定位图','左图','右图','差点','最大通道差'],body))
 b=[]
 for g,group,team in records.teams:
  for ex in team:
   role,name,owner,desc,*files=ex
   b.append([f'[{role} · {name}]({D/files[0]})',owner,desc])
 assert len(b)==23
 sub('TEAMS',table(['职责与原件','执行或复核','结果与限制'],b))
 for key,path in [('P',P),('D',D),('H',H)]:doc=doc.replace('@'+key+'@',str(path))
 check(doc,final)
 return doc
if __name__=='__main__':
 m=sys.argv[1:]
 assert m in [[],['final'],['check']]
 t=make(m==['check'])
 if m==['final']:output(P/'report.md',t.encode())
 elif m==['check']:assert read(P/'report.md')==t.encode()
 else:(D/'tmp/report.md').write_text(t)

