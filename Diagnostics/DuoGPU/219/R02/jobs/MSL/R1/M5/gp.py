"""Read G1 v2 RG32Float as two raw little-endian words (GP219v1 wire format). No trusting file size alone or guessing headers."""
import json
from pathlib import Path
import math
import re
import struct
import zlib
import numpy as np

SIZES = {1:(1536,1081), 2:(2853,2007)}
TICKS = (150,264,429,504,549)
KINDS = ("no_ray","miss","air_0","air_1","air_2","city","terrain","invalid")


def require(ok, p, what):
    if not ok:
        raise ValueError(f"{p}: {what}")


def load_gp(p, shot, record):
    with p.open("rb") as f:
        line = f.readline(1024)
    require(line.endswith(b"\n"), p, "bad header")
    tag, w, h, serial, sid, period, t, lib, sha, res, nora, cold, run = line.decode("ascii").split()
    w,h,serial,sid,period,lib,nora,cold = map(int, (w,h,serial,sid,period,lib,nora,cold))
    require(tag=="GP219v1" and cold==0 and nora in (0,1) and serial > 0 and
            re.fullmatch("[A-Za-z0-9-]{1,48}", run) and (w,h) in SIZES.values() and lib in (1,2,3,4) and
            0 <= period <= 3 and math.isfinite(float(t)) and
            re.fullmatch("[0-9a-f]{64}",sha) and re.fullmatch("[0-9a-f]{16}",res) and
            p.stat().st_size == len(line)+w*h*8+4, p, "invalid metadata, warmup or byte count")
    if period in (0,1):
        require(lib == (1 if (w,h)==SIZES[2] else 2+period), p, "wrong specialization")
    if not nora:
        require(1 <= sid <= 56 and (sid-1)//14 == period, p, "wrong survey period")
    if shot.startswith("GP-East/"):
        require(nora and sid == 4 and serial in range(550,580) and serial != 565 and
                shot == f"GP-East/frame-{serial:04d}", p, "east-bank frame mismatch")
        tick = serial-61
    else:
        require(shot == ("Nora-" if nora else "")+f"{sid:02d}", p, "shot mismatch")
        if nora:
            require(1 <= sid <= 5 and serial == TICKS[sid-1]+61, p, "Nora serial mismatch")
            tick = TICKS[sid-1]
    if nora:
        require(period in (0,1) and abs(float(t)-tick/30) < .00001 and
                ((lib==1 and (w,h)==SIZES[2]) or
                 (lib==2+period and (w,h)==SIZES[1])), p, "Nora route mismatch")
    if record is not None:
        c = record["common"]
        require(record["arm"] == "GP" and run == record["run"] and sha == record["library_sha256"]
                and c["resources"] == res and c["period"] == period and c["input"] == [w,h],
                p, "GP header contradicts capture record")
    a = np.memmap(p, mode="r", dtype="<u4", offset=len(line), shape=(h,w,2))
    with p.open("rb") as f:
        f.seek(len(line)+w*h*8)
        require(f.read() == struct.pack("<I", zlib.crc32(a)), p, "GP payload CRC mismatch")
    code, fp = a[...,0], a[...,1].view("<f4")
    magic = int(code[0,0]) >> 28
    require(magic in (13,14) and (code >> 28 == magic).all() and
            np.isfinite(fp).all() and (fp >= 0).all(), p, "unwritten, mixed or invalid values")
    payload = "G1" if magic==13 else "M5-ID"
    known = json.loads(Path(__file__).with_name("fingerprints.json").read_text())
    require(sha == known[str(lib)][payload], p, "unrecognized payload library")
    if magic == 13:
        fields = ("receiver_flags_winner_count","weight_f32")
        require((fp <= 1).all() and not ((fp != 0) & (((code >> 19) & 3) == 0)).any(),
                p, "weight out of range or nonzero on miss")
    else:
        fields = ("water_winner_primitive","distance_f32")
        kind = (code >> 24) & 7
        require((kind < 7).all() and not ((kind == 0) & (code != 0xe0000000)).any()
                and not ((kind < 2) & (((code & 0xffffff) != 0) | (a[...,1] != 0))).any()
                and not ((kind >= 2) & (fp <= 0)).any(), p, "bad winner or overflow")
    return a, fields, dict(tag=tag, payload=payload, run=run,
                           serial=serial, id=sid, period=period, t=t, lib=lib,
                           library_sha256=sha, resources=res)


def unpack(words, payload):
    word, f = words
    scalar = struct.unpack("<f", struct.pack("<I", f))[0]
    if payload == "G1":
        return dict(receiver=word&255, winner=(word>>19)&3, flags=hex(word),
                    candidates=(word>>24)&15, weight=scalar, primitive=None)
    kind = (word>>24)&7
    return dict(water=bool(word&(1<<27)), kind=KINDS[kind],
                primitive=word&0xffffff if kind >= 2 else None, distance=scalar)
