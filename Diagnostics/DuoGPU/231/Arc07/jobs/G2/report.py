from initial import HOME
from validate import read
from integrity import EXPECTED
from pathlib import Path
from collections import Counter
import platform,PIL,numpy

def emit():
    records=read('review.csv')
    changed=[r for r in records if r['pixel_verdict']=='不同']
    assert len(records)==270 and len(changed)==17
    notes=(HOME/'first-look.md').read_text().split('\n',2)[2].strip()
    report=f"""# Arc07 231 · G2 独立盲看

**270 组中，253 组同号 L、R 全幅 RGBA 相同，17 组不同，像素不可判 0 组。** 4,212 个差点全部是 RGB 变化，Alpha 变化为 0。最强差点在 003 右侧高楼横窗带，R 比 L 暗，红通道差 −64。可见位置能定位，窗格反射来源、镜像身份、实际投影物和遮挡对象均不可判。

[逐号结论和证据路径 review.csv](review.csv) · [原件逐件摘要 sha.csv](sha.csv) · [全部差点 points.csv](points.csv) · [局部复核 focus.csv](focus.csv)

## 初看

{notes}

## 全量核对

按匿名索引核对 001–270，每号只比 L→R。索引 SHA-256 为 `{EXPECTED}`，与盲看说明一致。540 件逐件读入并验 SHA-256，缺损和不匹配均为 0。编号、组内顺序、文件名、PNG 尺寸与位深、原始帧字节长度均核过。Arc07 身份依盲包和委派标签登记，匿名画面没有另附独立机型、设备或运行配置证明。

|组和号段|尺寸|组数|相同|不同|像素不可判|差点|最大绝对通道差|
|---|---|---:|---:|---:|---:|---:|---:|
"""
    for group,width,bounds in [('K','1536','001–030'),('K','2853','001–030'),('M1','1536','031–090'),('M2','1536','091–150'),('M3','1536','151–210'),('M4','1536','211–270')]:
        sel=[r for r in records if r['group']==group and r['width']==width]
        counts=Counter(r['pixel_verdict'] for r in sel)
        report+=f"|{group} {bounds}|{width}×{sel[0]['height']}|{len(sel)}|{counts['相同']}|{counts['不同']}|{counts['不可判']}|{sum(int(r['diff_pixels']) for r in sel):,}|{max(int(r['max_abs']) for r in sel)}|\n"
    report+="""
K 的两种尺寸按本号比较。未跨号缩放配准。M1–M4 各保留独立的 60 帧顺序。PNG 解码为 RGBA8，原始帧按自顶向下、行内无填充的 BGRA8 交换红蓝后得到 RGBA8。严格检查全幅 468,640,095 个左右对应像素，四通道任一字节变化即记该点一次。零差行保留空坐标。最大绝对通道差为 1 级的点有 2,631 个，2 级有 638 个，至少 3 级有 943 个。每号内按八邻域连通，合计 710 块。计数只用于定位。

初看后用 224×158 全幅缩览人工逐号检查 270 组，未见可直接指认的左右整片缺楼、断裂倒影或大片投影漂移。缩览没有分辨出所有细节。17 个非零号逐号查看原件解码的左右全幅缩览、同址 512×288 原像素裁窗、16 倍最近邻细节和差点定位图。另用 Pillow 读取全部原件，按完整 RGBA 字节流复核 270 个判词，复核 17 张掩码、34 张原像素局部及每个差点的颜色、坐标和方向。结果吻合，见 [validate.csv](validate.csv)。

## 非零号逐项定位

编号链接指向同一盲号的对照图。坐标以左上角为 (0,0)，x 向右、y 向下。主点取全图最大绝对通道差，平局按先行后列取首个。差值为 R−L，依次为红、绿、蓝、Alpha。下述位置依屏幕外观命名，不能据此确定材质和反射命中。

|编号|差点|最大差|主点 (x,y)|有符号差 RGBA|主点所在块 / 最大块|肉眼定位|
|---|---:|---:|---|---|---:|---|
"""
    for r in changed:
        d=', '.join((f'{int(r["d"+c]):+d}' if int(r["d"+c]) else '0') for c in 'RGBA')
        report+=f"|[{r['id']}]({r['locator']})|{int(r['diff_pixels']):,}|{r['max_abs']}|({r['x']},{r['y']})|{d}|{r['peak_cc8_size']} / {r['cc8_largest']}|{r['screen_observation']}|\n"
    report+="""
## 玻璃、水面、阴影与遮挡

- **窗格与玻璃**。003 峰值所在连通块有 9 点。017 的深色小块有 17 点，最大绝对差 44。027 最大的 158 点块在另一扇宽窗周围，块内峰值位于 (395,961)，差值 (+12,+5,−1,0)。窗内颜色发生变化，可见图无法区分玻璃反射、窗内纹理、直射或间接光贡献。
- **水面与镜像**。每个非零号均单独选取一块含水面或楼影的矩形，在 17 块共 368,315 个屏幕位置上均为零差。例见 003 水中楼影、017 近岸斜向暗界、027 岸边明暗分界。部分矩形也含岸线或前景。003、019、026 含岸路、草地或楼脚的混合裁窗有差点，具体位置见 [focus.csv](focus.csv) 指向的原像素对照。只能确认所列水面样区的输出字节，无全水面掩码、独立镜像层或画外反射来源证明。
- **投影与遮挡**。017 临路灰色投影裁窗零差。022 的暗地面只有 (391,907) 一点 G−1，无法据此归为投影变化。003 座舱右侧与背景楼面同框的裁窗有 8 个差点，(818,490) 的 RGB 差为 (+18,+15,+12)。017 左翼尖与楼面交界的裁窗有 18 个差点，最大差 2。两处均未见成条的前景轮廓错位，缺深度及覆盖标识，无法给点归属或判定遮挡关系。
- **相邻帧**。只在 M2 内看 [094、095、096](evidence/094_095_096-LR-adjacent.png) 和 [128、129、130](evidence/128_129_130-LR-adjacent.png)。094、096、128、130 各自全幅 L/R 相同。095 三个差点不相连，129 八个差点相连。仅凭同一屏幕区域无法跨帧认定同一表面，也无法确认或排除闪烁、残影和跳变。K 无时间方向。组内序号保留在表内，未提供实际时间码。

## 动态依赖与未验项

G2 只读匿名影像，未动世界、资源、缓存和工程。仅在索引、原件摘要与解码口径一致时沿用本报告。任一变化须重新核验相应组，缺件或摘要不符拒收。**下列五域的运行时身份和缓存有效性均不可判**，屏幕字节相同也不证明依赖正确。

|范围|已核内容|仍需的同代证据|
|---|---|---|
|主视图、共享材质与覆盖|全幅 RGBA、窗墙、机翼和楼面等局部位置|版本、对象与表面标识、材质分支、深度及覆盖，含新露背景和跨区引用|
|镜像、玻璃、水面|窗带与水中楼影的屏幕输出|原镜像、反射接收面、画外来源、主镜对象版本与实际光线命中|
|投影与遮挡|楼下暗部、横路与翼尖附近屏幕差点|投影物、接收面、光源、阴影图、低太阳和旧新位置投影范围|
|间接光|只见合成颜色|独立光照项、采样依赖、可见性与共享材质更新|
|光追实例及命中|无对应附件|几何与实例版本、命中表、实际绑定及与主视图同代的证据|

如补验，由主控对照同一冻结输入的全量重算、动态、缓存切回及稳定帧，补齐相机矩阵、对象变换、深度和材质，并对新露面、反射来源和遮挡边界做前后向配准。连续增删移、换色、撤销重做、跨区、低太阳、时段及天气切换、热编辑、旧任务拒收、失败回退至上一完整快照、地图补帧停绘和设备长测均未验。未作实验归属、原因、收益或设备操作判断。

## 证据与复算

- [first-look.md](first-look.md) 与 initial 目录保留初看记录。[review.csv](review.csv) 以盲号关联原件名、序号、全幅缩览页及行列、左右局部和分析图。页内先按行再按列，L 在 R 前。所有路径相对 G2，原件名相对盲包目录。
- [pixels.csv](pixels.csv) 保存严格解码结果和首个非零点。[points.csv](points.csv) 列出每个差点的颜色及带符号差。[components.csv](components.csv) 按本号内八邻域列块，边界右下端包含在内。[evidence.csv](evidence.csv) 与 [focus.csv](focus.csv) 的裁窗右下端不含。图上青色表示差点分布，黄色引导线指主点，原尺寸二值掩码中白点才是精确位置。额外 L 底图定位图中黄圈标 1–2 级、粉圈标 3 级及以上，圈径不代表面积。
"""
    report+=f"""
本岗使用 Python {platform.python_version()}、Pillow {PIL.__version__} 和 NumPy {numpy.__version__}，CPU 单进程。按以下顺序在 G2 内复算，首次人工观察已固定在 first-look.md 与 observations.py。脚本只重建本岗分析文件。

```sh
export TMPDIR="$PWD/tmp" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "$TMPDIR"
for script in initial integrity compare evidence regions focus validate observations report
do
  python3 -B "$script.py" || exit 1
done
```
"""
    (HOME/'report.md').write_text(report)
if __name__=='__main__':emit()
