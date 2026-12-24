#!/usr/bin/env python3
"""Find exact native-grid hit IDs/words from a verified report. Never resample IDs."""
import argparse
import json
from pathlib import Path

from PIL import Image

from gp import load_gp, unpack
from pixels import bounds, location
from verify import FULL, check, full_plane, read_json, source as original


def find(report, shot, label, xy=None, primitive=None, winner=None, source=None):
    result = read_json(report)
    check(result["status"] != "INVALID", "no usable evidence")
    run = next(r for r in result["runs"] if r["label"] == label)
    if shot in result["shots"]:
        item = result["shots"][shot]
    else:
        item = {".gp219":result["east_raw_only"][shot]}
    if source=="color":
        check(xy is not None and "output" in item, "color needs a PNG and an output coordinate")
        x,y=xy
        w,h=item["output"]
        check(0<=x<w and 0<=y<h,"pixel outside output raster")
        def rgba(row):
            with Image.open(original(row,shot+".png")) as im:
                check(im.size==(w,h) and im.mode=="RGBA","PNG changed")
                return im.getpixel((x,y))
        refs=[rgba(r) for r in result["runs"][:5]]
        value=rgba(run)
        return dict(shot=shot,run=label,source=source,output=[w,h],x=x,y=y,rgba=value,
                    A=refs,low=list(map(min,zip(*refs))),high=list(map(max,zip(*refs))),
                    novel=value not in refs)
    check(".gp219" in item or ".hit.npy" in item, "no hit plane")
    if source is None:
        source = "full" if ".hit.npy" in item else "gp"
    check(source in ("gp","full") and (".gp219" if source=="gp" else ".hit.npy") in item,
          "requested plane is absent")
    if source=="full":
        a, _, _ = full_plane(original(run,shot+".hit.npy"))
        k, ids = a[...,1], a[...,3]
        def decode(words):
            return dict(zip(FULL, words))
    else:
        a, _, meta = load_gp(original(run,shot+".gp219"), shot, run["record"],
                              result["plan"].get("gp_registry"),label[0])
        if primitive is not None:
            check(meta["payload"] == "M5-ID", "G1 has no primitive IDs")
            check(0 <= primitive <= 0xffffff,"M5-ID has a 24-bit primitive field")
        k, ids = (a[...,0] >> 24)&7, a[...,0]&0xffffff
        def decode(words):
            return unpack(words, meta["payload"])
    h, w = a.shape[:2]
    row = dict(shot=shot, run=label, source=source, input=[w,h])
    if primitive is not None:
        check(winner in range(2,7) and 0 <= primitive <= 0xffffffff, "specify BLAS/part winner 2..6")
        mask = (k == winner) & (ids == primitive)
        xy = location(mask)
        row.update(pixels=int(mask.sum()), bbox_xyxy=bounds(mask))
        if xy is None:
            return row
    x,y = xy
    check(0 <= x < w and 0 <= y < h,"pixel outside internal raster")
    return dict(row, x=x, y=y, hit=decode(a[y,x].tolist()))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    parser.add_argument("shot")
    parser.add_argument("label")
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--xy",nargs=2,type=int)
    group.add_argument("--primitive",type=int)
    parser.add_argument("--winner",type=int)
    parser.add_argument("--source",choices=("gp","full","color"))
    args=parser.parse_args()
    print(json.dumps(find(**vars(args)),ensure_ascii=False,indent=2))
