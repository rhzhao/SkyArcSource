"""Export validated Chinese tables with stable, paired links to the actual captures."""
from compare import IDS, rows, PERIODS
from detail import out, unique, x, p
import csv

def publish():
    legacy=unique(x/'phone','photos-183-*')
    current=unique(p,'photos-185-*')
    timed=rows(out/'legs.csv')
    leg=[r for r in timed if r['id'] in IDS]
    images=rows(out/'pictures.csv')
    assert list(IDS)==[r['id'] for r in images]==[r['id'] for r in leg]
    assert not any(r['mismatch'] for r in images)
    with (out/'航段与画面.csv').open('w',encoding='utf-8-sig',newline='') as f, (out/'机位对照.md').open('w') as links:
        w=csv.writer(f)
        w.writerow(['编号','时段','航段','159.1 FPS','185 FPS','185 减 159.1 FPS','159.1 最慢一秒','185 最慢一秒',
                    '159.1 P95 毫秒','185 P95 毫秒','159.1 飞行流送率 %','185 飞行流送率 %',
                    '截图时刻 秒','159.1 截图仍待流送','185 截图仍待流送','159.1 原图','185 原图'])
        print('# 同一航线与相机 · 56 组真机画面\n',file=links)
        print('两个版本均采集 MetalFX 输出，画面不含界面。标为待加载的图片只用于构图核对。全程实飞的加载和掉帧均保留。\n',file=links)
        print('| 编号 | 时段与位置 | 截图秒数 | 159.1 | A1 185 | 159.1 FPS | 185 FPS | 旧图地块 |\n|---|---|---:|---|---|---:|---:|---|',file=links)
        for r,img in zip(leg,images):
            i=r['id']
            assert r['scene']==img['scene'] and r['period']==PERIODS[int(img['period'])]
            a,b=legacy/(i+'.png'),current/(i+'.png')
            assert a.exists() and b.exists()
            old,new=map(float,(r['legacy_fps'],r['a1_fps']))
            w.writerow([i,r['period'],r['scene'],old,new,r['delta_fps'],r['legacy_worst_1s'],r['a1_worst_1s'],
                r['legacy_p95'],r['a1_p95'],r['legacy_streaming_pct'],r['a1_streaming_pct'],img['t'],img['legacy_pending'],img['a1_pending'],a,b])
            state='待加载' if int(img['legacy_pending']) else '就绪'
            print(f"| {i} | {r['period']} · {r['scene']} | {float(img['t']):.2f} | [{i} 原图]({a}) | [{i} 原图]({b}) | {old:.2f} | {new:.2f} | {state} |",file=links)
if __name__=='__main__':publish()
