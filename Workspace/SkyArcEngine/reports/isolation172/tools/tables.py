"""Build the tables and text appendix from paired observations."""
from analyze import read,base,typical,cams
from matrix import labels,codes

names=dict(zip(cams,'白天住宅 白天高楼 黄昏高楼 落日高楼 落日远景 夜间高楼'.split()))

def view(mode):
    return {(r['id'],r['arm']):r for r in read(base/f'{mode}-matrix.csv') if r['heat']=='2'}

def balanced(mode):
    return {r['arm']:r for r in read(base/f'{mode}-balanced.csv') if r['heat']=='2' and r['scene']=='sunlit'}

def num(r,k,fmt='.2f'):
    return format(float(r[k]),fmt).replace('-0.00','0.00').replace('-','−')
def between(r,k,d='.2f'):
    return num(r,'A_'+k,d)+' → '+num(r,'X_'+k,d)
def delta(r,k):
    return num(r,'X_minus_A_'+k,'+.2f')
def journal():
    a=balanced('stages')
    b=balanced('timing')
    sv=view('stages')
    tv=view('timing')
    lines=['# iPhone Duo · 分项数据表','','均衡档，热状态 2。差值均为实验减去同组完整画质。毫秒越小越好，帧率越高越好。前后读数及差值分别先按机位求中位数，再跨机位求中位数。两列相减可能不同于配对差。组数为独立 ABBA 次数。','']
    def section(title,arms):
        lines.extend([f'## {title}','','07 白天、21 黄昏、35 落日高楼。首表使用独立 GPU 阶段计数，单位为毫秒。','',
                      '|组别|组数|主片元 A → 实验|主片元差|主顶点差|倒影片元差|倒影顶点差|整帧 GPU 差¹|',
                      '|---|---:|---:|---:|---:|---:|---:|---:|'])
        for k in arms:
            r=a[k]
            assert r['views']=='07/21/35'
            key=codes.get(k,k)
            lines.append('|'+key+' '+labels[k]+'|'+r['blocks']+'|'+between(r,'main_f_ms')+'|'+
                         '|'.join(delta(r,q) for q in ('main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms','gpu_ms'))+'|')
        lines.extend(['','¹ 串行分段测量时的命令缓冲跨度。各通道有重叠，无法相加或直接换算成帧率。','',
                      '下表独立测量实际上屏。P95 单位为毫秒，最慢一秒列为每个窗口内的帧数经多轮、跨机位汇总的中位数。末列给出单组 FPS 差的最小值和最大值。','',
                      '|组别|组数|FPS  A → 实验|Δ FPS|P95  A → 实验|最慢一秒 A → 实验|Δ FPS 范围|',
                      '|---|---:|---:|---:|---:|---:|---:|'])
        for k in arms:
            r=b[k]
            assert r['views']=='07/21/35'
            lines.append('|'+codes.get(k,k)+' '+labels[k]+'|'+r['blocks']+'|'+between(r,'fps')+'|'+delta(r,'fps')+'|'+between(r,'p95_ms','.1f')+'|'+between(r,'worst_1s','.1f')+'|'+num(r,'min_delta_fps','+.2f')+' 至 '+num(r,'max_delta_fps','+.2f')+'|')
        lines.append('')
    section('功能成本','ABCDEFGH')
    lines.append('G 的全部同热态组为 +1.79 FPS。优先采用[低漂移组](checks/proxy-order.csv)的 +1.23 FPS。紧跟 H 的三组基线均漂移超过 10%。E 和 M 都改变了水面与玻璃共享的反射调用关系，不能把差异全归给水面。\n')
    lines.append('I 只审阅了历史归档。手机没有安装 159。H 在多条通道里省去了着色，所示上限不对应可接受的画质。\n')
    section('实现效率 · J 复用 A，O 分为两项','AKLMNOP')
    lines.extend(['## 时段专用化 N · 六个机位','','|编号|主片元 ms|主顶点 ms|倒影片元 ms|倒影顶点 ms|FPS|P95 ms|最慢一秒|','|---|---:|---:|---:|---:|---:|---:|---:|'])
    for i in cams:
        lines.append('|'+i+' '+names[i]+'|'+'|'.join(between(sv[i,'N'],k) for k in ('main_f_ms','main_v_ms','mirror_f_ms','mirror_v_ms'))+'|'+
                     '|'.join(between(tv[i,'N'],k,'.2f' if k=='fps' else '.1f') for k in ('fps','p95_ms','worst_1s'))+'|')
    lines.extend(['','## 六机位全部分组','','各格先列主片元变化（毫秒），再列上屏变化（FPS）。热状态 1 的数据、各轮时序与噪声见[原始配对查看器](index.html)和[波动核对](sensitivity.csv)。','',
                  '|实验|'+'|'.join(i+' '+names[i] for i in cams)+'|','|---|'+'---:|'*6])
    for k in labels:
        lines.append('|'+codes.get(k,k)+' '+labels[k]+'|'+'|'.join(delta(sv[i,k],'main_f_ms')+' / '+delta(tv[i,k],'fps') for i in cams)+'|')
    lines.extend(['','## 误差与顺序检查','','三处日照高楼。只保留两端基线相差不超过 10% 的配对，检查诊断方向是否改变。按基线主片元耗时与实际上屏 FPS 各自筛选。主表未删除这些高波动配对。','',
                  '|实验|主片元较快组 / 全部|低漂移复查 ms（组数）|上屏较快组 / 全部|低漂移复查 FPS（组数）|','|---|---:|---:|---:|---:|'])
    sensitivity={(r['mode'],r['arm'],r['filter']):r for r in read(base/'sensitivity.csv') if r['thermal']=='2'}
    for k in labels:
        arm=codes.get(k,k)
        cells=[arm+' '+labels[k]]
        for m in ('stages','timing'):
            r=sensitivity[m,arm,'all']
            s=sensitivity.get((m,arm,'drift_le10'))
            cells.append(r['improved']+' / '+r['n'])
            cells.append((num(s,'median_by_view','+.2f')+'（'+s['n']+'）'+('，仅 '+s['ids'] if s['ids']!='07/21/35' else '')) if s else '无样本')
        lines.append('|'+'|'.join(cells)+'|')
    images=read(base/'images.csv')
    lines.extend(['','## 静帧偏差','','每组 6 张，共 34,355,826 像素。以预热后的 A 为基准。边缘列只测基准图像的高对比度区域。','',
                  '|实验|变化像素合计|最大通道差 / 255|差值超过 8|其中边缘|','|---|---:|---:|---:|---:|'])
    for k in ('172','cold','return','174',*list(labels)[1:]):
        rr=[r for r in images if r['variant']==k]
        if not rr:continue
        assert len(rr)==6
        name={'172':'上轮 172','174':'恢复 174','cold':'首次 A','return':'末尾 A'}.get(k,codes.get(k,k)+' '+labels.get(k,''))
        lines.append('|'+name+'|'+'|'.join(f"{fn(int(v[key]) for v in rr):,}" for key,fn in [('changed',sum),('max',max),('gt8',sum),('edge_gt8',sum)])+'|')
    lines.extend(['','## M 与 E、D 的同坐标核对','','以 M 与 A 不同的 RGB 像素为准。第二列以后的计数都只检查这些坐标。最后一列依据 D 未变化的位置统计，不能由此判断具体材质。','',
                  '|机位|M 变化|M 与 E 四通道相同|D 也变化|D 未变化|','|---|---:|---:|---:|---:|'])
    for r in read(base/'checks/reflection-overlap.csv'):
        lines.append('|'+r['id']+'|'+'|'.join(f'{int(r[k]):,}' for k in ('M_changed','M_equal_E_RGBA','M_in_D_changed','M_outside_D'))+'|')
    lines.extend(['','## 落日移动帧偏差','','表中为逐帧与末轮 A 的配对。最后一列用相邻帧误差差分估计变化，与真实闪烁程度不能画等号。','',
                  '|机位|实验|帧数|最大通道差|每帧差值超过 8 的像素数|相邻帧差分超过 8 的像素数|','|---|---|---:|---:|---|---|'])
    motion=read(base/'motion.csv')
    for i in ('35','41'):
        for run,variants in [('move',('initial','O')),('motionN',('initial','N','P'))]:
            for k in variants:
                rr=[r for r in motion if r['variant']==k and r['id']==i and r['run']==run]
                if not rr:continue
                frame=[r for r in rr if r['measure']=='paired']
                title='开场 A' if k=='initial' else codes.get(k,k)
                lines.append('|'+i+'|'+title+'|'+str(len(frame))+'|'+str(max(int(r['max']) for r in frame))+'|'+'|'.join('、'.join(r['gt8'] for r in rr if r['measure']==sel) for sel in ('paired','delta_error'))+'|')
    (base/'TABLES.md').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':journal()
