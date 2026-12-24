#[derive(Default)]
struct Life {
    stop: Option<&'static str>,
    pending: Option<CommandBuffer>,
    closed: bool,
}
#[derive(Default)]
pub(super) struct Control(Mutex<Life>);

struct Stamp {
    start: f64,
    end: f64,
    submit_us: f64,
    wall_ms: f64,
    h0: isize,
    h1: isize,
}
impl Control {
    pub(super) fn cancel(&self, reason: &'static str) {
        // Serialize with commit, including a BLAS build. No next command
        // can slip in after cancellation. Wait only for scheduling on suspend.
        let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
        if life.closed {
            return;
        }
        life.stop.get_or_insert(reason);
        if reason == "background" {
            // Do not retain a second command beyond worker retirement. The
            // callback only sends a receipt, it never acquires this lock.
            if let Some(cmd) = life.pending.as_ref() {
                cmd.wait_until_scheduled()
            }
        }
    }
    pub(super) fn drain_after_panic(&self) {
        let pending = {
            let mut life = self.0.lock().unwrap_or_else(|p| p.into_inner());
            life.closed = true;
            life.pending.take()
        };
        if let Some(cmd) = pending {
            cmd.wait_until_completed()
        }
    }
    pub(super) fn stopped(&self) -> Option<&'static str> {
        self.0.lock().unwrap_or_else(|p| p.into_inner()).stop
    }
    fn check(&self) -> Result<(), String> {
        if self.stopped().is_some() {
            Err("cancelled".into())
        } else {
            Ok(())
        }
    }
    fn close(&self) -> Option<&'static str> {
        let mut state = self.0.lock().unwrap_or_else(|p| p.into_inner());
        state.closed = true;
        state.stop
    }
}
