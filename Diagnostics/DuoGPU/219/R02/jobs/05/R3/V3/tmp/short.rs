// Only index width in the original draw governs eligibility. A u32 copy
// fixes the proof draw's alignment but cannot legalize an original u16 draw.
pub const SHORT_PAGE: usize = 3;
pub fn protected_slots(
    pages: impl Iterator<Item = (usize, u32, u32, bool)>,
) -> Result<[u32; 2], String> {
    let mut interval = [0, 0];
    let mut previous = 0;
    for (i, (page, main, witness, target)) in pages.enumerate() {
        let short = page == SHORT_PAGE;
        if page == 0 || page < previous || main != if short {2} else {4}
            || witness != 4 || short && target {
            return Err(format!("V-B page, width or short target at slot {i}"));
        }
        if short {
            let index=u32::try_from(i).map_err(|_| "slot overflow")?;
            if previous != page { interval[0]=index; }
            interval[1]=index.checked_add(1).ok_or("slot overflow")?;
        }
        previous=page;
    }
    Ok(interval)
}

pub fn verify_short(page:usize, target:bool, meta:[u32;4], z:[f32;4], expected:Args, proposal:Args) -> Result<(),String> {
    if page==SHORT_PAGE && (target || meta[1..]!=[0,2,0] || z!=[0.;4] || proposal!=expected) {
        return Err("V-B short page must be exempt and unchanged".into());
    }
    Ok(())
}
