// No asset IDs in sealed aggregate telemetry. Evaluate the necessary bound
// only. Never synthesize a Reservation or pass these counts to the planner.
#[allow(dead_code)]
mod admission;
use std::io::{self, BufRead};
fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let v: Vec<u64> = line
            .split_whitespace()
            .map(|x| x.parse().unwrap())
            .collect();
        assert_eq!(v.len(), 4);
        println!(
            "{}",
            admission::anonymous_ceiling(v[0] as usize, v[1], v[2] as usize, v[3])
        );
    }
}
