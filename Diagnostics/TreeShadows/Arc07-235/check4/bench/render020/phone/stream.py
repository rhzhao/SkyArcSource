"""render020 · 04 · 地块流送上传成本遥测 + 树木主绘制保守剔除接口（诊断用）。

apply(a) 只改传入克隆 a（…/phone191/graphics/src/apple）下的 geometry.rs，
其他文件一律不碰。逐处做精确字符串替换，锚点缺失或不唯一即断言失败；
已注入过（含 TELEMETRY 标记）则直接返回，不重复修改。

Stream::telemetry(&self) -> [u64; 6]，为最近一次 advance()（含 settle 循环）累计：
  [0] 完成上传并入驻的地块数
  [1] 实际上传字节 = 新 Geometry 的 v.length() + i.length()（GPU buffer size，
      非预算 cost()；空页按 Metal 最小 4 B 计）
  [2] 建网格 CPU 微秒：同步 = settle 路径里 detailed_map 的墙钟；异步 = 工作线程
      计时随网格回传，在本帧 try_recv/recv 取出时记账。局限：异步耗时记在取出帧，
      不是实际花费帧；与主线程并行，不代表主线程阻塞；被丢弃（不再 keep）的结果
      也计入；队列里尚未取出的工作不计。
  [3] 同步上传 CPU 微秒：Geometry::upload 墙钟（量化/打包写入 shared buffer）。
  [4] 淘汰块数：本次 retain 移出的驻留地块。
  [5] 待办数：advance 结束时 jobs.len() + 想要但未驻留且未在队列中的候选数。
读取文件 vs 内存生成：detailed_map 只用 include_bytes! 内嵌数据在内存中生成，
流送路径运行时无磁盘读取，故读取项恒为 0，[2] 全部是内存生成。

Geometry::grove_visible(enc, tile, eye, sides, origin)：与 scene.rs 的 visible
同式（c = tile.center - origin，四平面 dot >= -(radius + GROVE_MARGIN)），
不可见时跳过、可见时按原序调用 grove()。注意：scene.rs 的 fine 列表已按同一
视锥做过地块级剔除，故此接口在现有主绘制处预期收益≈0；真正的块内剔除需把
实例尾段按空间重排，牵涉 shadow_grove、日照射线索引与烘焙数据，另立任务。
"""
from pathlib import Path

MARK = 'TELEMETRY(render020-04)'

EDITS = [
    # imports
    ("    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},\n};\n",
     "    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},\n"
     "    time::Instant,\n};\n"
     f"// {MARK}: per-advance stream counters, diagnostic clone only.\n"
     "const T_TILES: usize = 0;\nconst T_BYTES: usize = 1;\nconst T_BUILD_US: usize = 2;\n"
     "const T_UPLOAD_US: usize = 3;\nconst T_EVICT: usize = 4;\nconst T_PENDING: usize = 5;\n"
     "// Crown overhang beyond the tile bound, metres. Conservative.\n"
     "const GROVE_MARGIN: f32 = 64.;\n"
     "fn micros(t: Instant) -> u64 {\n    t.elapsed().as_micros().min(u64::MAX as u128) as u64\n}\n"),
    # grove_visible after grove()
    ("            instances.len() as u64,\n        );\n    }\n}\n",
     "            instances.len() as u64,\n        );\n    }\n"
     "    /// Frustum-tested `grove`, in the caller's original order. `sides` are the\n"
     "    /// main-view planes from `planes(vp)`, `origin` the floating origin `s.p`.\n"
     "    #[allow(dead_code)]\n"
     "    pub fn grove_visible(\n        &self,\n        enc: &RenderCommandEncoderRef,\n"
     "        tile: &Tile,\n        eye: Vec3,\n        sides: &[glam::Vec4; 4],\n        origin: Vec3,\n    ) -> bool {\n"
     "        let c = (tile.center - origin).extend(1.);\n"
     "        let r = tile.radius + GROVE_MARGIN;\n"
     "        if !sides.iter().all(|s| s.dot(c) >= -r) {\n            return false;\n        }\n"
     "        self.grove(enc, tile, eye);\n        true\n    }\n}\n"),
    # struct fields
    ("    complete: Receiver<(usize, Mesh)>,\n",
     "    complete: Receiver<(usize, Mesh, u64)>,\n"),
    ("    bytes: u64,\n    limit: u64,\n}\n",
     "    bytes: u64,\n    limit: u64,\n    tele: [u64; 6],\n}\n"),
    # worker timing
    ("                while let Ok(id) = rx.recv() {\n"
     "                    if tx.send((id, world::detailed_map(id, bake, ATLAS))).is_err() {\n",
     "                while let Ok(id) = rx.recv() {\n"
     "                    let t = Instant::now();\n"
     "                    let m = world::detailed_map(id, bake, ATLAS);\n"
     "                    if tx.send((id, m, micros(t))).is_err() {\n"),
    ("            bytes: 0,\n            limit: LIMIT,\n        }\n",
     "            bytes: 0,\n            limit: LIMIT,\n            tele: [0; 6],\n        }\n"),
    # upload timing + bytes
    ("        match Geometry::upload(d, m) {\n            Ok(g) => {\n                self.bytes += size;\n",
     "        let t = Instant::now();\n        let page = Geometry::upload(d, m);\n"
     "        self.tele[T_UPLOAD_US] += micros(t);\n"
     "        match page {\n            Ok(g) => {\n                self.bytes += size;\n"
     "                self.tele[T_TILES] += 1;\n"
     "                self.tele[T_BYTES] += g.v.length() + g.i.length();\n"),
    # advance: reset + pending
    ("    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {\n"
     "        if self.stopped {\n            return;\n        }\n"
     "        self.step(d, tiles, p, v, settle);\n"
     "        // Each further pass knows more tile costs, or has a smaller limit.\n"
     "        while settle && self.pending() {\n            self.step(d, tiles, p, v, true);\n        }\n    }\n",
     "    pub fn advance(&mut self, d: &DeviceRef, tiles: &[Tile], p: Vec3, v: Vec3, settle: bool) {\n"
     "        self.tele = [0; 6];\n"
     "        if self.stopped {\n            return;\n        }\n"
     "        self.step(d, tiles, p, v, settle);\n"
     "        // Each further pass knows more tile costs, or has a smaller limit.\n"
     "        while settle && self.pending() {\n            self.step(d, tiles, p, v, true);\n        }\n"
     "        if !self.stopped {\n"
     "            let waiting = (self.candidates.iter())\n"
     "                .filter(|(id, _)| !self.active.contains_key(id) && !self.jobs.contains(id))\n"
     "                .count();\n"
     "            self.tele[T_PENDING] = (self.jobs.len() + waiting) as u64;\n"
     "        }\n    }\n"
     "    /// Counters of the last `advance`: tiles uploaded, GPU buffer bytes,\n"
     "    /// mesh build us (sync, plus async charged when taken), upload us,\n"
     "    /// evicted tiles, pending tiles. See bench/render020/phone/stream.py.\n"
     "    #[allow(dead_code)]\n"
     "    pub fn telemetry(&self) -> [u64; 6] {\n        self.tele\n    }\n"),
    # eviction count
    ("        self.active.retain(|id, _| {\n            if !keep[*id] {\n"
     "                self.bytes -= self.costs[*id].unwrap_or(0);\n            }\n",
     "        let evict = &mut self.tele[T_EVICT];\n"
     "        self.active.retain(|id, _| {\n            if !keep[*id] {\n"
     "                self.bytes -= self.costs[*id].unwrap_or(0);\n                *evict += 1;\n            }\n"),
    # take async result
    ("            let (id, m) = match tile {\n",
     "            let (id, m, built) = match tile {\n"),
    ("            self.jobs.remove(&id);\n",
     "            self.jobs.remove(&id);\n            self.tele[T_BUILD_US] += built;\n"),
    # sync build
    ("                self.upload(d, id, world::detailed_map(id, self.bake, ATLAS));\n",
     "                let t = Instant::now();\n"
     "                let m = world::detailed_map(id, self.bake, ATLAS);\n"
     "                self.tele[T_BUILD_US] += micros(t);\n"
     "                self.upload(d, id, m);\n"),
]


def patch(src: str) -> str:
    if MARK in src:
        return src
    for i, (old, new) in enumerate(EDITS):
        n = src.count(old)
        assert n == 1, f'stream.py edit {i}: anchor found {n} times'
        src = src.replace(old, new)
    return src


def apply(a: Path) -> None:
    a = Path(a)
    assert a.name == 'apple' and a.parent.name == 'src', f'unexpected clone root {a}'
    f = a / 'geometry.rs'
    old = f.read_text()
    new = patch(old)
    if new != old:
        f.write_text(new)


if __name__ == '__main__':
    import sys
    apply(Path(sys.argv[1]))
