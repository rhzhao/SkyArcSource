"""G2 preselected images. Reading the anonymous images only. Originals unchanged."""
from pathlib import Path
from PIL import Image, ImageDraw
import csv, os
HOME = Path(__file__).resolve().parent
BLIND = HOME.parents[1] / "maclab" / "blind"
BATCHES = ((1,8,15), (23,30), (31,60,90), (91,120,150), (151,180,210), (211,240,270))

def read_index():
    with (BLIND / "index.csv").open(newline="") as src:
        records = list(csv.DictReader(src))
    assert len(records) == 270
    for n, record in enumerate(records, 1):
        tag = f"{n:03d}"
        kind = "K" if n<31 else "M"+str((n-31)//60+1)
        seq = 0 if n<31 else (n-31)%60+1
        assert (record['id'],record['group'],int(record['seq'])) == (tag,kind,seq)
        for side in 'LR':
            name = tag+"-"+side+(".png" if n<31 else ".bgra")
            assert name==record[side]
        assert dims(record)==(1536,1081) or (n<=30 and dims(record)==(2853,2007))
    return records

def dims(rec):
    return int(rec["width"]),int(rec["height"])

def original(rec,side):
    path = BLIND / rec[side]
    if rec['group']=='K':
        with Image.open(path) as image:
            assert image.size == dims(rec)
            return image.convert('RGBA')
    data=path.read_bytes()
    w,h=dims(rec)
    assert len(data)==4*w*h
    return Image.frombytes("RGBA", (w,h),data,"raw","BGRA",0,1)

def preview(batch,records):
    name = "initial/" + "_".join(f"{n:03d}" for n in batch) + "-LR.png"
    out = Image.new("RGB",(1444,len(batch)*530),(15,15,15))
    draw = ImageDraw.Draw(out)
    for r,n in enumerate(batch):
        rec=records[n-1]
        for s,side in enumerate("LR"):
            x,y=s*724,r*530
            frame=original(rec,side).convert("RGB")
            frame.thumbnail((720,507),Image.Resampling.LANCZOS)
            out.paste(frame,(x,y+22))
            draw.text((x+8,y+3),f"{rec['id']}    {side}    {rec['group']}  {rec['seq']}   {rec['width']}x{rec['height']}",fill="white")
    out.save(HOME / name,compress_level=1)
    return name
if __name__=="__main__":
    (HOME/"initial").mkdir(exist_ok=True)
    records=read_index()
    print([preview(batch,records) for batch in BATCHES])
