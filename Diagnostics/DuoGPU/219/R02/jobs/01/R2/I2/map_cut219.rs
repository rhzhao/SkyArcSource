// I2 map-only overlay. No new draw, queue, wait, flight sample or file writer.
pub(super) mod map_cut219 {
    use super::super::lab218;
    use super::{CommandBufferRef, MetalDrawableRef, Object, Scene, View};
    use block2::RcBlock;
    use objc::{msg_send, sel, sel_impl};
    use serde_json::{json, Value};
    use std::sync::{
        atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed},
        OnceLock,
    };

    #[link(name = "QuartzCore", kind = "framework")]
    extern "C" {
        fn CACurrentMediaTime() -> f64;
    }

    static RUN: OnceLock<String> = OnceLock::new();
    static OPEN: AtomicBool = AtomicBool::new(false);
    static FRAMES: AtomicUsize = AtomicUsize::new(0);

    pub(super) fn init() {
        if !lab218::diag_on() {
            return;
        }
        let args: Vec<_> = std::env::args().collect();
        let count = |key: &str| args.iter().filter(|s| s.as_str() == key).count();
        if !["--map", "--run", "--map-cut219", "--diag219"]
            .iter()
            .all(|k| count(k) == 1)
            || [
                "--duo",
                "--fly",
                "--verify",
                "--verify-tour",
                "--experiment219",
                "--rt-off",
                "--meter",
                "--meter-recover",
            ]
            .iter()
            .any(|k| count(k) != 0)
        {
            return;
        }
        let Some(arg) = args.windows(2).find(|p| p[0] == "--run") else {
            return;
        };
        let label = &arg[1];
        if label.starts_with("map-")
            && label.len() <= 48
            && label
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'-')
        {
            if RUN.set(label.clone()).is_err() {
                event("invalid", json!({"reason":"renderer restarted"}));
                return;
            }
            OPEN.store(true, Relaxed);
            event("renderer", json!({}));
        }
    }
    fn now() -> f64 {
        unsafe { CACurrentMediaTime() }
    }
    pub(crate) fn begin() -> Option<f64> {
        OPEN.load(Relaxed).then(now)
    }
    pub(crate) fn event(kind: &str, mut data: Value) {
        if let Some(run) = RUN.get() {
            data["run"] = run.as_str().into();
            data["event"] = kind.into();
            data["s"] = now().into();
            eprintln!("DuoMap219 {data}");
        }
    }
    pub(super) fn ready() {
        if begin().is_none() {
            return;
        }
        event(
            "ready",
            json!({"lab":serde_json::from_str::<Value>(&lab218::meta_json()).ok()}),
        );
        event(
            "load",
            json!({"detail":serde_json::from_str::<Value>(&lab218::load_json()).ok()}),
        );
    }
    pub(super) fn draw(is_map: bool) -> Option<f64> {
        let t = begin()?;
        if !is_map {
            OPEN.store(false, Relaxed);
            event("invalid", json!({"reason":"left map"}));
            return None;
        }
        Some(t)
    }

    pub(super) fn capture(
        start: Option<f64>,
        scene: Option<&Scene>,
        cmd: &CommandBufferRef,
        drawable: &MetalDrawableRef,
        v: &View,
        input: [u32; 2],
        out: [u32; 2],
        fx: bool,
        allocated: u64,
        encode_ms: f64,
        drawable_ms: f64,
    ) -> Option<Value> {
        let start = start?;
        let Some(scene) = scene else {
            event(
                "shell",
                json!({"start_s":start,"quality":v.quality,"period":v.period}),
            );
            return None;
        };
        let serial = FRAMES.fetch_add(1, Relaxed) + 1;
        if serial > 60 {
            return None;
        }
        let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj, presentedTime] };
            event("present", json!({"serial":serial,"present_s":t}));
        });
        let complete = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let a: f64 = unsafe { msg_send![obj, GPUStartTime] };
            let b: f64 = unsafe { msg_send![obj, GPUEndTime] };
            let status: isize = unsafe { msg_send![obj, status] };
            event(
                "complete",
                json!({"serial":serial,"gpu_start_s":a,"gpu_end_s":b,"status":status}),
            );
        });
        unsafe {
            let p: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
            let c: *mut Object = std::ptr::from_ref(&*complete).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:p];
            let _: () = msg_send![cmd,addCompletedHandler:c];
        }
        let (uploads, charged_bytes) = scene.uploaded();
        Some(
            json!({"serial":serial,"start_s":start,"quality":v.quality,"period":v.period,
            "rt":v.rays,"fx":fx,"preview":v.preview,"w":input[0],"h":input[1],
            "out_w":out[0],"out_h":out[1],"library":scene.experiment218.library,
            "allocated_bytes":allocated,"encode_ms":encode_ms,"drawable_ms":drawable_ms,
            "uploads":uploads,"charged_bytes":charged_bytes,"streaming":scene.streaming(),
            "camera":v.camera,"x":v.pose.p.x,"y":v.pose.p.y,"z":v.pose.p.z}),
        )
    }
    pub(super) fn submitted(row: Option<Value>, stamp: Option<f64>) {
        if let Some(mut row) = row {
            row["submit_s"] = stamp.into();
            event("frame", row);
        }
    }
}
