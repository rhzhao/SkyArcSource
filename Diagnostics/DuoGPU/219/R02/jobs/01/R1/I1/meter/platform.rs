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
