// I2 R8: this module exists only in the isolated use build.
mod use_ticket219 {
    use super::super::lab218::{self, Stats};
    use super::{CommandBufferRef, MetalDrawableRef, Object};
    use block2::RcBlock;
    use objc::{msg_send, sel, sel_impl};
    use std::sync::{OnceLock, atomic::{AtomicU64, Ordering}};

    static ACTIVE: OnceLock<bool> = OnceLock::new();
    static NEXT: AtomicU64 = AtomicU64::new(1);
    pub(super) fn active() -> bool {
        *ACTIVE.get_or_init(|| {
            let args = std::env::args().collect::<Vec<_>>();
            args.iter().filter(|s| *s == "--diag219").count() == 1
                && args.windows(2).any(|w| w[0] == "--diag219" && w[1] == "use")
                && args.iter().filter(|s| s.starts_with("--")).all(|s|
                    matches!(s.as_str(), "--diag219"|"--run"|"--map"|"--fly"|"--period"|"--quality"))
        })
    }
    #[derive(Clone, Copy)]
    pub(super) struct Ticket { epoch: u64, drawable: u64, stats: Stats }
    impl Ticket {
        fn row(self, phase: &str, value: f64, observed: u64) {
            let value = if value.is_finite() { value } else { -1. };
            eprintln!(r#"Duo219 ticket {{"epoch":{},"drawable_id":{},"observed":{},"gen":{},"seq":{},"library":{},"phase":"{}","value":{}}}"#,
                      self.epoch,self.drawable,observed,self.stats.gen,self.stats.seq,self.stats.library,phase,value);
        }
        pub(super) fn submitted(self) {
            self.row("submitted",1.,self.drawable);
            lab218::use_submitted(&self.stats);
        }
        fn complete(self, status: isize) {
            self.row("completed",status as f64,self.drawable);
            lab218::use_completed(&self.stats,status == 4);
        }
        fn presented(self, id: u64, t: f64) {
            self.row("presented",t,id);
            lab218::use_presented(&self.stats,if id == self.drawable && id != 0 { t } else { 0. });
        }
    }
    pub(super) fn arm(cmd: &CommandBufferRef, drawable: &MetalDrawableRef, stats: Stats) -> Ticket {
        let ticket = Ticket { epoch:NEXT.fetch_add(1,Ordering::Relaxed),
            drawable:unsafe { msg_send![drawable,drawableID] }, stats };
        let shown = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let t: f64 = unsafe { msg_send![obj,presentedTime] };
            let id: u64 = unsafe { msg_send![obj,drawableID] };
            ticket.presented(id,t);
        });
        let done = RcBlock::new(move |raw: *mut std::ffi::c_void| {
            let obj = raw.cast::<Object>();
            let status: isize = unsafe { msg_send![obj,status] };
            ticket.complete(status);
        });
        unsafe {
            let p: *mut Object = std::ptr::from_ref(&*shown).cast_mut().cast();
            let c: *mut Object = std::ptr::from_ref(&*done).cast_mut().cast();
            let _: () = msg_send![drawable,addPresentedHandler:p];
            let _: () = msg_send![cmd,addCompletedHandler:c];
        }
        ticket
    }
}
