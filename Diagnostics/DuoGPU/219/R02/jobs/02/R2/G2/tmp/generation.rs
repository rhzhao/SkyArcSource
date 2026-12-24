// Process-local token. Cross-process comparisons additionally require a
// common recording/session identifier. Exhaustion permanently disables G2.
use std::sync::atomic::{AtomicU32, Ordering};
static NEXT: AtomicU32 = AtomicU32::new(1);
pub(super) fn next(mode: &str) -> u32 {
    if std::env::var_os("SKYARC_G2_219").as_deref() != Some(std::ffi::OsStr::new(mode)) {
        return 0;
    }
    let mut current = NEXT.load(Ordering::Relaxed);
    while let Some(next) = current.checked_add(1) {
        match NEXT.compare_exchange_weak(current, next, Ordering::Relaxed, Ordering::Relaxed) {
            Ok(_) => return current,
            Err(actual) => current = actual,
        }
    }
    0
}
