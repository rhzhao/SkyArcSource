"""Read G1 v2 RG32Float as two raw little-endian words (GP219v1 wire format). No trusting file size alone or guessing headers."""
from registry import authorize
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


def library_for(period, quality, weather=0, route=None):
    # scene.rs selects the entire command first. Night=5 is a town PSO,
    # not a frame library. gp219.rs explicitly refuses lib outside 1..=4.
    if type(period) is not int or period not in range(4) or quality not in (1,2):
        raise ValueError("invalid period or quality")
    if type(weather) is not int or weather < 0:
        raise ValueError("invalid weather")
    if route is not None:
        require(route.get("mixed_night") is False and route.get("map") is False and
                route.get("preview") is False, "route", "unsupported mixed or preview GP")
        if route.get("eligible") is False:
            require(route.get("library")==1 and route.get("reason") in
                    ("uniform_mismatch","specialization_unavailable"),"route","unproven HW selection")
            return 1
    if quality==2 or period==2:
        return 1
    return (2, 2 if weather else 3, 1, 4)[period]


def check_g1(bits, p):
    """The D classification must be reachable in the G1 v2 execution graph."""
    tag = bits & 255
    outer, glass, emitted, issued, first, reset, changed, valid, accepted, terrain, air = (
        bool(bits & (1 << bit)) for bit in range(8,19))
    winner, count = (bits >> 19)&3, (bits >> 24)&15
    coat, mask, night = (bool(bits & (1 << bit)) for bit in (21,22,23))
    pane = tag in (1,2,3,4,5)
    water = tag in (7,31,118,119,120)
    facade = tag in (32,37,63,59,108)
    ok = ((pane or water or facade or tag in (0,49)) and first==reset and
          changed<=reset<=issued<=emitted and accepted<=valid<=first and
          terrain<=emitted and air<=emitted and (not count or reset) and (not changed or count) and
          ((winner==3 and terrain) or winner==(2 if accepted else 1 if air else 0)) and
          (not emitted or tag not in (0,3,49)) and (pane or not (coat or mask)))
    if night:
        ok &= not (glass or outer or terrain or air) and (not emitted or tag in (7,31,119,120))
    else:
        if pane:
            ok &= outer and (not glass or (not coat and mask and tag!=3)) and (not emitted or glass)
        else:
            ok &= glass==facade and (tag!=49 or outer)
        ok &= water or issued==emitted
    if tag==0:
        ok &= bits in (0xd0000000,0xd0800000)
    require(ok,p,f"invalid G1 event chain {bits:#010x}")


def load_gp(p, shot, record, registry=None, role=None):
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
    q = 1 if (w,h)==SIZES[1] else 2
    c = record["common"] if record else {}
    frame = record["frames"][shot] if record else {}
    require(lib == library_for(period,q,c.get("weather",0),frame.get("selection")), p, "wrong specialization")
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
        require(c["quality"]==q and frame["library"]==lib and frame["serial"]==serial and
                abs(float(frame["camera"]["t"])-float(t)) < .00001, p, "GP frame route/pose mismatch")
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
    authorize(registry, role, lib, payload, sha)
    if magic == 13:
        fields = ("receiver_flags_winner_count","weight_f32")
        for bits in np.unique(code):
            check_g1(int(bits),p)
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
