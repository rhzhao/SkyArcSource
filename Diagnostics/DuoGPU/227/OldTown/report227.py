from chart import *
import shutil
info=load(P/'results/summary.json')
fixed=rows(P/'results/fixed.csv')
data=rows(P/'results/windows.csv')
local=rows(P/'results/detailed.csv')
ids=rows(P/'results/identity.csv')
w=info['cuts']['1000']; zone=info['zones']
def mean(d,k):
    v=d[k]
    return f"{v['A']:.2f} → {v['F']:.2f}（{v['diff']:+.2f}，{v['pct']:+.1f}%）"
def report(path,label):
    return f'[{label}]({P}/{path})'
def table(items):
    return '\n'.join('|'+'|'.join(map(str,x))+'|' for x in items)
def names(d):return '、'.join(d) or '无'
def cols(d,k):
    v=d[k]
    return f"{v['A']:.2f} → {v['F']:.2f}"
a=[r for r in data if r['cut_ms']=='1000']
assert len(a)==4 and len(ids)==4
town=[x for x in local if x['zone']=='town']
def f(v):return f'{float(v):.2f}'
comparability='组内结构检查通过' if info['comparable'] else '异常组，仅列原始观察，不判优。异常项为 '+names(info['issues'])
warn=info['pre']['inner']+info['post']['inner']+info['cross_drift']
parts=[]
for i in (0,3):
    u,v,z=[float(y['town'])for y in fixed[i:i+3]]
    parts.append(f'{u-v:.2f} / {v-z:.2f} ms，拆函数占 {(u-v)/(u-z)*100:.0f}%')
d=Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU227')
result=f"""# Arc07 · 老城材质三轮记录

2026-12-20　iPhone Duo · Apple A20 Pro GPU · iOS {ids[0]['os']} · 0.10.33 Build 225 · 局域网采集。本次实验目录号 227，未安装新包。

**三轮到此停止。** {comparability}。固定回放中先拆函数，再加分类，两步都降低了老城区段的整帧 GPU 耗时。只选 F 做第三轮实飞。普通入口保留 A。单组没有测出同码波动，缺反序、独立重复、原生分辨率和黄昏正常实飞，均不作正式升级依据。

## 第 1、2 轮 · 同画面拆贡献

A 为包内原版。FS 只将建筑前向材质提取成独立函数，保留原先顺序。F 在此基础上先识别原始材质值 47–53，再按取整后的编号分流，重排互斥分支。两轮分别由冻结源重建，与包内源码及安装回执逐一核对。五个着色器库各做符号对照，两轮各 4,556 例。未改几何、绘制顺序、采样精度或原生硬件光追。

固定 30 Hz 路线，每趟 690 帧。2 秒预滚后剔除 5 个读图帧，正式段 625 帧。每个时段每种路径一次，日间顺序 A、FS、F，黄昏 F、FS、A。各行均为整帧 GPU 毫秒中位数，越低越好。老城 7.37–9.60 秒内 65 帧，穹顶 8.60–9.60 秒与东岸 16.30–17.30 秒各 29 帧。部分时窗重叠，省时不能相加。

|时段|路径|老城|穹顶|东岸|正式段|热状态|
|---|---|---:|---:|---:|---:|---:|
{table([['白天' if z['period']=='0' else '黄昏',z['arm'],*[f(z[k])for k in ['town','dome','east','gpu']],z['heat']]for z in fixed])}

按 A→FS / FS→F 分解观察差值，白天 {parts[0]}。黄昏 {parts[1]}。顺序、频率与温度仍可能影响比例，不能推算某个硬件单元的贡献。黄昏 A 前一次独立热检读到 2，拦截后冷却，复查 1 才开始。白天 0、黄昏 1 分开看。各趟均为供电码 2（充电）。

相同的 Arc07、晴天、均衡、空间超分 1536×1081 → 2853×2007，硬件光追 5,038,538 个三角形。六次固定回放各上传 166 次，计费 176,568,044 字节。全部 4,140 行按同一时段核对航迹、机位与流送状态，留样点另核对已加载地块。三位独立盲审者均确认 10 组三版原图逐字节相同。01、06 右侧河口的水面接缝在原版也可见。静帧未验连续闪烁、反射命中身份、动态拆移、换光与换材质后的五域同步。

## 第 3 轮 · 正常上屏

飞行顺序固定为 A、F、F、A，趟间冷却至少 180 秒。无截图、标记或查表探针。真实时间推进，2 秒预滚另计，正式 21 秒。以下为去掉正式首秒后的数据，老城列使用固定时窗。每趟同时以应用原收件器和两种独立上屏算法核对。实际库身份在启动、回执与逐帧日志中一致。

|顺序|老城 FPS|老城 GPU ms|航程 FPS|P99 ms|最慢秒帧数|上传次数|热 / 电|
|---|---:|---:|---:|---:|---:|---:|---|
{table([[str(i+1)+' '+row['arm'],*[f(row[k])for k in ['town_fps','town_gpu','fps','p99_ms']],row['worst'],row['uploads'],row['heat'].strip('[]')+' / '+row['battery'].strip('[]')] for i,row in enumerate(a)])}

老城 FPS {mean(zone,'town_fps')}，离 45 FPS 目标仍差 {45-zone['town_fps']['F']:.2f}。老城整帧 GPU 毫秒 {mean(zone,'town_gpu')}。穹顶按 10 个 100 ms 小窗取中位数再等权取中位数，GPU 毫秒 {mean(zone,'dome_equal')}。在老城，相邻命令的执行区间重叠 {sum(int(i['overlapping'])for i in town)} / {sum(int(i['pairs']) for i in town)} 对。上屏帧率必须使用显示回调。

|窗口|FPS · A → F|P95 ms|P99 ms|最慢秒帧数|最长间隔 ms|
|---|---:|---:|---:|---:|---:|
{table([[lbl,*[cols(info['cuts'][str(c)],k)for k in ['fps','p95_ms','p99_ms','worst','longest_ms']]] for c,lbl in [(0,'全程'),(500,'去半秒'),(1000,'去首秒'),(2000,'去两秒')]])}

两端都在窗口内才计间隔。每趟按间隔数除以上屏时长，P99 线性插值，最慢秒逐显示时间 t 滚动计算 (t, t+1s] 的最小帧数。两趟等权平均。截窗不证明全部资源常驻。热状态和供电仅是系统分档。前后标尺各 12 项、48 个有效样本。内部告警 {names(info['pre']['inner']+info['post']['inner'])}，跨端点告警 {names(info['cross_drift'])}。未按标尺缩放结果。

以去首秒的实际 FPS 为主指标。首尾两次 A 从 39.05 到 39.25，变化 0.51%。全程 P99 却从 37.51 到 41.67 ms，变化 11.09%，去首秒的 P99 也有 8.45% 波动。这已经大于观察到的平均降幅，不能断言慢帧稳定改善。随机纹理读取标尺从 2.363 到 3.563 ms，收尾写入标尺自身的控制项也发生漂移。无法把观测结果归因于具体芯片单元。

四趟老城区段各上传 3 次，计费都是 2,665,020 字节，且每帧都有平面反射。正式全航程的上传量随流送时机而变，见分段表。两趟 F 在老城和去首秒航程的 FPS 均高于两趟 A。最慢完整一秒在这两趟达到 31、32 帧，超过 30 帧的目标。

## 新稿和复核

另写了主视图建筑专用版本，利用唯一调用者将 part 设为 3.5 的事实，裁掉七段不可达分支。白天和晴黄昏各由 649 行降至 128 行，2,781 例符号比较通过。Mac 上的 Metal 运行时编译成功，四种版本、两个时段、正面及镜像共 16 个渲染管线状态均能创建。独立命令行 metal 工具链缺失。编译器可能本来就会删除无用代码，未测指令数、寄存器、GPU 占用或带宽。**新稿没装机，不能引用 F 的帧率。**

Neon 首审后，原作者补齐采样检查，第二次反馈后继续处理单行函数、隐式采样、修改标签和注释干扰等反例。最终复审只通过离线归档。其余时段和实际设备未验。三轮代码与原始记录留在外置盘，太阳查表保持停用，Arc49 座舱暂停。

{report('plan.md','试验设计')} · {report('review/quality.md','盲审与编号')} · {report('review/reply.md','原作者回复')} · {report('review/F-Neon-close.md','复核')} · {report('results/fixed.csv','固定回放')} · {report('results/windows.csv','实飞逐窗')} · {report('results/detailed.csv','区段与上传')} · {report('results/summary.json','组内比较')} · {report('R3','精简新稿')} · {report('runs','原始记录')}
"""
(d/'README.md').write_text(result)
for filename in ['fixed.csv','detailed.csv','identity.csv','summary.json','windows.csv']:
    shutil.copyfile(P/'results'/filename,d/filename)
