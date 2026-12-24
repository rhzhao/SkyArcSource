//! Joins only final, immutable CSV snapshots after Trial::flush. I2 still owns
//! the route, stage checks, metadata, device receipts and file checksums.
use std::path::Path;
#[path = "tail_io.rs"]
pub(super) mod tail;
const FRAME: &str = "serial,pages,parents,draws,uploads,parent_hash,a_hash";
const LEDGER:&str="serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid";
const ROUTE:&str="serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin";
const FLIGHT:&str="id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather";
const NORA:&str="serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed";
fn read(
    dir: &Path,
    name: &str,
    header: &str,
    meta: Option<&serde_json::Value>,
) -> Result<Vec<Vec<String>>, String> {
    let bytes = tail::small(dir, name).map_err(|e| format!("{name}: {e}"))?;
    if let Some(m) = meta {
        let mut crc = flate2::Crc::new();
        crc.update(&bytes);
        if m["files_crc32"][name] != format!("{:08x}", crc.sum()) {
            return Err(format!("CRC {name}"));
        }
    }
    let text = String::from_utf8(bytes).map_err(|e| e.to_string())?;
    let mut lines = text.lines();
    if !text.ends_with('\n') || lines.next() != Some(header) {
        return Err(format!("incomplete {name}"));
    }
    let width = header.split(',').count();
    let rows: Vec<Vec<String>> = lines
        .map(|s| s.split(',').map(String::from).collect())
        .collect();
    if rows.len() != 690 || rows.iter().any(|r| r.len() != width) {
        return Err(format!("wrong shape {name}"));
    }
    Ok(rows)
}
pub(super) fn join(dir: &Path, meta: &serde_json::Value) -> Result<(), String> {
    let v1 = read(dir, "v1.frames.csv", LEDGER, None)?;
    let v3 = read(dir, "v3.frames.csv", FRAME, None)?;
    let flight = read(dir, "flight.csv", FLIGHT, Some(meta))?;
    let nora = read(dir, "nora.csv", NORA, Some(meta))?;
    let route = read(dir, "route218.csv", ROUTE, Some(meta))?;
    let (mut submit, mut gpu, mut presented) = (0., 0., 0.);
    for i in 0..690 {
        let (a, b, f, t, r) = (&v1[i], &v3[i], &flight[i], &nora[i], &route[i]);
        let serial = (i + 1).to_string();
        let number = |v: &String| {
            v.parse::<f64>()
                .ok()
                .filter(|v| v.is_finite())
                .ok_or_else(|| format!("invalid stamp {serial}"))
        };
        let (sub, start, end, show) = (
            number(&t[14])?,
            number(&f[30])?,
            number(&f[31])?,
            number(&f[29])?,
        );
        if t[0] == serial && t[20] != "1" {
            return Err(if i == 689 {
                "missing final presentation callback 690".to_owned()
            } else {
                format!("missing presentation callback {serial}")
            });
        }
        if t[0] != serial
            || t[1] != f[0]
            || t[2] != f[4]
            || t[3..6] != r[3..6]
            || f[32] != "4"
            || f[33] != "0"
            || !(submit < sub && sub <= start && gpu < start && start < end)
            || !((show == 0. && t[21] == "0") || (t[21] == "1" && show >= end && show > presented))
        {
            return Err(format!(
                "missing submit, completion or presentation callback {serial}"
            ));
        }
        submit = sub;
        gpu = start;
        if show > 0. {
            presented = show;
        }
        let count = |v: &String| {
            v.parse::<u64>()
                .map_err(|_| format!("invalid route count {serial}"))
        };
        let (n, rejected, tris, removed) =
            (count(&r[7])?, count(&r[8])?, count(&r[9])?, count(&r[10])?);
        if a[0] != serial
            || b[0] != serial
            || r[0] != serial
            || a[1] != "VO"
            || r[1] != "VO"
            || a[2] != b[1]
            || a[3] != "22"
            || a[2] != "23"
            || count(&a[5])? > count(&a[4])?
            || a[4..6] != b[2..4]
            || a[6..10] != r[7..11]
            || a[10..13] != b[4..7]
            || a[13] != a[12]
            || a[14] != "1"
            || b[4] != v3[0][4]
            || b[4..]
                .iter()
                .any(|x| x.len() != 16 || !x.bytes().all(|c| c.is_ascii_hexdigit()))
            || r[11] != "VO"
            || r[12] != "VO"
            || r[15] != "A"
            || rejected > n
            || rejected >= u64::from(u32::MAX)
            || removed > tris
        {
            return Err(format!("V1/V3/route mismatch {serial}"));
        }
    }
    Ok(())
}
