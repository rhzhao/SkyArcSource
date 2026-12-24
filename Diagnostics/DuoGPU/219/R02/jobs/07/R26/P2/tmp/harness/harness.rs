//! P2 R26 harness (NOT RUN; round rule forbids compile/run). Same-source R26
//! peers only. Main thread, when allowed: rustc --edition 2021 --test harness.rs
#![allow(dead_code, unused_imports)]
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/P1/layout.rs"] mod layout;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/C02/light07.rs"] mod light07;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/S1/upper.rs"] mod upper;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/S2/lower.rs"] mod lower;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/S3/index.rs"] mod index;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/S6/dirty.rs"] mod dirty;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/P2/upload.rs"] mod upload;
#[cfg(test)] #[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R26/P2/upload_test.rs"] mod upload_test;
