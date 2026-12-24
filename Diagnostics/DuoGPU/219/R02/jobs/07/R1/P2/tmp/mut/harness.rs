//! P2 harness: real P1/C02/S1/S2/S3 sources + P2 upload.rs. rustc --test only.
#![allow(dead_code, unused_imports)]
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/P1/layout.rs"] mod layout;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/C02/light07.rs"] mod light07;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/S1/upper.rs"] mod upper;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/S2/lower.rs"] mod lower;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/S3/index.rs"] mod index;
#[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/P2/tmp/mut/upload.rs"] mod upload;
#[cfg(test)] #[path = "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/07/R1/P2/upload_test.rs"] mod upload_test;
