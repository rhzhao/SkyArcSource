# SkyArc

SkyArc 飞行模拟器的引擎、图形管线、客户端、地图编辑器与空战实验。主分支现为 **Arc07 · A1 0.10.93 · Build 373**，另含截至 2026 年 12 月 30 日整理的工具、报告和实验索引。

**[版本与标签](VERSIONS.md) · [最近研发记录](docs/arc07/) · [实验快照索引](docs/arc07/EXPERIMENTS.md) · [373 真机验收](docs/arc07/373.md) · [374 Mac 实验](docs/arc07/374.md)**

## 最近的进展

- 地形复用邻接采样，城市按簇组织几何，保护远楼窗格与低密度住宅的可见范围。Apple 原生路径使用预编码静态几何，并在运行时更新光照、阴影和反射。
- 修正重飞时的显示表面归属，用 MetalFX 时间重建减轻远楼摩尔纹。帧记录分开测量运动推进、GPU 完成和实际呈现。
- 373 在黄昏使用树冠深度预绘、建筑材质分流与自适应刷新。iPhone Duo 同航线 16 秒对照里，实显从 41.52 升至 56.15 FPS，最慢一秒从 33 增至 52 帧。每版各一趟，长飞和住宅区仍有待复测的顿挫。
- [374 的保守山影判断](https://github.com/rhzhao/SkyArcSource/tree/lab-umbra374)只做了 Mac 试验，GPU 耗时增加，未合入主线。后续建议见[手飞、回放与刷新调度复核](docs/arc07/next.md)。

## 从哪里开始

| 目标 | 入口 |
| --- | --- |
| 飞行主工程 | [渲染与应用](graphics/) · [Apple 原生](graphics/src/apple/) · [开发版 GPU](graphics/src/gpu/) · [固定 373](https://github.com/rhzhao/SkyArcSource/tree/a1-373) |
| 飞行物理与回放 | [动力学](crates/sky-aero/) · [模拟](crates/sky-sim/) · [回放](apps/sky-replay/) |
| 场景与地图 | [世界](crates/sky-world/) · [地图编辑器](https://github.com/rhzhao/SkyArcSource/tree/studio) · [规划工具](https://github.com/rhzhao/SkyArcSource/tree/planning-tools) |
| 客户端 | [Apple 平台](platform/Apple/) · [网页版](https://github.com/rhzhao/SkyArcSource/tree/web) · [早期客户端](https://github.com/rhzhao/SkyArcSource/tree/client) |
| 真机与实验 | [帧记录工具](tools/cadence/) · [数据表](docs/arc07/data/) · [可下载的离线图表](docs/arc07/charts/) · [历史补丁](docs/arc07/patches/) |
| 空战 | [空战分支](https://github.com/rhzhao/SkyArcSource/tree/battle) · [Dev 238 模拟模块](https://github.com/rhzhao/SkyArcSource/tree/dev-238/crates/sky-battle) · [Dev 237](https://github.com/rhzhao/SkyArcSource/tree/dev-237) |

## 在 Apple Silicon Mac 上检查 373

需要 Rust、Xcode、Metal 编译工具和 macOS SDK。首次运行 Cargo 需要获取锁定的依赖。下列命令在仓库根目录执行，资源目录由生成器创建，运行期间请保留同一终端的环境变量。

~~~sh
git clone --depth 1 --single-branch --branch main https://github.com/rhzhao/SkyArcSource.git SkyArc
cd SkyArc
export MACOSX_DEPLOYMENT_TARGET=13.0
export SKYARC_A1_PACK="$(mktemp -d)/Arc294"
cargo run --release --locked -p sky-arc --no-default-features --features a1-bake \
  --bin a1-bake -- "$SKYARC_A1_PACK"
cargo check --locked -p sky-arc --bin sky-arc
cargo check --locked -p sky-arc --no-default-features --features a1-flight --bin sky-apple
~~~

资源生成请保留 `--release`。本次在调试模式下生成时，第一页几何校验失败。发布模式生成的 34 个分件与 1 份索引均与 373 留存版本逐文件一致。重跑前请指定一个尚不存在的新目录。安装 iOS SDK 和 Rust 的 `aarch64-apple-ios` 目标后，可另外做编译检查。

~~~sh
SKYARC_A1_AUTOLINK=1 SKYARC_A1_DAY_TOWNLEAF=1 \
  cargo check --locked -p sky-arc --no-default-features --features a1-flight \
  --bin sky-apple --target aarch64-apple-ios
~~~

### 本次公开源码的定向测试

~~~sh
cargo test --locked -p sky-arc --lib city_bounds
cargo test --locked -p sky-arc --lib --no-default-features --features a1-flight cadence
python3 -B -S -m unittest discover -s tools/cadence
(cd tools/cadence/apple_cadence && python3 -B -S -m unittest discover -s tests)
~~~

本次从公开提交导出后，以上四组分别通过 20、25、64、349 项。检查涵盖开发版、Apple 原生和 iOS 目标。未重新在设备上运行，未逐个构建所有历史版本。构建仍有警告，包括依赖 `block 0.1.6` 的未来兼容性提示。iOS 打包与签名需在本地配置。

## 空战与历史入口

空战分支独立维护。若要检查 Dev 238，在另一个目录运行下列命令。

~~~sh
git clone --depth 1 --single-branch --branch dev-238 https://github.com/rhzhao/SkyArcSource.git SkyArc-Battle
cd SkyArc-Battle
export MACOSX_DEPLOYMENT_TARGET=13.0
cargo check --locked -p sky-arc --bin sky-arc
~~~

空战 Dev 238 的 Apple 原生着色器组合存在已知的 `flame_add` 未定义问题。此前飞行工程见 [A1 236](https://github.com/rhzhao/SkyArcSource/tree/a1-236)。[完整索引](VERSIONS.md)保留旧标签与分支。

## 公开范围

- 默认机型为 Arc07。沿用原有公开范围，Arc49 的机身与座舱模型、贴图、几何细节层级、专用建模工具和配套渲染实现不在本仓库内。保留机型名、飞行动力学、推力试验与部分兼容性判断。
- 公开历史从留存的源码和构建记录重建，公开提交号与内部记录不同。373 的公开版同步调整了 Arc07 着色器源码校验及一条旧的调用路径测试。工具、通用资源和第三方声明随源码保留。未附签名材料、个人配置、设备原始记录、安装包或实测媒体。
- 部分历史研究需要特定宿主、目录、输入数据或运行开关。实验分支的快照顺序仅供检索。仓库公开可读，未新增项目整体许可。第三方组件沿用各自随附的许可条款。
