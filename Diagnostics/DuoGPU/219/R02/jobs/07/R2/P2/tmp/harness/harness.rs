//! P2 R2 harness (NOT RUN in R2): R2 peer sources + P2 upload.rs.
//! Main thread: rustc --edition 2021 --test harness.rs  (no cargo).
#![allow(dead_code, unused_imports)]
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/P1/layout.rs"] mod layout;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/C02/light07.rs"] mod light07;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/S1/upper.rs"] mod upper;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/S2/lower.rs"] mod lower;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/S3/index.rs"] mod index;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/P2/upload.rs"] mod upload;
#[cfg(test)] #[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R2/P2/upload_test.rs"] mod upload_test;
