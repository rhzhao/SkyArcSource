"""Materialize isolated review copies once. Replays verify existing files."""
from pathlib import Path
import patch
from verify import BASE, JOB, LIBS, main


def materialize():
    if JOB != Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F2/R1/F2"):
        raise ValueError("run from the assigned F2 R1 folder")
    for mode in ("split", "on"):
        out = JOB / "generated" / mode
        if out.resolve() != out:
            raise ValueError("unexpected path redirection")
        out.mkdir(parents=True, exist_ok=True)
        for lib in LIBS:
            name = lib + ".metal"
            data = patch.transform((BASE / "A1" / name).read_bytes().decode(), mode).encode()
            path = out / name
            if path.is_symlink():
                raise ValueError("refusing redirected output")
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(data)
            if path.read_bytes() != data:
                raise ValueError(f"{name} review copy differs, retain and investigate")


if __name__ == "__main__":
    main()
    materialize()
