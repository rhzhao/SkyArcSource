"""Non-destructive check of returned labels, source files, hashes, and blind assessments."""
import csv,hashlib
from pathlib import Path
M=Path(__file__).resolve().parents[1]
A=M/'analysis';Q=M/'quality';B=Q/'blind'
P=M.parents[2]/'Deliveries/Arc07-Mac-Materials'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def get(p):
 with p.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
 assert [r['id'] for r in rows]==[f'{i:02d}'for i in range(1,39)],p
 return {r['id']:r for r in rows}
def assessment(s):
 if s.startswith('左图'):return 'L'
 if s.startswith('右图'):return 'R'
 assert s in ('左右未见差异','未辨轮廓或尺度损失，稀疏点未提供单侧优劣依据','未辨出影响场景辨识的左右差'),s
 return '—'
def check(check_images):
 key=get(A/'panel-key.csv'); cards=get(B/'index.csv')
 g1,g2,g3=[get(Q/f'g{i}'/'review.csv')for i in [1,2,3]]
 seen={};r=[]
 assert {i+key[i]['trial_side'] for i in key if key[i]['tag'] in ('AP','XN','a_R2Eneg')}=={'05L','08R','24L'}
 for i,t in key.items():
  a,b,c=g1[i],g2[i],g3[i]
  assert all(t[k]==v for k,v in cards[i].items())
  for ans in (a,b,c):
   assert ans['period']==t['period'] and float(ans['time_sec'])==float(t['time_sec'])
   for s in 'LR':
    assert Path(ans[s]).name==t[s]==i+'-'+s+'.png'
    assert ans.get(s+'_sha256',ans.get('sha256_'+s))==t[s+'_sha256']
  if check_images:
   from PIL import Image
   for s in 'LR':
    f=B/t[s];assert sha(f)==t[s+'_sha256']
    ref=Path(t['trial_path'] if t['trial_side']==s else t['F_path'])
    with Image.open(f) as im:
     assert im.size==(1536,1081) and im.mode=='RGBA'
     assert im.tobytes('raw','BGRA')==ref.read_bytes()
  assert int(t['pixels'])==int(a['changed_rgb_px'])==int(b['变化像素'])==int(c['changed_rgb_px'])
  assert int(t['peak'])==int(a['max_channel_abs'])==int(b['最大通道差'])==int(c['rgb_abs_max'])
  assert int(t['n32'])==int(b['通道差至少32像素'])
  if t['tag'] in ('AP','XN','a_R2Eneg'):assert a['largest_component_px']=='' and b['最大8邻接块_px']=='未计'
  else:assert int(a['largest_component_px'])==int(b['最大8邻接块_px'])
  u=tuple(sorted((t['L_sha256'],t['R_sha256'])))
  old=seen.get(u,'');seen.setdefault(u,i)
  labels=(assessment(a['impact']),{'左':'L','右':'R','无可辨异常':'—'}[b['可见异常侧']],assessment(c['visual_impact']))
  fault=t['tag'] in ('AP','XN','a_R2Eneg')
  truth=t['trial_side'] if fault else '—'
  assert labels==(truth,)*3,(i,labels,truth)
  r.append({**t,'first':old,'calibration':int(fault),'largest8':a['largest_component_px'],'G1':labels[0],'G2':labels[1],'G3':labels[2],'geometry':a['visual_left_vs_right'],'shade':b['首轮目视依据'],'scene':c['visual_L_vs_R'],'shared':b['共通观感'],'limit':c['limits']})
 print('ids',len(r),'unique',len(seen),'repeat',[(t['id'],t['first'])for t in r if t['first']])
 probed=[t for t in r if not t['calibration'] and int(t['pixels'])]
 print('identical',sum(int(t['pixels'])==0 for t in r),'deltas',len(probed),'unique deltas',sum(not x['first'] for x in probed),'largest8',max(int(x['largest8'])for x in probed))
 if not check_images:return
 with (A/'blind-resolved.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=r[0]);w.writeheader();w.writerows(r)
 body=f"""# Arc07 · 盲评揭晓

**三组独立评审均找到了 05 左、08 右、24 左的刻意故障。** 这三幅分别是品红材质标记、缺少着色和夸张的误差标记。其余 35 对中，23 对逐像素相同，12 对有差点。三组都没有指出可靠的单侧画质劣化。这些是代理的盲评结果，尚未经你本人复评。

每侧均为 Mac 原生离屏输出，1536 × 1081。先收回三个独立记录，再按图号和完整文件摘要对齐。76 张图已解码并与原始 BGRA 数据逐字节核对。按完整画面对去重剩 33 对，其中 11 对为正常的小变化。故障对照验证了明显问题可被发现，没有标定最小可见差。正常有变化的图每张 8–242 个差点，单通道最大 39 级，最大连续区域为 {max(int(x['largest8'])for x in probed)} 像素。这里给出样本范围，不能作通用容忍阈值。整套运动读回另有比本题单更强的差异。

**样本如何选取**　包含同码复画、已知差点较多或峰值较高的帧、固定机位及两段各 6 帧的连续画面。27–32 是白天东岸，33–38 是黄昏老城。短段没有覆盖整段航线的闪烁或上屏节奏。尤其 33–38 的 X2 原图完全相同，不能用这六对替黄昏其他帧作判断。没有菜单和 HUD。整幅图相同也可能是不同方案在该帧得出了同样结果。

**共同问题**　公园树下的投影难辨，楼群亮暗层次和远楼水中硬边仍值得看。没有一项试验专为修复这三点改画面。保留原有树影、背光与水面反馈，不能根据左右图相似就说它们已经改善。

[几何和层次]({Q}/g1/report.md) · [投影、受光和水面]({Q}/g2/report.md) · [连续画面和界面]({Q}/g3/report.md) · [原题]({B}/index.csv) · [逐题证据]({A}/blind-resolved.csv)

## 逐题原图

按固定编号先左后右。对照为同一可执行文件中相同姿态的旧 F。差点为至少一个通道不同的像素数，峰值为单通道最大绝对差。重复栏以完整图对第一次出现的编号为准。

| 图号 | 左图 | 右图 | 时段 | 候选或复画 | 所在侧 | 差点 | 峰值 | 三组均指出的异常侧 | 重复 |
|---|---|---|---|---|---|---:|---:|---|---|
"""
 for t in r:
  links=' | '.join(f"[{t[s]}]({B}/{t[s]})"for s in 'LR')
  tag=t['tag']+(' 故障' if t['calibration'] else ' 复画' if t['tag'] in ('F','XF') else '')
  body+=f"| {t['id']} | {links} | {t['period']} | {tag} | {t['trial_side']} | {int(t['pixels']):,} | {t['peak']} | {t['G1']} | {t['first'] or '—'} |\n"
 (P/'画面复核.md').write_text(body)
if __name__=='__main__':
 import sys
 check('--images' in sys.argv)
