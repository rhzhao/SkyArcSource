"""Match anonymous reviews to frozen scene keys and count changed pixels only once per coordinate."""
from collect import *
from PIL import Image
import numpy as np, re
def check(k):
    base=P/f'R{k}'
    keys=rows(base/'key.csv')
    records=[]
    blind_reviewers=[]
    manifest=P/f'blind/R{k}/manifest.csv'
    for reviewer in ['G1','G2','G3']:
        report=P/f'review/{reviewer}/R{k}/report.md'
        text=report.read_text()
        require(sha(manifest) in text and re.search(r"(?<![0-9])"+str(len(keys))+r"\s*(?:张|份|幅|个|件|/)",text),'review count or fingerprint '+reviewer)
        blind_reviewers.append(f"- [{reviewer} 审查]({report}) · SHA-256 `{sha(report)[:16]}`")
    for scene in dict.fromkeys(x['scene']for x in keys):
        group=[x for x in keys if x['scene']==scene]
        f,=[r for r in group if r['arm']=='F']
        rgba=np.asarray(Image.open(f['original']),dtype=np.int16)
        mask=np.zeros(rgba.shape[:2],np.uint8)
        changes=0
        for q in group:
            require(q['sha']==sha(Path(q['original']))==sha(manifest.parent/q['label']),'source')
            if q['sha']==f['sha']:continue
            px=np.asarray(Image.open(q['original']),dtype=np.int16)
            d=np.abs(px-rgba).max(axis=2).astype(np.uint8)
            mask=np.maximum(mask,d)
            changes+=int((d>0).sum())
        records.append(dict(scene=scene,day='白天' if f['period']=='0' else '黄昏',nora=f["nora"],slots='、'.join(t['slot']+'='+t['arm']for t in group),files=len(group),different_files=len(set(i['sha']for i in group)),arms_total=changes,different_pixels=int((mask>0).sum()),peak=int(mask.max()),over5=int((mask>5).sum()),atleast10=int((mask>=10).sum())))
    dest=base/'blind-total.csv'
    if not dest.exists():output(dest,records)
    require(rows(dest)==[{k:str(v) for k,v in h.items()}for h in records],'blind-total changed')
    v=sum(x['different_pixels']for x in records)
    t=sum(x['arms_total']for x in records)
    lines=[f'# 第 {k} 轮 · 逐号盲审核对',f"收件 {len(keys)} 张，分 {len(records)} 组。先核对匿名文件和原件，再用每号对应的旧 F 计算各方案差异。以相同机位、相同坐标为一处，在有多份改图时取最大的通道差。各方案分算共 {t:,} 个记录，去重后 {v:,} 个位置。不同机位之间各自计数。最大通道差 {max(x['peak'] for x in records)} 级。表中 X、Y、Z、W 是各号单独打乱的标识。",f"清单 SHA-256 `{sha(manifest)}`。未追加本轮未拍的照片。","\n".join(blind_reviewers)]
    table=['|编号|时段|匿名对应|原图张数|不同文件|差点位置|最大通道差|超过 5 级|','|---|---|---|---|---|---|---|---|']
    for r in records:
        table.append('| '+' | '.join(str(r[t])for t in ['scene','day','slots','files','different_files','different_pixels','peak','over5'])+' |')
    lines.append('\n'.join(table))
    lines.append('仅有单点静帧，不能证明中间帧不闪烁、遮挡物移动后所见背景正确、像素命中身份一致或未录入的界面。超出画面的对象、其他路线和其他天气均未覆盖。')
    doc='\n\n'.join(lines)+'\n'
    p=base/'unblinded.md'
    if p.exists():require(doc==p.read_text(),'report changed')
    else:p.write_text(doc)
    print(k,len(keys),t,v)
    return records
if __name__=='__main__':
    for k in sys.argv[1:]:check(int(k))
