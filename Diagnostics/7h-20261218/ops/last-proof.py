from pathlib import Path
b=Path('bench/render020')
def replace(f,old,new):
 p=b/f
 s=p.read_text()
 if new not in s:
  assert s.count(old)==1
  p.write_text(s.replace(old,new))
def add(f,s):
 p=b/f
 if s.strip() not in p.read_text():p.write_text(p.read_text().rstrip()+"\n\n"+s.strip()+"\n")
replace("proxy/README.md","Material(id)","Material { id, reflective }")
replace("Results.md","新测试 144 个快照、4,366 条光线、11 次代理切换，2 次旧任务被拒","最终测试 153 个快照、4,654 条光线、11 次代理切换，3 次旧任务被拒")
add('proxy/README.md',"""
## 最终复验边界

`Change::Tint(id)` 仅用于不改覆盖和反射属性的换色。覆盖或反射属性变化用 `Change::Material { id, reflective }`，覆盖变化由调用方提供新几何。旧任务即使晚到也不能覆盖新版本。太阳必须是有限的单位向量。无效输入保守地标出全部可能的阴影接收者，光追类效果恢复全量，清空降级计数。有效的地平线下太阳没有直射阴影。真实运行时仍用完整几何，本模块由测试配置接入。见 [硬件边界检查](metal/README.md)。
""")
add('proxy/metal/README.md',"""
## 第四次验收

旧的零向量在 [复现](</Volumes/SkyArcStorage/Diagnostics/7h-20261218/cache/v4src/before.log>) 中跳过了对远处接收者的失效通知。修正后，CPU 对照 1,377 次无失配，20 项场景测试、8 项完整重算测试和 2 项 Kovik 测试通过。见 [校验清单](</Volumes/SkyArcStorage/Diagnostics/7h-20261218/cache/key-05/shasums>)。

[硬件第八次](</Volumes/SkyArcStorage/Diagnostics/7h-20261218/cache/metal8/check.log>) 与 [第九次](</Volumes/SkyArcStorage/Diagnostics/7h-20261218/cache/metal9/check.log>) 均通过，rays.csv 按字节一致。17 阶段、153 快照、894 次绘制、4,654 条射线、11 次代理切换。完整重建 17 次，变体构建 14 次，复用 143 次。拆除和材质修改前的旧任务共拒收 3 次。4 次历史回放各核对 9 个探针，用原快照的日照参数。距离最大误差 0.0611 mm 以内。

另测移除正面覆盖后恢复，三角形从 24 减至 20 再还原，命中从 25 m 变为 35 m 后回到 25 m，对照保持 20 m，另拒收一次旧票据。此处显式改几何，尚未覆盖透明纹理逐像素裁孔。第七次的严格十进制比较因 GPU 返回 25.0000019 m 失败。改用既有的 1 mm 加距离十万分之一的容差，并要求命中面及两份硬件结果一致。27 帧无效方向下另核对 54 次硬件命中，全部保留完整加速结构。两项独立检查不计入主表。以上是 M5 Pro 合成夹具，未覆盖 iOS 真图的在途资源回收与实例更新。
""")
add("impact.md","""
### 最终缓存反例

影响限测试构建的代理登记表与探针。更新覆盖或反射能力时，同时废止旧几何票据、阴影和相关接收者的间接光与反射。光线和主画面取同一快照，旧帧按旧太阳重放。仅颜色变化保留几何。太阳参数无效时，失效范围扩至所有潜在接收者并重置光追降级计数，不能按负仰角略过。真正的暮光仍保留零直射。新增非单位向量、开孔及恢复正面、延迟材质任务验证，详见 [验收结果](proxy/metal/README.md)。正式 192 的几何、材质和着色器输入均未改变。透明纹理、实时场景换材质、在途资源回收仍须在接入前验证。
""")
