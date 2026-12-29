# Arc07 · Mac 实验 374

[主工程与构建](https://github.com/rhzhao/SkyArcSource/tree/main) · [实验报告](https://github.com/rhzhao/SkyArcSource/blob/main/docs/arc07/374.md) · [基线 373](https://github.com/rhzhao/SkyArcSource/tree/a1-373)

在 Mac 端给确定被山体完全遮蔽的区域加上保守判定，测试省去部分光照计算能否抵消额外判断。四组配对、六个航段等权的 GPU 平均忙时从 8.516 ms 升到 8.692 ms。方案未采用。实验使用与 373 相同的版本号 0.10.93，构建号改为 374，没有对应的手机安装版。

实现见 [trial374.rs](graphics/src/apple/trial374.rs)，脚本在 [experiments/umbra374](experiments/umbra374/)。需要 Apple Silicon、Xcode Metal 工具链和按主工程说明从 373 生成的 Arc294 资源。保持 SKYARC_A1_PACK 指向该目录。用单独目录分别构建 a1-373 和本分支，保留各自构建脚本生成的 dusk_primary.metal。

~~~sh
cargo test --release --locked -p sky-arc --lib --no-default-features --features a1-flight --no-run
~~~

将 U374_BASELINE 指向 373 的 dusk_primary.metal 所在目录，A 指向本实验对应目录。生成器用两个公开版输入直接核对着色器源文件，与内部记录的固定编译路径解耦。M 代表全新的实验输出目录。

~~~sh
export M="$(mktemp -d)"
mkdir "$M/msl"
python3 experiments/umbra374/generate-v4.py v4
export SKYARC_DEV_OUTPUT=t2 SKYARC_T2_CAR_AA=1
export U374_LIB="$M/msl/v4" U374_MODE=timing U374_ORDER=forward
for arm in off on
do
  U374_ARM="$arm" U374_OUT="$M/$arm" \
    cargo test --release --locked -p sky-arc --lib --no-default-features \
    --features a1-flight arc07_umbra374 -- --ignored --test-threads=1
done
~~~

上述两趟仅演示计时入口。每趟需要全新的输出子目录。测试会拒绝额外的 SKYARC_ 环境变量。基线走内置库，实验走 on.metallib。计数单独使用 count-on 与 count-off，不能混入性能计时。分析脚本记录完整实验的配对、输入命名与统计规则，另需自行采集相同格式的八趟输入和计数记录。公开整理时检查了 Rust 测试编译和三套 Metal 库生成，没有重跑原计时或将结果推算到手机。
