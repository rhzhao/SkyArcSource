from pathlib import Path
import os,re,csv,json,html
D=Path(os.environ['D']);out=Path(os.environ['DEL'])
reviews=D/'reviews'
notes={f'{i:02d}':[] for i in range(1,57)}
def readmd(f):return (reviews/(f+'.md')).read_text().splitlines()
for line in readmd('astra-light'):
 if line.startswith('| ['):
    idx=line[3:5]
    notes[idx].append(['Astra 6.3 · 光影与水面',line.split('|')[-2].strip()])
for line in readmd('astra-city'):
 if line.startswith('| **') and line[4:6].isdigit():
    notes[line[4:6]].append(['Astra 6.3 · 建筑与街区',line.split('|')[-2].strip()])
t=[]
for line in readmd('astra-terrain'):
 if line.startswith('### '):t=re.findall(r'\d\d',line.split('　')[0])
 if line.startswith('## '):t=[]
 if t and line.startswith('- **'):
    for i in t:
        notes[i].append(['Astra 6.3 · 地形与机体 · 同机位四时段',line[2:].replace('**','')])
for line in readmd('opus-visual'):
 if not line.startswith('| ') or not line[2:4].isdigit():continue
 a=[c.strip() for c in line.strip('|').split('|')]
 v=a[1]+'。'+a[2]+('。192 暮光下，'+a[3] if a[0][:2] in ['29','34','35','39'] else '')
 notes[a[0][:2]].append(['Opus 5.5 · 局部观察',v.rstrip('。')+'。'])
for i in notes:
 notes[i]=[[a,b.split("可请 04")[0].strip().replace('分布不同：188 更密','分布看上去不同，188 更密')] for a,b in notes[i]]
for idx in notes:
 assert notes[idx] and '光影' in notes[idx][0][0]
 for line in notes[idx]:
    line[1]=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',line[1])
    assert '<' not in line[1] and '/Volumes/' not in line[1],line
for idx in ('07','21','35','49'):
 notes[idx].insert(0,['同尺寸核对','同一区域的 159 与 188 等像素直出，07 中景有 54,904 个像素差超过 8 级，49 夜间只有 105 个。夜间小窗灯的分布看起来有疏密变化，但同像素结果与资产哈希不支持改了楼体或整体窗灯布局。'])
for idx in ('09','23','37','51'):
 notes[idx].insert(0,['水面网格复算','主瀑布右侧的短线在 2853×2007 原图的 x=176–180、y=1532–1574 附近。几何复算显示，76 个采样点处水面比山壁更靠近相机，中位距离差 0.195 米。白天、黄昏和第三时段均可见，夜间亮度低。是否符合美术意图仍待判定。'])
notes['06'].insert(0,['投影复算','159 的住宅投影更宽。草地 1,798 个点和铺装等 407 个点在 188 手机三角形里均未命中。补入第 2 类几何后，离线复算恢复这些遮挡。点“投影复算”查看。'])
notes['40'].insert(0,['投影复算','左侧体育馆外，159 的矩形暗边与遮挡盒边界吻合。188 暗边较弱，其位置与真实三角形轮廓更接近。192 已没有太阳直射。'])
with (out/'data/observations.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['id','review','observation'])
 for i,v in notes.items():
    for a,b in v:w.writerow([i,a,b])
print(sum(map(len,notes.values())),'notes',len(notes))
