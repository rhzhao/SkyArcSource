use crate::{
    capture::Capture,
    gpu::{Gpu, Settings},
    session::Session,
};
use std::{fmt::Write, fs, path::Path};
use wgpu::{self as w, util::DeviceExt};
pub fn waves(gpu: &Gpu, dir: &Path) {
    let d = &gpu.device;
    let shader = d.create_shader_module(w::ShaderModuleDescriptor {
        label: Some("Web spectrum validation"),
        source: w::ShaderSource::Wgsl(
            concat!(
                include_str!("../shaders/waves.wgsl"),
                r#"
    @group(0) @binding(0) var<storage,read_write> table:array<vec4f>;
    @compute @workgroup_size(64) fn probe(@builtin(global_invocation_id) id:vec3u) {
        let p=table[2u*id.x];table[2u*id.x+1u]=vec4f(swell(p.xy,p.z),1.);
    }"#
            )
            .into(),
        ),
    });
    let pipe = d.create_compute_pipeline(&w::ComputePipelineDescriptor {
        label: None,
        layout: None,
        module: &shader,
        entry_point: Some("probe"),
        compilation_options: Default::default(),
        cache: None,
    });
    let base = include_bytes!("../assets/web-waves.f32");
    let source = d.create_buffer_init(&w::util::BufferInitDescriptor {
        label: None,
        contents: base,
        usage: w::BufferUsages::STORAGE | w::BufferUsages::COPY_SRC,
    });
    let target = d.create_buffer(&w::BufferDescriptor {
        label: None,
        size: base.len() as u64,
        usage: w::BufferUsages::COPY_DST | w::BufferUsages::MAP_READ,
        mapped_at_creation: false,
    });
    let group = d.create_bind_group(&w::BindGroupDescriptor {
        label: None,
        layout: &pipe.get_bind_group_layout(0),
        entries: &[w::BindGroupEntry {
            binding: 0,
            resource: source.as_entire_binding(),
        }],
    });
    let mut e = d.create_command_encoder(&Default::default());
    {
        let mut p = e.begin_compute_pass(&Default::default());
        p.set_pipeline(&pipe);
        p.set_bind_group(0, &group, &[]);
        p.dispatch_workgroups(64, 1, 1);
    }
    e.copy_buffer_to_buffer(&source, 0, &target, 0, base.len() as u64);
    gpu.queue.submit(Some(e.finish()));
    let slice = target.slice(..);
    slice.map_async(w::MapMode::Read, |ok| ok.unwrap());
    let _ = d.poll(w::Maintain::Wait);
    let mut rows = String::from("probe,x,z,t,web_m,native_m,abs_m,slope_x_abs,slope_z_abs\n");
    let mut peak = [0_f32; 3];
    for (i, (a, b)) in base
        .chunks_exact(32)
        .zip(slice.get_mapped_range().chunks_exact(32))
        .enumerate()
    {
        let x: [f32; 8] = bytemuck::pod_read_unaligned(a);
        let y: [f32; 8] = bytemuck::pod_read_unaligned(b);
        assert!(y[7] == 1. && y.iter().all(|a| a.is_finite()));
        let diff = |k: usize| (x[k] - y[k]).abs();
        for (j, v) in peak.iter_mut().enumerate() {
            *v = v.max(diff(j + 4));
        }
        writeln!(
            &mut rows,
            "{i},{},{},{},{},{},{},{},{}",
            x[0],
            x[1],
            x[2],
            x[4],
            y[4],
            diff(4),
            diff(5),
            diff(6)
        )
        .unwrap();
    }
    fs::write(dir.join("waves.csv"), rows).unwrap();
    eprintln!(
        "{} 4096 GPU probes. max [height, dx, dz] {:?}",
        gpu.name, peak
    );
    assert!(peak[0] < 0.002 && peak[1] < 0.0005 && peak[2] < 0.0005);
}
pub fn spray(cap: &Capture, dir: &Path, width: u32) {
    let mut out = String::from(
        "run,tick,left_power,right_power,changed_left,changed_right,energy_left,energy_right\n",
    );
    let mut valid = true;
    let mut stable = String::from("run,tick,changed_channels,peak_abs_byte,total_abs\n");
    let _ = cap.render(&Session::new(0, false), Settings::default());
    for (id, tick) in [(8, 510), (9, 510), (0, 2546), (7, 3600)] {
        let mut state = Session::new(id, false);
        state.seek(tick);
        let mut opt = Settings {
            camera: 6,
            day: true,
            ..Default::default()
        };
        let a = cap.render(&state, opt);
        let rep = cap.render(&state, opt);
        let diff = rep
            .iter()
            .zip(&a)
            .filter(|(x, y)| x != y)
            .map(|(x, y)| x.abs_diff(*y))
            .collect::<Vec<_>>();
        eprintln!(
            "repeat changed {} channels max {:?} sum {}",
            diff.len(),
            diff.iter().max(),
            diff.iter().map(|n| *n as usize).sum::<usize>()
        );
        opt.fx = false;
        let b = cap.render(&state, opt);
        let peak = diff.iter().max().copied().unwrap_or_default();
        writeln!(
            &mut stable,
            "{id},{tick},{},{peak},{}",
            diff.len(),
            diff.iter().map(|v| *v as usize).sum::<usize>()
        )
        .unwrap();
        valid &= peak <= 12 && diff.len() * 10000 < a.len();
        let mut count = [0u32; 2];
        let mut sum = [0u64; 2];
        for (i, (p, q)) in a.chunks_exact(4).zip(b.chunks_exact(4)).enumerate() {
            let side = usize::from((i % width as usize) >= width as usize / 2);
            let diff: u32 = (0..3).map(|j| p[j].abs_diff(q[j]) as u32).sum();
            if diff > 12 {
                count[side] += 1;
            }
            sum[side] += diff as u64;
        }
        let f = state.cur();
        let (left, right) = (f.extra[15], f.extra[16]);
        writeln!(
            &mut out,
            "{id},{tick},{left},{right},{},{},{},{}",
            count[0], count[1], sum[0], sum[1]
        )
        .unwrap();
        valid &= if id == 7 {
            count == [0, 0]
        } else {
            (sum[0] > sum[1]) == (left > right) && count[0] + count[1] > 100
        };
    }
    eprint!("{out}");
    fs::write(dir.join("spray.csv"), out).unwrap();
    fs::write(dir.join("repeat.csv"), stable).unwrap();
    assert!(
        valid,
        "frame stability, lower wing response or spray decay failed"
    );
}
