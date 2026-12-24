"""Offline join of three independently registered full ray runs to GP and LOAD."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

import numpy as np

import binding
from hit_guard import EFFECTS, Key, Sample, SITES, compare_frame, require


def fingerprint(value):
    return sha256(json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def scope(t):
    return fingerprint([t.snapshot,t.shot,t.frame,t.camera,t.raw_sha,t.reach_sha,t.identity,t.hit_sha,sha256(t.routes).hexdigest(),t.raw.shape])


def context(rec):
    return fingerprint({k:v for k,v in rec["common"].items() if k!="package"})


@dataclass(frozen=True)
class Full:
    arm: str
    run: str
    package: str
    library: str
    scope: str
    serial: int
    context: str
    samples: tuple

    def digest(self):
        # Include exact integer words, ordered samples, source run and scope.
        h = sha256(fingerprint([self.arm,self.run,self.package,self.library,self.scope,
                               self.serial,self.context]).encode())
        for s in self.samples:
            h.update(bytes.fromhex(fingerprint(asdict(s))))
        return h.hexdigest()


def join_samples(t, rows, arm, samples, planes):
    """Single-sample opaque replay only. Every pixel is required, even no-ray."""
    gp,city,loads,reads = planes
    h,w = t.raw.shape
    frame = scope(t)
    require(type(samples) is tuple and len(samples)==h*w,"incomplete full frame")
    seen = set()
    for s in samples:
        require(type(s) is Sample and type(s.key) is Key,"unknown full sample")
        k = s.key
        y,x = k.y,k.x
        require(k.frame == frame and type(x) is int and 0<=x<w and type(y) is int and 0<=y<h
                and type(k.sample) is int and k.sample==0 and k.mirror_view is False
                and (x,y) not in seen,"wrong frame/pixel/sample or duplicate")
        seen.add((x,y))
        site = (int(city[y,x,0])>>24)&7
        require(k.receiver==SITES[site] and s.generations==(t.snapshot,)*len(EFFECTS)
                and s.winner==tuple(map(int,gp[y,x])),"wrong receiver, generation or winner")
        require(s.reach_bits==(int(reads[y,x,1]) if site else None),"wrong ray reach")
        c = s.city_hit
        require((c is not None)==bool(city[y,x,1]),"missing or spurious accepted city")
        if c is not None:
            raw = int(t.raw[y,x]) & 0xffffff
            require(c.primitive_id == raw == (int(city[y,x,0]) & 0xffffff)
                    == (int(reads[y,x,0]) & 0xffffff) == (int(loads[y,x,0]) & 0xffffff)
                    == (int(loads[y,x,1]) & 0xffffff)
                    and c.distance_bits==int(city[y,x,1])
                    and c.packed_material==tuple(map(int,rows[raw])),f"{arm} city/row mismatch at {x},{y}")



def verify_frame(shot,snapshot,candidate,runs,pages,truth,table,frames,registry):
    """registry[arm] = independently frozen SHA256 of that arm's Full record."""
    require(type(table) is binding.TwinRows,"missing material ledger")
    planes = {}
    result = binding.verify(shot,snapshot,candidate,runs,pages,truth,_retain=planes)
    rows = table.rows(truth)
    arms = ("off","split",candidate)
    require(set(frames)==set(registry)==set(arms),"wrong full arms")
    names = {r["run"] for a in arms for _,r in runs[a]}
    packages = {r["common"]["package"] for a in arms for _,r in runs[a]}
    require(all(type(f) is Full for f in frames.values()) and
            len({id(f.samples) for f in frames.values()})==3 and
            len({f.library for f in frames.values()})==3,"full arms alias or share source")
    h,w = truth.raw.shape
    frame = scope(truth)
    keys = tuple(Key(frame,i%w,i//w,0,SITES[route&7],False) for i,route in enumerate(truth.routes))
    for arm in arms:
        f = frames[arm]
        rec = runs[arm][0][1]
        require(type(f) is Full and f.arm==arm and type(f.run) is str and
                re.fullmatch("[A-Za-z0-9-]{1,48}",f.run) and f.run not in names
                and f.package not in packages and all(re.fullmatch("[0-9a-f]{64}",v)
                for v in (f.package,f.library)) and f.scope==scope(truth)
                and type(f.serial) is int and f.serial==pages[rec["run"],shot].serial
                and f.context==context(rec) and registry[arm]==f.digest(),"unregistered or reused full run")
        names.add(f.run)
        packages.add(f.package)
        join_samples(truth,rows,arm,f.samples,planes[arm])
        if arm!="off":
            compare_frame(keys,frames["off"].samples,f.samples,generation=snapshot)
    result.update(scope="joined single-sample opaque rays",pixels=len(keys))
    return result
