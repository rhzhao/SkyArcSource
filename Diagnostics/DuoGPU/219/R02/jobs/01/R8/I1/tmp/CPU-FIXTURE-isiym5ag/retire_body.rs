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
