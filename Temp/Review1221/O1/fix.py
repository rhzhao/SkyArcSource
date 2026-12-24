p='/Volumes/SkyArcStorage/SideChat/2026-12-21-Review/agents/O1.md'
s=open(p).read()
R=[
('有 14 行（`common.wgsl:27, 36`，`air.wgsl` 6 行','有 16 行（`common.wgsl:27, 36`，`air.wgsl` 7 行'),
('| 着色器 14 行，`arc49.rs`，Rust 2 处 |','| 着色器 16 行，`arc49.rs`，Rust 2 处 |'),
('`:930` 用「有没有会话」','`:929` 用「有没有会话」'),
('`:934-936` 从会话取机型','`:934, 936` 从会话取机型'),
('- 四个 Apple 渲染文件共有 55 行提到 Session，Dev 后端的 `gpu.rs` 有 40 行。','- 四个 Apple 渲染文件（render、scene、frame、effects）共有 55 行提到会话，Dev 后端的 `gpu.rs` 有 40 行。'),
('（`field.rs:21-26`），登机口坐标在 `field.rs:60-63` 和 `world/fleet.rs:7-10` 各写了一份','（`field.rs:21-26`），登机口和机位坐标在 `field.rs:60-63` 和 `world/fleet.rs:6-9` 各写了一份'),
('（`field.rs:27`，`sea.rs:31`）','（`field.rs:26`，`sea.rs:31`）'),
('（`hud.rs:2`、`post.rs:1`、`panel.rs:3`），world 与 studio 互相引用（`studio.rs:2`）','（`gpu.rs:608, 685, 919` 对 `post.rs:1`、`panel.rs:3`、`hud.rs:1-4`），world 与 studio 互相引用（`world.rs:736, 799`，`studio.rs:2`）'),
('Dev 版直接 panic（`gpu/stream.rs:123-125`）','Dev 版直接 panic（`gpu/stream.rs:132, 154`）'),
('- 引用 `bench/`、`reports/` 的地方有 7 处','- 引用 `bench/`、`reports/` 的地方有 8 处'),
('| preparation.rs | 296 | 场景构建许可 | B | 与地图构建绑定 |','| preparation.rs | 296 | 后台构建任务与独占许可 | A− | 任务类型已是泛型，只差换个家 |'),
('去掉对固定顶点步长的引用（:95）','去掉对固定顶点步长的引用（:95, :192）'),
('世界尺寸写在 19 个文件的 42 行里，','世界尺寸写在 19 个文件的 42 行里（按数字搜索所得，可能含少量同值异义），'),
('`apple/mirror_crop.rs:12-13`、`apple/camera.rs:36-37`','`apple/mirror_crop.rs:12-13`、`apple/camera.rs:36-37, 77`'),
]
for a,b in R:
    assert s.count(a)==1,(s.count(a),a)
    s=s.replace(a,b)
open(p,'w').write(s)
