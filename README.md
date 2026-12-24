# SkyArc

飞行模拟器的引擎、图形管线、客户端、地图编辑器与空战实验。这里收录了截至 2026 年 12 月 23 日保留下来的各阶段源码。

**[版本与实验索引](VERSIONS.md)**  ·  [A1 236](https://github.com/rhzhao/SkyArcSource/tree/a1-236)  ·  [空战 Dev 238](https://github.com/rhzhao/SkyArcSource/tree/dev-238)  ·  [网页版](https://github.com/rhzhao/SkyArcSource/tree/web)  ·  [地图编辑器](https://github.com/rhzhao/SkyArcSource/tree/studio)

## 从哪里开始

| 目标 | 源码入口 | 内容 |
| --- | --- | --- |
| 飞行与画面 | [主工程](graphics/) · [dev-235](https://github.com/rhzhao/SkyArcSource/tree/dev-235) · [a1-236](https://github.com/rhzhao/SkyArcSource/tree/a1-236) | Dev 和原生 Apple 渲染入口，地形、树木与船影，触控飞行与起降 |
| 空战 | [Dev 238 模拟模块](https://github.com/rhzhao/SkyArcSource/tree/dev-238/crates/sky-battle) · [dev-237](https://github.com/rhzhao/SkyArcSource/tree/dev-237) | Mac 开发版，含 AI、雷达、武器与打击逻辑 |
| 飞行物理 | [飞行动力学](crates/sky-aero/) · [模拟](crates/sky-sim/) · [回放](apps/sky-replay/) | 操纵输入、飞行状态和可复现的回放 |
| 场景与地图 | [世界](crates/sky-world/) · [studio](https://github.com/rhzhao/SkyArcSource/tree/studio) · [planning-tools](https://github.com/rhzhao/SkyArcSource/tree/planning-tools) | 城市、地形和地图制作工具 |
| 客户端 | [Apple](platform/Apple/) · [web](https://github.com/rhzhao/SkyArcSource/tree/web) · [client](https://github.com/rhzhao/SkyArcSource/tree/client) | Apple 工程、网页与早期客户端 |
| 渲染实验 | [lab-macshader](https://github.com/rhzhao/SkyArcSource/tree/lab-macshader) · [lab-gpu231](https://github.com/rhzhao/SkyArcSource/tree/lab-gpu231) · [lab-treeshadows](https://github.com/rhzhao/SkyArcSource/tree/lab-treeshadows) | 建筑材质分类、可见性、着色器与投影实验，含未采用方案 |

主分支保留 Dev 235 / A1 236 系列的工程和工具。需要当时的固定版本时，请选择标签。[battle](https://github.com/rhzhao/SkyArcSource/tree/battle) 分支单独维护空战代码，主分支没有合入它。

## 在 Mac 上检查代码

安装 Rust 和 Xcode 命令行工具后，可只下载一个版本。首次运行 Cargo 时需要获取依赖。

~~~sh
git clone --depth 1 --single-branch --branch main https://github.com/rhzhao/SkyArcSource.git SkyArc
cd SkyArc
export MACOSX_DEPLOYMENT_TARGET=13.0
cargo check --locked -p sky-arc --bin sky-arc
cargo check --locked -p sky-arc --no-default-features --features apple-native --bin sky-apple
~~~

检查空战版时，请在上一级目录单独下载。

~~~sh
git clone --depth 1 --single-branch --branch dev-238 https://github.com/rhzhao/SkyArcSource.git SkyArc-Battle
cd SkyArc-Battle
export MACOSX_DEPLOYMENT_TARGET=13.0
cargo check --locked -p sky-arc --bin sky-arc
~~~

这些检查覆盖 Rust 编译和相关构建脚本。没有逐版启动游戏或测试设备。空战 Dev 238 的 Apple 原生着色器组合存在已知的 `flame_add` 未定义问题，原生入口请使用主工程。iOS 签名需自行配置。

## 公开范围

- 默认机型为 Arc07。Arc49 的机体与座舱模型、贴图、几何细节层级、专用建模工具和配套渲染实现不在公开版中。机型名称、飞行动力学、推力试验和部分兼容性判断仍可在代码中找到。
- 公开历史由源码快照重建。仓库保留所需的通用资源和第三方声明，省略签名材料、个人环境配置、内部记录、独立安装包和实测截图。历史实验可能需要原始数据、特定宿主或局部路径调整，部分补丁只供阅读。
- 公开源码未另行授予项目整体的开源许可。第三方组件继续遵循各自随附的许可条款。
