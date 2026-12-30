# Arc07 飞行研发记录

[源码与构建](../../README.md) · [全部版本](../../VERSIONS.md) · [逐项源码快照](EXPERIMENTS.md) · [373 真机报告](373.md) · [374 Mac 实验](374.md) · [待验证的方向](next.md)

## 12 月 24 日至 29 日做了什么

| 版本或实验 | 做了什么 | 哪些结论可以带走 |
| --- | --- | --- |
| [239–252](https://github.com/rhzhao/SkyArcSource/tree/lab-realtime239) | 拆开测城区、反射、树木和光照，检查不同机位的实际覆盖 | 离城很远也可能需要绘制对岸。筛选反射几何在密集城区的机会更大，单看三角形数量会高估收益 |
| [249](https://github.com/rhzhao/SkyArcSource/tree/dev-249) → [254](https://github.com/rhzhao/SkyArcSource/tree/a1-254) | 固定开发版输入，原生 Apple 版本使用独立 Metal 源文件 | 打包路径可单独构建和复核 |
| [257/258](https://github.com/rhzhao/SkyArcSource/tree/a1-258) | 邻接地形网格复用海岸采样，后台准备首批上传，按镜头与预算重新检查完成的任务 | 镜头转向后，旧任务不能挤占新视野的上传额度 |
| [259](https://github.com/rhzhao/SkyArcSource/tree/dev-259) → [260](https://github.com/rhzhao/SkyArcSource/tree/a1-260) | 城市射线遍历增加保守的提前结束条件 | 收益取决于航段。Mac 离屏计时与手机实显分开 |
| [261 系列](https://github.com/rhzhao/SkyArcSource/tree/lab-geometry261) → [294](https://github.com/rhzhao/SkyArcSource/tree/dev-294) → [298](https://github.com/rhzhao/SkyArcSource/tree/a1-298) | 城市几何分簇、共享顶点、窗墙保护与预编码。静态数据随包，光照、投影和可见性随场景更新 | 预编码与运行时选择各有职责。需要保留投影和倒影所需的几何，不能只依赖主视图 |
| [299](https://github.com/rhzhao/SkyArcSource/tree/lab-windows-299) · [301](https://github.com/rhzhao/SkyArcSource/tree/a1-301) → [302](https://github.com/rhzhao/SkyArcSource/tree/a1-302) | 稳定远楼窗格和地面车辆。修正 iOS 重飞时显示表面的队列归属 | **301 曾在手动重飞时冻结，已停用。** 302 让显示时钟只报时，菜单与飞行改用同一队列 |
| [303](https://github.com/rhzhao/SkyArcSource/tree/dev-303) → [304](https://github.com/rhzhao/SkyArcSource/tree/a1-304) → [305](https://github.com/rhzhao/SkyArcSource/tree/a1-305) | 用 MetalFX 时间重建稳定远窗。主画面延长低密度住宅可见范围，保留水面反射原有距离，优化晴空 | 时间重建利用先前画面与运动信息。实际进城仍有低帧，后续转向逐帧测量 |
| [338](https://github.com/rhzhao/SkyArcSource/tree/build-338) → [364](364.md) | 记录模拟推进、回调、GPU 完成与真实呈现时间，修正运动时钟与追尾相机，加入白天材质分类、树冠深度预绘和有条件的刷新调度 | 363 和 364 的一组 34 秒对照中，实显均值只差 0.12 FPS，相邻间隔波动从 4.71 降到 3.85 毫秒。均值会掩盖节奏问题 |
| [365–372](https://github.com/rhzhao/SkyArcSource/tree/lab-dusk-365-372) → [373](373.md) | 把树冠深度预绘、建筑材质分流和刷新调度按黄昏条件分别验证，复查时段切换与重飞 | 同轨短飞改善明显，住宅区、长飞及规律长帧仍需追查 |
| [374](374.md) | 用山影下界提前判定完全遮蔽区域，单独测量开关两侧 | Mac 六段等权平均 GPU 忙时增加 2.06%，保留为独立实验 |

## 373 在手机上改变了什么

iPhone Duo，Arc07，晴天、均衡、默认追尾、硬件光追和时间超分。以下只比较热档 1 下模拟时间 1 至 17 秒的实显间隔，每趟按 320 个时刻核对航迹。对应的 364 和 373 黄昏短飞各一趟，未做跨版反序复测。

| 时段 | 364 实显 FPS | 373 实显 FPS | 364 最慢一秒新帧 | 373 最慢一秒新帧 |
| --- | ---: | ---: | ---: | ---: |
| 黄昏 | 41.52 | 56.15 | 33 | 52 |
| 白天 | 56.21 | 56.25 | 52 | 52 |
| 暮光 | 59.56 | 59.62，复测 59.37 | 57 | 57，复测 56 |

黄昏 P99 从 33.34 降到 20.84 毫秒，相邻波动均方根从 6.01 降到 3.04 毫秒。另一次 37 秒黄昏飞行为 54.98 FPS，最慢一秒 44 帧，第 7–8 秒和 26–30 秒仍有规律长帧。手动飞行的住宅区低谷在后续回放里没有完整重现。这些数据不能外推到多分钟负载或其他设备。

## 阅读与复算

- **白天与进城**　[试飞报告](364.md) · [Mac 离屏复核](364-mac.md) · [早期黄昏复核](364-dusk.md) · [当时的原因假设](364-hypotheses.md)
- **黄昏定位**　[单项开关](364定位与单项验证.md) · [重飞时序](368重飞时序-四趟.md) · [持续负载与桥区](369持续负载和大桥复核.md) · [进入住宅区的两种方式](370两种黄昏入口.md)
- **验收边界**　[画面复核](371画面复核.md) · [切换与失效处理](影响范围与复验.md) · [普通版验收](373.md) · [山影实验](374.md) · [后续建议与 368 分组更正](next.md)
- **数据**　[全部汇总表](data/) · [匹配航迹](data/373-起飞跨版本同轨复算.csv) · [分窗统计](data/373-普通飞行分窗.csv) · [山影四组配对](data/航段数据.csv)
- **记录工具**　[逐帧工具](../../tools/cadence/) · [Apple 协议](../../tools/cadence/apple_cadence/PROTOCOL.md) · [历史记录复算](https://github.com/rhzhao/SkyArcSource/tree/lab-dusk-365-372/experiments/retrospective) · [374 的生成器与分析脚本](https://github.com/rhzhao/SkyArcSource/tree/lab-umbra374/experiments/umbra374)

文档按当时的证据保留。早期假设请结合后续复核阅读。交互图请下载 HTML 后在浏览器中打开。四份图表均内嵌绘图数据，可离线查看。

[364 实机帧间隔](charts/实机帧间隔.html) · [早期黄昏实测](charts/黄昏实测.html) · [373 实显与抖动](charts/373实显与抖动.html) · [手飞与回放逐帧记录](charts/黄昏逐帧记录.html)

## 独立补丁

[五份研究补丁](patches/)按公开的 build-364 核过应用顺序。用单独的 364 副本做下列任一实验，不能直接叠加到 373。

1. 先应用[离屏环境](patches/Mac离屏环境.patch)，再应用[树冠提前测试](patches/树冠提前测试-Mac试验.patch)。
2. 从干净的 364 开始，先应用同一离屏环境，再应用[树影 A8](patches/树影A8-Mac试验.patch)，需要检查失败回退时再叠加[故障验证](patches/树影A8-故障验证.patch)。
3. 从干净的 364 单独应用[刷新调度回执采集](patches/刷新调度回执采集-试验.patch)。

本次整理核对了补丁能否应用，未重新运行各项历史试验。报告引用的设备签名、内部链接、原始日志、个人反馈与盲评媒体未随源码发布。实验所需的虚拟场景数据与设备原始数据分开保存。
