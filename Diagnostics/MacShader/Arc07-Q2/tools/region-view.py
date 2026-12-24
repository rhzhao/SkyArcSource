from pathlib import Path
import json,csv
m=Path(__file__).resolve().parents[1]
desc=[
('seqx','XD','延迟照明','首批老城省时，末段变慢。复查未通过，白天第 329 帧远楼有亮差。'),
('repx','XD','延迟复查','全程未通过。白天旧 F 波动 1.591 ms。黄昏正序旧 F 从 10.053 跳至 9.394 ms，反序也未过线。'),
('seqx','X2','延迟合并','白天全程读数最大。晴黄昏东岸变慢，100 个像素变化。此版未单独复查。'),
('repa','a_W1','单一宽版','21 页共用一份着色器。仅白天保留研究资格。东岸有单帧尖峰，晴黄昏全程两序 P99 都变慢。'),
('repa','a_R2C','建筑三类','复查批。9 页分类，其余保留 F。对 21 页宽版没有稳定优势。'),
('seqb','B1','合并受光','白天旧 F 自身波动达 1.221 ms。两时段均未证实全程收益。'),
('seqc','C2','玻璃省算','保留最近命中和求交顺序。只跳过部分零权重计算。'),
('seqd','DB','背光省算','背光玻璃省去部分阴影射线和噪声。没有调整亮度。'),
('seqa','a_R2C','三类首测','白天同版旧 F 波动较大，另做独立复查。'),
('seqa','a_W1','宽版首测','白天同版旧 F 波动较大，另做独立复查。'),
('seqwide','A1','宽版单库','与 a_W1 使用相同着色器，接入方式不同。'),
('seqwide','a_P1','固定常量','只固定立面部件号，不删除材质分支。'),
('seqwide','a_W1','宽版多槽','单独比较宽版接入。A1 与这一版不能算成两种算法。'),
('seqx','X1','解算改写','调整延迟照明的解算过程，相对 XD 未稳定胜出。'),
('repx','X1','解算复查','完整保留第二批结果，未重算第一批基准。'),
('seqxi','XI','前向改写','独立前向程序，只与本程序的 F 对照。'),
('seqxi','XI2','前向合并','在前向路径合并出口和复用窗内天空。未证实两时段收益。'),
('seqb','Bm','六页合并','白天反序旧 F 从 11.318 跳至 10.143 ms，Bm 实测 10.165 ms。东岸读图未激活。'),
('seqb','W1','墙面合并','只改墙面。与 A 组宽版 a_W1 不同。'),
('seqd','DR','省阴影查询','背光玻璃只省部分阴影射线。'),
('seqd','DN','省噪声','背光玻璃只省部分噪声计算。')]
fields='ref mean_gpu saved up down noise screen strict_noise abs_screen P99_saved'.split()
R=list(csv.DictReader((m/'analysis/mac-compare.csv').open()))
I={(e['batch'],e['tag'],e['zone']):{k:float(e[k]) for k in fields} for e in R}
assert len(I)==len(R)==210 and all(e['role']=='candidate' for e in R)
data=[dict(key=k,tag=t,label=l,note=n,z={z:[I.pop((k+str(i),t,z)) for i in (0,1)] for z in ['all','old','lake','east','tail']})for k,t,l,n in desc]
assert not I
for key,tag,i,direction in [('repx','XD',1,'up'),('seqb','Bm',0,'down')]:
    entry=next(r for r in data if r['key']==key and r['tag']==tag)['z']['all'][i]
    assert not entry['screen'] and not entry['abs_screen']
    entry['discard']=direction
    for k in ('saved','ref','mean_gpu','P99_saved'):
        entry[k]=None
frag=(m/'tools/region-view.html').read_text().replace('__DATA__',json.dumps(data,ensure_ascii=False,separators=(',',':')))
p=Path('./outputs/arc07-mac-gpu-compare.html')
p.write_text(frag)
dest=Path('/Volumes/SkyArcStorage/Deliveries/Arc07-Mac-Materials/分区比较.html')
dest.write_text('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Arc07 · 分区比较</title><style>:root{color-scheme:light dark}body{margin:0}</style></head><body>'+frag+'</body></html>')
print(len(frag),len(data),dest)
