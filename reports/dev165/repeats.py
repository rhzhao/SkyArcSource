"""For every changed pixel, look for an exact RGBA match in another old capture."""
import csv, sys, hashlib
from pathlib import Path
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
work = Path(sys.argv[1])
read = lambda path: np.asarray(Image.open(path).convert("RGBA"), dtype=np.int16)
with (HERE/"checks/repeats.csv").open("w") as dest:
    out=csv.writer(dest)
    out.writerow(("mode","view","different_pixels","outside_repeats","largest_new_delta","old_capture_hashes"))
    for filename in ("dev-frames", "apple-frames"):
        for row in csv.DictReader((HERE/"checks"/(filename+".csv")).open()):
            if int(row["pixels"])==0:
                continue
            mode=row["mode"]
            name=row["id"]+".png"
            if mode=="a1":
                new=work/"a1"/name
                old=HERE.parent/"apple164/frames"/name
                runs=["native-old-*"]
            else:
                new=work/(mode+"deliver")/name
                old=work/(mode+"reference")/name
                runs=[mode+"-old-*"]
                if mode=="pics":
                    runs += ["add-old-*"]
                    if int(row["id"]) < 45:
                        runs += ["full-old-*"]
            candidate=read(new)
            sources=[old]+sorted({folder/name for pat in runs for folder in work.glob(pat) if (folder/name).is_file()})
            diffs=[np.abs(candidate-read(file)).max(axis=2) for file in sources]
            unmatched=np.minimum.reduce(diffs)
            values=(mode,row['id'],(diffs[0]>0).sum(),(unmatched>0).sum(),unmatched.max())
            print(*values)
            out.writerow((*values," ".join(hashlib.sha256(s.read_bytes()).hexdigest() for s in sources)))
