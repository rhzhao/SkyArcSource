use objc::{class, msg_send, runtime::Object, sel, sel_impl};
use std::ffi::{c_char, c_void, CStr};
type Id = *mut Object;

extern "C" {
    fn sysctlbyname(
        name: *const c_char,
        old: *mut c_void,
        size: *mut usize,
        new: *mut c_void,
        new_size: usize,
    ) -> i32;
}

fn machine() -> String {
    let mut buf = [0u8; 128];
    let mut n = buf.len();
    unsafe {
        if sysctlbyname(
            c"hw.machine".as_ptr(),
            buf.as_mut_ptr().cast(),
            &mut n,
            std::ptr::null_mut(),
            0,
        ) == 0
            && n > 1
            && n <= buf.len()
        {
            return String::from_utf8_lossy(&buf[..n - 1]).into_owned();
        }
    }
    "unknown".into()
}
unsafe fn text(obj: Id) -> String {
    if obj.is_null() {
        return String::new();
    }
    let p: *const c_char = msg_send![obj, UTF8String];
    if p.is_null() {
        return String::new();
    }
    // SAFETY: NSString.UTF8String returned a non-null, NUL-terminated buffer.
    // The source object stays alive in the caller's autorelease pool. Copy
    // the bytes into an owned String before the pool can drain.
    unsafe { CStr::from_ptr(p) }.to_string_lossy().into_owned()
}
pub fn heat() -> isize {
    unsafe {
        let info: Id = msg_send![class!(NSProcessInfo), processInfo];
        msg_send![info, thermalState]
    }
}

pub fn identity() -> (String, String, String) {
    let (build, os) = unsafe {
        let bundle: Id = msg_send![class!(NSBundle), mainBundle];
        let key: Id = msg_send![class!(NSString),stringWithUTF8String:c"CFBundleVersion".as_ptr()];
        let version: Id = msg_send![bundle,objectForInfoDictionaryKey:key];
        let info: Id = msg_send![class!(NSProcessInfo), processInfo];
        let sys: Id = msg_send![info, operatingSystemVersionString];
        (text(version), text(sys))
    };
    (build, os, machine())
}

// Match I2's TASK_VM_INFO_REV3 prefix. Called at the two meter boundaries
// only. This includes the whole process (and the retained report itself).
pub fn footprint() -> Option<u64> {
    extern "C" {
        static mach_task_self_: u32;
        fn task_info(task: u32, flavor: u32, out: *mut i32, count: *mut u32) -> i32;
    }
    let mut words = [0u64; 42];
    let mut count = (words.len() * 2) as u32;
    // SAFETY: mach/task_info.h uses natural_t counts (84 32-bit words).
    // The aligned, writable array lives throughout the synchronous call.
    // Only consume phys_footprint when the returned prefix contains it.
    let result = unsafe { task_info(mach_task_self_, 22, words.as_mut_ptr().cast(), &mut count) };
    (result == 0 && count >= 38 && words[18] > 0).then_some(words[18])
}

// Transfer the join handle on exit. Normal completion still joins from tick
// only once is_finished() is true. No UIKit or borrowed Client state escapes.
pub(super) fn retire<F: FnOnce() + Send + 'static>(task: F) {
    extern "C" {
        fn dispatch_get_global_queue(priority: isize, flags: usize) -> *mut c_void;
        fn dispatch_async_f(
            queue: *mut c_void,
            context: *mut c_void,
            work: extern "C" fn(*mut c_void),
        );
    }
    extern "C" fn finish<F: FnOnce() + Send + 'static>(context: *mut c_void) {
        // SAFETY: dispatch_async_f invokes this function once with the same
        // boxed F. Nothing else has ownership after Box::into_raw below.
        let work = unsafe { Box::from_raw(context.cast::<F>()) };
        let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            objc::rc::autoreleasepool(|| work());
        }));
        if result.is_err() {
            eprintln!("Duo meter exit retirement unconfirmed");
        }
    }
    // SAFETY: DISPATCH_QUEUE_PRIORITY_DEFAULT and flags=0 select the
    // system global queue. F owns every captured value and is Send + 'static.
    unsafe {
        let queue = dispatch_get_global_queue(0, 0);
        dispatch_async_f(queue, Box::into_raw(Box::new(task)).cast(), finish::<F>);
    }
}
