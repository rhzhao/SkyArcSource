set -euo pipefail
export S=/Volumes/SkyArcStorage/Workspace/SkyArcEngine H=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01 D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02 O=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown P=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07 R=/Volumes/SkyArcStorage/Deliveries/DuoGPU219 OUT=/Volumes/SkyArcStorage/Deliveries/DuoGPU231
export W=$H/work/solar225 T=$D K=$S/bench/render032 TMPDIR=$P/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$S/bench/render032 CARGO_NET_OFFLINE=true
cd "$P"
