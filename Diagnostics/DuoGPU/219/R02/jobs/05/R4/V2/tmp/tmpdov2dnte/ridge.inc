{
            let cascade = x == 3072. && (z == -5120. || z == -6144.);
            // Keep boundary midpoints in the exterior tiles to prevent 16/32 m T-junctions.
            for v in 0..32 {
                for u in 0..32 {
                    let q = (j * 64 + 2 * v) * NODES + i * 64 + u * 2;
                    let q = q as u32;
                    if cascade {
                        let stride = NODES as u32;
                        for a in [q, q + 1, q + stride, q + stride + 1] {
                            m.indices.extend([a, a + stride, a + 1, a + 1, a + stride, a + stride + 1]);
                        }
                    } else if u == 0 || v == 0 || u == 31 || v == 31 {
                        for (a, b, outside) in [
                            (q, q + 2 * NODES as u32, u == 0),
                            (q + 2 * NODES as u32, q + 2 * NODES as u32 + 2, v == 31),
                            (q + 2 * NODES as u32 + 2, q + 2, u == 31),
                            (q + 2, q, v == 0),
                        ] {
                            if outside {
                                let mid = (a + b) / 2;
                                m.indices.extend([
                                    a,
                                    mid,
                                    q + NODES as u32 + 1,
                                    mid,
                                    b,
                                    q + NODES as u32 + 1,
                                ]);
                            } else {
                                m.indices.extend([a, b, q + NODES as u32 + 1]);
                            }
                        }
                    } else {
                        m.indices.extend([
                            q,
                            q + 2 * NODES as u32,
                            q + 2,
                            q + 2,
                            q + 2 * NODES as u32,
                            q + 2 * NODES as u32 + 2,
                        ]);
                    }
                }
            }
}
