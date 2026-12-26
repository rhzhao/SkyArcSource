// Bounds come from the original Mesh in every path. Whether the tentative
// B stream is safe matters only at publication; a failed attempt must not
// suppress bounds for the ordinary geometry rebuilt by startup::settle.
std::thread_local! {
    static CAPTURE: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    static SHARED_OK: std::cell::Cell<bool> = const { std::cell::Cell::new(true) };
}
#[cfg(all(test, target_os = "macos"))]
#[derive(Clone, Copy, Default)]
struct Trace {
    vertices: usize,
    indices: usize,
    shared: usize,
    held: usize,
    capture_time: std::time::Duration,
    shared_time: std::time::Duration,
}
#[cfg(all(test, target_os = "macos"))]
std::thread_local! {
    static TRACE: std::cell::Cell<Option<Trace>> = const { std::cell::Cell::new(None) };
}
#[cfg(all(test, target_os = "macos"))]
fn trace_enabled() -> bool {
    static LOG: OnceLock<bool> = OnceLock::new();
    *LOG.get_or_init(|| std::env::var("SKY261_E2_LOG").as_deref() == Ok("1"))
}
pub(super) struct Build {
    previous: bool,
    previous_shared: bool,
    allowed: bool,
    #[cfg(all(test, target_os = "macos"))]
    previous_trace: Option<Trace>,
    _local: std::marker::PhantomData<std::rc::Rc<()>>,
}
impl Build {
    pub(super) fn enter(atlas: bool, samples: u32) -> Self {
        Self::scope(
            !atlas && samples == 1 && mode().is_some() && !sky_world::plan::studio_attached(),
        )
    }
    fn scope(allowed: bool) -> Self {
        Self {
            previous: CAPTURE.with(|v| v.replace(allowed)),
            previous_shared: SHARED_OK.with(|v| v.replace(true)),
            allowed,
            #[cfg(all(test, target_os = "macos"))]
            previous_trace: TRACE
                .with(|v| v.replace((allowed && trace_enabled()).then(Trace::default))),
            _local: std::marker::PhantomData,
        }
    }
    pub(super) fn enabled(&self) -> bool {
        self.allowed && CAPTURE.with(|v| v.get())
    }
    pub(super) fn shared_ok(&self) -> bool {
        SHARED_OK.with(|v| v.get())
    }
    pub(super) fn permits(&self, published: bool) -> bool {
        self.enabled() && (!published || self.shared_ok())
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn report(&self, published: bool, active: bool) {
        if let Some(t) = TRACE.with(|v| v.get()) {
            eprintln!("SKY261_E2 build published={published} shared_ok={} candidate={active} shared_vertices={} verify_us={} captured_vertices={} captured_indices={} capture_us={} staged={}",self.shared_ok(),t.shared,t.shared_time.as_micros(),t.vertices,t.indices,t.capture_time.as_micros(),t.held);
        }
    }
}
impl Drop for Build {
    fn drop(&mut self) {
        CAPTURE.with(|v| v.set(self.previous));
        SHARED_OK.with(|v| v.set(self.previous_shared));
        #[cfg(all(test, target_os = "macos"))]
        TRACE.with(|v| v.set(self.previous_trace));
    }
}
