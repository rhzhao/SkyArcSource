// I2-219. CPU-only observation. No new Metal command, resource or wait.
#[link(name = "QuartzCore", kind = "framework")]
extern "C" {
    fn CACurrentMediaTime() -> f64;
}

#[derive(Default)]
struct Submission219 {
    time: f64,
    in_flight: usize,
    battery: isize,
    footprint: u64,
    peak: u64,
    age_ms: f64,
}

// task_info takes a count in natural_t units. The SDK's TASK_VM_INFO rev3
// ends after 21 ledger fields. Request exactly that prefix (84 32-bit words).
// u64 slots 18 and 21 are phys_footprint and ledger_phys_footprint_peak.
// Return zero on failure; the validator cannot mistake it for a measurement.
fn memory219() -> (u64, u64) {
    extern "C" {
        static mach_task_self_: u32;
        fn task_info(task: u32, flavor: u32, out: *mut i32, count: *mut u32) -> i32;
    }
    let mut words = [0u64; 42];
    let mut count = (words.len() * 2) as u32;
    let rc = unsafe { task_info(mach_task_self_, 22, words.as_mut_ptr().cast(), &mut count) };
    if rc == 0 && count >= 44 {
        (words[18], words[21])
    } else {
        (0, 0)
    }
}

struct Probe219 {
    meta: serde_json::Value,
    #[cfg(target_os = "ios")]
    restore: bool,
    vm: (u64, u64),
    checked: Option<Instant>,
    submissions: Vec<Submission219>,
}

#[cfg(target_os = "ios")]
impl Drop for Probe219 {
    fn drop(&mut self) {
        if self.restore {
            unsafe {
                let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
                let _: () = msg_send![device, setBatteryMonitoringEnabled: objc::runtime::NO];
            }
        }
    }
}

impl Probe219 {
    fn new(args: &[String], run: &str, mode: &str) -> Self {
        #[allow(unused_mut)]
        let mut meta = serde_json::json!({
            "schema": 1, "run":run, "mode":mode,
            "selectors": args.iter().filter(|arg| arg.as_str()=="--experiment219").count(),
            "startup_ms": null,
            "recovery":std::env::args().any(|arg|arg=="--meter-recover"),
        });
        #[cfg(target_os = "ios")]
        let restore = unsafe {
            use objc::runtime::{BOOL, NO, YES};
            use std::ffi::{c_char, c_void, CStr};
            extern "C" {
                fn sysctlbyname(
                    name: *const c_char,
                    old: *mut c_void,
                    len: *mut usize,
                    new: *mut c_void,
                    newlen: usize,
                ) -> i32;
            }
            let mut model = [0u8; 128];
            let mut len = model.len();
            if sysctlbyname(
                c"hw.machine".as_ptr(),
                model.as_mut_ptr().cast(),
                &mut len,
                std::ptr::null_mut(),
                0,
            ) == 0
            {
                if let Ok(s) = CStr::from_bytes_until_nul(&model) {
                    meta["model"] = s.to_string_lossy().into_owned().into();
                }
            }
            let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
            let enabled: BOOL = msg_send![device, isBatteryMonitoringEnabled];
            if enabled == NO {
                let _: () = msg_send![device,setBatteryMonitoringEnabled:YES];
            }
            let bundle: *mut Object = msg_send![class!(NSBundle), mainBundle];
            let key: *mut Object =
                msg_send![class!(NSString),stringWithUTF8String:c"CFBundleVersion".as_ptr()];
            let version: *mut Object = msg_send![bundle,objectForInfoDictionaryKey:key];
            let os: *mut Object = msg_send![device, systemVersion];
            for (name, obj) in [("build", version), ("os", os)] {
                if !obj.is_null() {
                    let bytes: *const c_char = msg_send![obj, UTF8String];
                    if !bytes.is_null() {
                        meta[name] = CStr::from_ptr(bytes).to_string_lossy().into_owned().into();
                    }
                }
            }
            enabled == NO
        };
        Self {
            meta,
            #[cfg(target_os = "ios")]
            restore,
            vm: (0, 0),
            checked: None,
            submissions: Vec::with_capacity(3000),
        }
    }

    fn submit(&mut self, pending: &std::collections::VecDeque<CommandBuffer>) {
        let now = Instant::now();
        if self
            .checked
            .is_none_or(|prev| now.duration_since(prev) >= Duration::from_millis(500))
        {
            self.vm = memory219();
            self.checked = Some(now);
        }
        #[cfg(target_os = "ios")]
        let battery: isize = unsafe {
            let device: *mut Object = msg_send![class!(UIDevice), currentDevice];
            msg_send![device, batteryState]
        };
        #[cfg(not(target_os = "ios"))]
        let battery: isize = 0;
        let live = pending
            .iter()
            .filter(|c| {
                !matches!(
                    c.status(),
                    MTLCommandBufferStatus::Completed | MTLCommandBufferStatus::Error
                )
            })
            .count();
        self.submissions.push(Submission219 {
            in_flight: live + 1,
            battery,
            footprint: self.vm.0,
            peak: self.vm.1,
            age_ms: now.duration_since(self.checked.unwrap()).as_secs_f64() * 1000.,
            time: unsafe { CACurrentMediaTime() },
        });
    }

    fn save(&self, path: &std::path::Path) -> io::Result<()> {
        let mut meta = self.meta.clone();
        meta["lab"] =
            serde_json::from_str(&super::lab218::meta_json()).map_err(io::Error::other)?;
        meta["rows"] = self.submissions.len().into();
        let (current, peak) = memory219();
        meta["end_footprint_bytes"] = current.into();
        meta["process_peak_bytes"] = peak.into();
        // After flight and all BufWriters have flushed. Bind each ordered
        // output to this run before writing the final metadata marker.
        let mut files: Vec<String> = vec![
            "flight.csv".into(),
            "nora.csv".into(),
            "route218.csv".into(),
        ];
        if meta["mode"] == "nora-stages" {
            files.push("stages.csv".into());
        }
        if meta["mode"] == "nora-photos" {
            files.extend((1..=nora::PHOTOS.len()).map(|i| format!("Nora-{i:02}.png")));
        }
        let mut sums = serde_json::Map::new();
        for name in files {
            let mut crc = flate2::Crc::new();
            crc.update(&fs::read(path.join(&name))?);
            sums.insert(name, format!("{:08x}", crc.sum()).into());
        }
        meta["files_crc32"] = sums.into();
        let bytes = serde_json::to_vec_pretty(&meta).map_err(io::Error::other)?;
        fs::File::create_new(path.join("nora219.json"))?.write_all(&bytes)
    }
}

impl Trial {
    pub(super) fn submitting(&mut self, pending: &std::collections::VecDeque<CommandBuffer>) {
        if let Some(probe) = &mut self.probe219 {
            probe.submit(pending);
        }
    }
}
