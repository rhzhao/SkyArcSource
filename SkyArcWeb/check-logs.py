from pathlib import Path
from shutil import copyfile
from hashlib import sha256
import struct,json
out=Path('docs/v0.2/screens')
screens=sorted(Path('.build/qa').glob('*.png'))
names=["01-home","02-flight","03-cockpit","04-city","05-runway","06-gates","07-mobile","08-touch","09-portrait","10-portrait-flight","11-map","12-safari","13-safari-flight","14-safari-cockpit","15-touch-cockpit","16-settings","17-joystick","18-forest","19-close","20-forest-flight","21-rt-off","22-rt-on"]
assert [x.stem for x in screens]==names
captions='雪岭海湾选景 跟随飞行 三屏座舱 港湾新城 暮色跑道 峡湾竞速 横屏选景 双指操纵 竖屏选景 竖屏飞行 区域地图 Safari选景 Safari放轮 Safari三屏座舱 横屏触控座舱 操纵预设 触屏摇杆选项 云杉溪谷选景 近景涂装与舱盖 林海低飞 固定机位关闭局部光追 固定机位开启局部光追'.split()
report="""# SkyArc Web 0.2 测试记录

2026-12-11 · Mac · Apple M5 Pro · Three.js r180

## 验证结果

- [17 项单元与模拟测试](v0.2/physics-tests.txt)均通过。覆盖 agy 键位与输入滤波、油门保持、刹车分离、增稳、触屏方向、模拟手柄与倾斜输入、几何完整性、地形碰撞、起降、巡航及穿越 8 个光环。
- [Chrome 离线回归](v0.2/browser-tests.txt)通过。覆盖五个起点、视角、地图、暂停、切换预设、画质与光追选项、双指并行、触摸取消回中、左右手和设置持久化。触屏模拟视口为 844 × 390 和 393 × 852 逻辑像素，像素比 1.5。
- 同一轮 Chrome 测试中，1440 × 880 的竞速场景记录了 100 次动画回调。去掉前 4 次后，平均间隔为 16.67 ms，第 95 百分位为 16.70 ms，约每秒 60 次回调，WebGL 错误码为 0。该数值仅代表本机短测。
- [iPhone 18 Pro 模拟器记录](v0.2/safari-tests.txt)显示 Safari 加载了选景画面，模拟飞行计时到 4 秒时起落架已放下，切入座舱后 WebGL 错误码为 0，自动档局部光追关闭。测试服务器给本机页面追加操作脚本，未更改交付文件。复现时使用已开机模拟器运行 `node tests/safari.mjs <UDID>`。
- 尚未用实体手柄和 iPhone 真机验证倾斜传感器、握持手感、功耗、发热与长时间帧率。移动端默认关闭局部光追，可在「飞行设置 → 画面」中单独开启。

## 局部光追对照

[对照数据](v0.2/reflections.json)由 `node tests/render.mjs` 生成。1280 × 800 视口，精细档实际渲染为 1664 × 1040。使用同一机位、固定时钟与航线，按关、开、开、关顺序采样，每轮去掉前 20 帧，每档保留 144 帧。仅测试脚本在每帧后同步读回一个像素。此处测的是提交、渲染和同步读回的合计耗时，不能直接换算为实际帧率。

| 档位 | 平均值 | 中位数 | 第 95 百分位 |
| --- | --- | --- | --- |
| 关闭 | 1.61 ms | 1.50 ms | 2.40 ms |
| 开启 | 1.56 ms | 1.50 ms | 2.10 ms |

两组中位数相同，均值和尾部差异在这次短测中很小，无法由此推断开启后更快。对照画面有 18,390 个像素的 RGB 通道绝对差之和大于 7。反射只覆盖特定材质和视角，两个画面的整体观感接近。WebGL 错误码为 0。

## 地形内存估算

新地图有 250 个含陆地的地块。按旧方案，每块存 4,485 个顶点的位置与法线，共需要约 25.66 MiB 的数组。现在所有地块复用 1 个局部网格与 1 张 1025 × 1025 RGBA8 高度法线纹理，数组合计约 4.06 MiB。两者均未计入索引、物理高度场、程序代码、WebGL 副本或其他纹理。这是地形数据结构的容量估算，整页峰值内存还未测量。

## 画面记录

下表依照固定编号排列。01 至 20 为实际运行截图，21 与 22 为测试脚本导出的同机位画布，省略网页界面。

| 编号 | 截图 | 测试环境 | 像素 |
| --- | --- | --- | --- |
"""
for i,(s,name) in enumerate(zip(screens,captions),1):
 assert s.name.startswith('%02d-'%i)
 f=out/s.name
 copyfile(s,f)
 b=f.read_bytes()
 assert b[:8]==b'\x89PNG\r\n\x1a\n' and sha256(b).digest()==sha256(s.read_bytes()).digest()
 w,h=struct.unpack('>II',b[16:24])
 device='Safari 模拟器' if 12<=i<=14 else 'Chrome 触控模拟' if 7<=i<=11 or i in [15,17] else 'Chrome 桌面'
 report+='| %02d | [%s](v0.2/screens/%s) | %s | %s × %s |\n'%(i,name,s.name,device,w,h)
Path('docs/Checks.md').write_text(report)
print('Complete',len(names),'screenshots')
