"""AppleShaderCycle trial register for this experiment. Its A/A entries never count as S measurements."""
from score225 import *
import csv
def trial_table(t):
    with (S/'bench/render013/shader-trials.csv').open() as f:
        columns=next(csv.reader(f))
    require(len(columns)==37 and len(set(columns))==37,'trial header')
    signed=load(devroot/'receipt.json')
    package=load(cert)
    blocks=[]
    for g in t['groups']:
        block=g['block']
        rows_=[r for r in t['runs']if r['block']==block]
        pair=next((r for r in t['paired']if r['block']==block and r['cut_ms']==1000),None)
        noise=[r for r in t['paired']if r['eligible'] and r['kind']=='null' and r['cut_ms']==1000 and all(r[k]==g[k]for k in ['quality','period','heat','power','content'])]
        limit=max(abs(z['improve_fps'])for z in noise)if len({z['order']for z in noise})==2 else None
        comparable=g['eligible']
        if comparable:
            require(pair is not None and len(rows_)==4,'register missing entries')
            a,d=[fmean(r['fps']for r in rows_ if r['letter']==letter) for letter in 'AB']
            require(abs((d-a)-pair['improve_fps'])<1e-10,'register sign')
        flag='可作同条件描述'if comparable else '排除 '+g['issues']
        if g['warning']:flag+='，标尺告警或未齐'
        if limit is None:flag+='，该条件同码两序不齐'
        pos='|'.join(str(nr/z['folder'])for z in rows_)
        occ='|'.join(z['heat']+'/'+z['power']for z in rows_)
        roles=''.join(z['arm']for z in rows_)
        q=g['quality'];p=g['period']
        vals=['Solar07-B225',g['block'].split('-')[1],'iPhone Duo 太阳阴影',
              ('A 与 07'if g['kind']=='test'else 'A 与 A')+'，供电与热态另列',
              str(L/'source/source.sha256'),'Apple A20 Pro GPU','iOS 27.3 (24C69)',
              'Rust Apple 原生 Release，Metal，见 '+str(H/'logs/ios-b225.log'),
              package['source']+'|'+signed['signed_exe'],
              '均衡 1536×1081 → 2853×2007' if q==1 else '原生 2853×2007',
              '硬件光追 + MetalFX' if q==1 else '硬件光追，超分关闭',
              ('白天','黄昏')[p],'Nora 01–05 连续航程','Arc07 天气 0，独立重启，预滚 2 s',
              block,g['order']+' 实际 '+roles,occ+'（逐趟热码/电码）','t ≥ 1 s 实际呈现 FPS','FPS',
              '07 限 768 MiB，含 8 MiB 预留'if g['kind']=='test'else '未开启 07',pos,
              a if comparable else None,d if comparable else None,(d-a)if comparable else None,
              g['edge_drift']*100 if g['edge_drift']is not None else None,
              limit if comparable else None,flag,
              str(L/'stage-summary.csv')+' 独立诊断，非本组' if q==1 and any(outdir.glob('pass1'+str(p)+'-*.json')) else '未采',
              str(L/'windows.csv'),str(L/'runs.csv'),str(L/'visual.csv')+'，另组拍摄，无连续视频',
              str(L/'device-runs.csv'),str(H/'review'),'保留 A，仅固定世界',
              str(L/'single-controls.csv'),'热编辑与恢复、换向、全时段认证、稳态全驻留','主线程']
        require(len(vals)==len(columns),'mapping')
        blocks.append(dict(zip(columns,vals)))
    return {'shader-trials':blocks}
if __name__=='__main__':
    table=trial_table(run())['shader-trials']
    print(len(table),'blocks',len(table[0]),'columns')
