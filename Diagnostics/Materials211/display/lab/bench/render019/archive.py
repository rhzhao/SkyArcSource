"""Offline index of immutable experimental inputs and four-slot pairs."""
from collections import defaultdict

import json
import csv
import hashlib

from evidence import DEST, HERE, X, read, write, summarize

def paired(a, b):
    if len(a) != len(b):
        raise ValueError((len(a), len(b)))
    return zip(a,b)


MAC = "primary shock night focus focusF focusAir splitTime onlyTime confirmTime".split()
TERMS = dict(paired("ASGWIHBCVDFPUNRTKYEXJLMOQZ", [
    "原管线空对照","建筑太阳求交","玻璃反射","海面反射","间接光四方向","半精度颜色",
    "三点高度插值","天空云","凝结云","双条件固定","单函数常量","夜间判断","时段位",
    "两个夜间材质分支","主地形","主建筑","海面","倒影","树","主地形建筑树",
    "不绘主建筑","不绘主树","无倒影","局部灯光隔离","无凝结云","重编原库"
]))
TERMS.update(dict(paired("123456789",[
    "地形双常量","延后天空光照","缩小激波计算范围","细地形双常量","山脊双常量",
    "细地形夜间材质","细地形夜间判断","细地形时段位","山脊时段位"
])))
PERIODS = ("白天","黄昏","落日","夜间")


def image_table():
    out=[]
    for batch in sorted(X.glob('*/diff.csv')):
        if not (batch.parent/'raw.csv').exists():
            continue
        arms=defaultdict(list)
        for row in read(batch):
            arms[row['arm']].append(row)
        for arm,group in sorted(arms.items()):
            out.append(dict(batch=batch.parent.name,arm=arm,images=len(group),
                changed_frames=sum(int(r['changed'])>0 for r in group),
                changed=sum(int(r['changed']) for r in group),peak=max(int(r['peak']) for r in group),
                gt8=sum(int(r['gt8']) for r in group),outside=sum(int(r['outside']) for r in group)))
    write(DEST/'mac-images.csv',out)


def ledger():
    rows, _ = summarize()
    hashes = {p.stem:hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted((X/'variants').glob('*.metal'))}
    with (HERE.parent/'render013'/'shader-trials.csv').open() as f:
        header=next(csv.reader(f))
    archive=[]
    def add(batch,rep,i,arm,order,heat,metric,a,b,gain,drift,aa,reason,mobile):
        src='D' if arm in 'RTKYEX' else arm
        tag=f"{batch}-{i}-{arm}-{rep}"
        root=X/'phone'/batch if mobile else X/batch
        raw=root/'data/flight.csv' if mobile else root/'raw.csv'
        assert raw.exists() and len(order)==4
        scope='成本隔离' if arm in 'JLMOQ' else ('空对照' if arm=='A' else '实现或管线对照')
        data=[
            '019-'+tag,'189' if mobile else 'Mac 离屏',TERMS[arm],arm+' '+scope,'188',
            'A20 Pro' if mobile else 'M5 Pro','iOS 未另记系统小版本' if mobile else 'macOS 27.0.1',
            'Rust 1.100.1 / Xcode 27.3',src+' '+hashes[src],
            '均衡 1536×1081→2853×2007' if mobile else '移动预算 1536×1081',
            '硬件 RT + MetalFX' if mobile else '硬件 RT 离屏',
            PERIODS[(int(i)-1)//14],i,'188 固定路线及原天气',batch,order,heat,metric,
            'FPS' if metric=='上屏' else 'ms','同画质、超过空对照波动，整版 45/30',
            f'{raw} [step {rep}..{int(rep)+3}]' if mobile else f'{raw} [id {i} pair A{arm} rep {rep}]',
            a,b,gain,drift,aa,reason or '有效，仅单组',
            str(root/'data/stages.csv') if metric=='主片元' else '',
            str(root/'slots.csv') if metric=='上屏' else '',
            str(root/'launch.log') if mobile else str(X/(batch+'.log')),
            'pixels.csv' if mobile else 'mac-images.csv','../Results.md','逐项见 Results.md',
            '未切换，保留完整 A1',str(X/'phone/install190.log'),'持续整版、动态编辑与命中跟踪','主线程']
        archive.append(dict(paired(header,data)))

    reversed_batches={p.parent.name for p in (X/'phone').glob('*/run.json') if json.loads(p.read_text())['reverse']}
    controls=defaultdict(list)
    for r in rows:
        if r['usable'] and r['arm']=='A':
            ckey=(r['batch'].rstrip('0123456789'),r['id'],r['heat'])
            controls[ckey].append(abs(r['gain_fps' if r['group']=='flight' else 'gain_main_f_ms']))
    for r in rows:
        metric = 'fps' if r['group']=='flight' else 'main_f_ms'
        key=(r['batch'].rstrip('0123456789'),r['id'],r['heat'])
        drift=r['drift_A'] if r['order'][0]=='A' and r['arm']!='A' else r['drift_X']
        if r['arm']=='A':
            drift = r['drift_X'] if r['batch'] in reversed_batches else r['drift_A']
        add(r['batch'],r['first'],r['id'],r['arm'],r['order'],r['heat'],'上屏' if metric=='fps' else '主片元',
            r['A_'+metric],r['X_'+metric],r['gain_'+metric],drift,max(controls[key],default=''),r['reason'],True)
    mac=[]
    for batch in MAC:
        root=X/batch
        stats=read(root/'summary.csv')
        mac.extend([dict(batch=batch,**r) for r in stats])
        for r in read(root/'pairs.csv'):
            aa=next((s['noise_ms'] for s in stats if s['thermal']==r['thermal'] and
                     s['id']==r['id'] and s['pair']=='AA'),'')
            add(batch,r['rep'],r['id'],r['pair'][1],r['order'],r['thermal'],'离屏 GPU',r['base_ms'],
                r['cand_ms'],r['gain_ms'],r['drift_pct'],aa,r['reason'],False)
    assert len(archive)==len({row[header[0]] for row in archive})
    write(DEST/'mac.csv',mac)
    write(DEST/'shader-trials.csv',archive)
    write(DEST/'programs.csv', [dict(arm=arm,scope=TERMS[arm],library=k,sha256=hashes[k])
            for arm in sorted(TERMS) for k in ['D' if arm in 'RTKYEX' else arm]])
    print(len(rows),'phone pairs,',len(archive)-len(rows),'Mac pairs')


if __name__=='__main__':
    assert __debug__
    image_table()
    ledger()
