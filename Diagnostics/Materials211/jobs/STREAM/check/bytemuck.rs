pub unsafe trait Pod: Copy + 'static {}
unsafe impl Pod for u16 {} unsafe impl Pod for u32 {} unsafe impl Pod for u8 {}
pub fn cast_slice<A: Pod, B: Pod>(a: &[A]) -> &[B] {
    let n = std::mem::size_of_val(a) / std::mem::size_of::<B>();
    unsafe { std::slice::from_raw_parts(a.as_ptr().cast(), n) }
}
