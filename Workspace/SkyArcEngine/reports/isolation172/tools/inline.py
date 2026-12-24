"""Write the self-contained T3 comparison from the matched handset results."""
from analyze import read, base
from matrix import codes

def render():
    values={(r['mode'],r['arm'],r['filter']):r for r in read(base/'sensitivity.csv') if r['thermal']=='2'}
    out=[]
    def row(code,title,kind):
        arm=codes.get(code,code)
        rows=[]
        for filt in ('drift_le10','all'):
            f,t=(values[m,arm,filt] for m in ('stages','timing'))
            assert f['ids']==t['ids']=='07/21/35'
            ms=-float(f['median_by_view'])
            fps=float(t['median_by_view'])
            w=abs(ms)/10*100
            rows.append(f'<div class="row {kind} {filt}"><span><i>{arm}</i>{title}</span><span class="track"><b style="width:{w:.2f}%;'+('right:100%' if ms<0 else 'left:0')+f'"></b></span><span>{ms:+.2f}</span><span>{fps:+.2f}</span></div>')
        return ''.join(rows)
    for block,cls,pairs in [
        ('功能隔离 · 改变画面','cost',[('C','关城市直射阴影'),('D','关玻璃反射'),('G','建筑光追代理'),('E','关水面光追'),('B','关间接光'),('F','关树影')]),
        ('实现对照 · 保留效果','impl',[('N','时段专用管线'),('K','手写建筑材质'),('L','手写阴影查询'),('M','手写水面反射'),('O','混合精度'),('P','缩短变量作用域')])]:
        out.append(f'<div class="row small"><strong>{block}</strong><span></span><span>省时 ms</span><span>Δ FPS</span></div>')
        out.extend(row(k,v,cls) for k,v in pairs)
    (base/'summary.html').write_text('''<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;font:14px/1.5 var(--font-sans,system-ui);color:var(--foreground,currentColor);font-variant-numeric:tabular-nums}
p{margin:6px 0;font-size:12px;color:var(--muted-foreground,#8794a3)}
.row{display:grid;grid-template-columns:minmax(124px,27%) 1fr 67px 64px;align-items:center;height:29px;gap:6px}
.row>span:nth-last-child(-n+2){text-align:right;font-family:var(--font-mono,monospace);font-size:13px}
.small{height:34px;font-size:12px;border-top:1px solid var(--border,#8886);margin-top:10px}
.small>span:nth-last-child(-n+2){font-family:inherit;font-size:12px;color:var(--muted-foreground,#8794a3)}strong{white-space:nowrap}
i{display:inline-block;width:22px;font:600 12px var(--font-mono,monospace);color:var(--muted-foreground,#8794a3)}
.track{position:relative;height:11px;border-left:1px solid var(--border,#8888);background:var(--muted,#8882)}
b{position:absolute;top:0;height:11px;border-radius:2px;min-width:1px;background:var(--chart-1,#367ecb)}
.impl b{background:var(--chart-2,#139777)}
label{font-size:13px;margin-right:12px;cursor:pointer}
input{margin:0 5px 0 0;vertical-align:middle;accent-color:var(--chart-1,#367ecb)}
#stable:checked~.all,#all:checked~.drift_le10{display:none}
@media(max-width:430px){body{font-size:12px}.row{grid-template-columns:117px 1fr 51px 46px;gap:4px}.small{font-size:11px}.small>span:nth-last-child(-n+2){font-size:11px}.row>span:nth-last-child(-n+2){font-size:11px}i{width:18px}}
</style></head><body>
<p>iPhone Duo 均衡档 · 日照高楼 07 / 21 / 35 · 热状态 2</p>
<input type="radio" name="set" id="stable" checked><label for="stable">基线漂移 ≤ 10%</label>
<input type="radio" name="set" id="all"><label for="all">全部同热态配对</label>''' + ''.join(out)+'''
<p>条形表示主画面片元阶段省下的毫秒，右列为实际上屏帧率变化。两项分别采样和筛选，负值表示变慢。先在各机位取配对差中位数，再取三个机位的中位数。收益不可相加。</p>
<p>切换样本可核对 C 和 G。G 的低漂移组只覆盖一种测试顺序。E 与 M 的画面变化均涉及玻璃反射区域。</p>
</body></html>''')
if __name__=='__main__':render()
