"""Independent per-pose audit and readable description. Does not estimate displayed FPS."""
from common import *
from statistics import median
from itertools import groupby
from collections import defaultdict,Counter
from math import isclose
def main(write):
 d=D/'images/b221/tierCost1'
 a=load(d/'audit.json')
 require(all(sha(d/k)==v for k,v in a['files'].items()) and sha(D/'reviews/measure/native-images.md')==a['recipe'],'receipt')
 f=rows(d/'frames.csv');w=rows(d/'windows.csv');rs=rows(d/'runs.csv');m=rows(d/'matched.csv')
 require(len(rs)==8 and len(f)==8*690 and len(m)==2*690,'samples')
 require({(r['heat'],r['power']) for r in rs}=={('2','3')} and ''.join(r['q']for r in rs)=='21121221','order')
 by_pose=defaultdict(list)
 for r in f:
  i=rs[int(r['sequence'])-1]
  require((r['run'],r['period'],r['q'],r['thermal'],r['power'])==(i['run'],i['p'],i['q'],i['heat'],i['power']),'metadata')
  by_pose[r['period'],r['formal']].append(r)
 require(len(by_pose)==1380,'duplicate')
 for r in m:
  v=by_pose.pop((r['period'],r['index']));require(len(v)==4 and {x['pose'] for x in v}=={r['pose']},'pose')
  require(int(r['quiet'])==all(not int(z[k])for z in v for k in ('uploads','pending','charged')),'bad subset')
  for key in ('gpu','main_f','main_v','mirror_f','mirror_v'):
   one,two=[[float(j[key]) for j in v if j['q']==str(q)]for q in (1,2)]
   require(len(one)==len(two)==2 and isclose(sum(two)/2-sum(one)/2,float(r[key+'_delta']),abs_tol=1e-6),'pose diff')
   if int(r['index'])>=0 and key in ('gpu','main_f'):require(min([sum(two)-sum(one)])>0,'sign')
 require(not by_pose,'unpaired')
 for item in w:
  vals=[x for x in m if x['period']==item['period'] and int(item['first'])<=int(x['index'])<=int(item['last']) and (item['stratum']=='all' or x[item['stratum']]=='1')]
  require(len(vals)==int(item['n'])and item['same_conditions']=='1','coverage')
  if vals:
   for k in ('gpu_q1','gpu_q2','gpu_delta','gpu_q1_spread','gpu_q2_spread','main_f_delta'):
    require(isclose(median(float(x[k])for x in vals),float(item[k]),abs_tol=1e-6),'window')
 index={(r['period'],r['window'],r['stratum']):r for r in w}
 lines=['# 221c 原版两档的 GPU 成本分解','',now()+'。原始取件位于 frames/b221/images/stageTiers1，核对表位于 images/b221/tierCost1。按 native-images.md 的追加方案，从原始分项表复算 5520 行，日昏各 60 个预滚和 630 个正式姿态，每姿态四次。黄昏按原生、均衡、均衡、原生，白天按均衡、原生、原生、均衡。八趟均为热级 2、电源码 3，硬件 RT 开启，原日照 A。','','均衡为 1536×1081 后空间超分到 2853×2007，白天用库 2，黄昏库 3。原生全程 2853×2007，用硬件库 1，空间超分关闭。差值按同姿态两次原生均值减两次均衡均值，再按窗口取中位数。两列单档时间各取中位数，二者直接相减可能不等于配对差。主片元计时和整帧可能重叠，不相加。清静子集要求四个槽均无上传、记账和流送待办。','','|时段|窗口|两档同上传 / 总姿态|均衡 GPU ms|原生 GPU ms|配对差 ms|主片元差 ms|清静样本|清静 GPU 差 ms|','|---|---|---:|---:|---:|---:|---:|---:|---:|']
 def fmt(r,k):return ('%.2f'%float(r[k]) if r.get(k) else '—')
 for p,label in [('0','白天'),('1','黄昏')]:
  for name,cn in [('opening','首 30 姿态'),('port','港铁'),('oldtown','老城'),('dome','穹顶'),('lake','湖心'),('east','东岸'),('roof','越顶'),('all','全程')]:
   g,h,j=[index[p,name,key]for key in ('all','same_upload','quiet')]
   lines.append('|'+ '|'.join([label,cn,h['n']+' / '+g['total'],*(fmt(g,key)for key in ('gpu_q1','gpu_q2','gpu_delta','main_f_delta')),j['n'],fmt(j,'gpu_delta')])+'|')
 lines+=['','两时段各 630 个正式姿态的两次原生 GPU 平均耗时都高于均衡，主片元也是如此。在穹顶和东岸，剔除四槽中任一有上传或待办的姿态，差值仍接近全样本。主片元值得先查。黄昏首 30 姿态原生同档两次的绝对差中位数达 25.47 ms，高于两档配对差 16.00 ms，不能据此排序启动开销。','','这组只能描述两种完整配置。库、内部像素数和空间超分同时改变，单项归因不成立。着色器诊断按固定姿态前进，不能据此换算 FPS。照片对照见 reviews/Q4-disclose.md，真实上屏取独立航程。']
 print(*[x for x in lines if '穹顶|' in x or '东岸|' in x or '全程|' in x],sep='\n')
 if write:
  with (D/'reviews/measure/tiers-221.md').open('x')as z:z.write('\n'.join(lines)+'\n')
if __name__=='__main__':main(sys.argv[1:]==['--seal'])
