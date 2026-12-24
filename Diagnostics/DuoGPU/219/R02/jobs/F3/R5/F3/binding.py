"""Offline evidence gate. A host attestation must be independent of the captures."""
from dataclasses import dataclass
from hashlib import sha256
import re
import numpy as np
from hit_guard import require
import read_id


@dataclass(frozen=True)
class Page:
    # IDs, byte bounds and event sequence numbers from the host binding ledger.
    run: str
    shot: str
    snapshot: object
    serial: int
    library: str
    package: str
    resources: str
    page: str
    as_id: str
    base: int
    offset: int
    allocation: int
    size15: int
    triangles: int
    slot: int
    as_slot: int
    order: str
    as_order: str
    table: str
    sealed: int
    submitted: int
    completed: int
    immutable_until: int
    writes: tuple
    c03: str
    c05: str

    def verify(self, rec, shot, serial, snapshot):
        f = rec["frames"][shot]
        require(type(snapshot) is type(self.snapshot) and snapshot == self.snapshot and
                (self.run,self.shot,self.serial,self.library,self.package,self.resources) ==
                (rec["run"],shot,serial,rec["library_sha256"],rec["common"]["package"],rec["common"]["resources"]),
                "wrong binding scope")
        require(all(type(x) is str and x.strip() for x in (self.page,self.as_id)), "empty binding ID")
        for v in (self.order,self.as_order,self.table,self.c03,self.c05):
            require(type(v) is str and re.fullmatch("[0-9a-f]{64}", v), "missing external evidence")
        require(self.order == self.as_order and self.c03 != self.c05, "unmatched primitive order or contract")
        vals = (self.serial,self.base,self.offset,self.allocation,self.size15,self.triangles,self.slot,
                self.as_slot,self.sealed,self.submitted,self.completed,self.immutable_until)
        require(all(type(x) is int and 0 <= x < 1<<64 for x in vals), "invalid binding fields")
        require(self.slot == 3 and self.as_slot == 2 and self.base > 0 and self.base % 16 == 0 and
                self.offset == 0 and 0 < self.triangles <= 1<<24 and self.size15 == self.triangles * 16
                and self.size15 <= self.allocation and self.base + self.allocation <= 1<<64,
                "invalid surface page or bounds")
        require(self.sealed < self.submitted < self.completed <= self.immutable_until and
                type(self.writes) is tuple and all(type(x) is int and 0 <= x < 1<<64 and
                (x < self.sealed or x > self.immutable_until) for x in self.writes), "page not immutable in flight")
        # External page receipt and the binding logged on this exact frame must agree.
        expected = dict(page=self.page, as_id=self.as_id, base=self.base, offset=self.offset,
                        size15=self.size15, allocation=self.allocation, triangles=self.triangles,
                        slot=self.slot, as_slot=self.as_slot, order=self.order, table=self.table,
                        submitted=self.submitted, completed=self.completed, generation=self.snapshot)
        actual = f.get("binding")
        require(type(actual) is dict and all(type(actual.get(k)) is type(v) and actual[k] == v
                                            for k,v in expected.items()), "frame/page mismatch")
        return self.triangles,self.order,self.table


@dataclass(frozen=True)
class Truth:
    # Independently registered plan, never inferred from either replay.
    snapshot: object
    shot: str
    frame: object
    camera: object
    order: str
    table: str
    triangles: int
    raw: np.ndarray      # 0 for no material read, otherwise 0x01000000 | original index
    reach: np.ndarray    # FP32, 0 for no emitted ray
    raw_sha: str
    reach_sha: str

    def verify(self, shot, snapshot, frame):
        require(type(self.snapshot) is type(snapshot) and self.snapshot == snapshot and self.shot == shot
                and type(self.frame) is type(frame["frame"]) and self.frame == frame["frame"]
                and self.camera == frame["camera"] and type(self.triangles) is int and 0 < self.triangles <= 1<<24,
                "wrong independent plan")
        for plane, fmt, digest in ((self.raw,"<u4",self.raw_sha),(self.reach,"<f4",self.reach_sha)):
            require(isinstance(plane,np.ndarray) and plane.dtype==np.dtype(fmt) and plane.ndim==2 and
                    plane.flags.c_contiguous and sha256(plane).hexdigest()==digest,"invalid truth plane")
        require(self.raw.shape == self.reach.shape and np.array_equal(self.reach,frame["reach"]),
                "independent reach mismatch")


def validate_loads(loads, reads, city, arm, truth):
    """Compare exported indices to external truth and a different run's C plane."""
    require(arm in read_id.probe._F["GP_MODES"] and loads.shape == reads.shape == city.shape ==
            truth.raw.shape+(2,) and loads.dtype == reads.dtype == city.dtype == np.dtype("<u4"),
            "wrong provenance layout")
    a, b, c = loads[...,0],loads[...,1],reads[...,0]
    n = (a >> 24) & 15
    raw = truth.raw
    site = (city[...,0] >> 24) & 7
    accepted = city[...,1] != 0
    mask = 0xffffff
    def guard(ok, label):
        if not ok.all():
            y,x = np.argwhere(~ok)[0]
            raise ValueError(f"{label} at {x},{y}")
    guard(((a >> 28) == 10) & ((b >> 25) == 88) & ((c >> 27) == 24), "bad load or sticky 7")
    guard(((c >> 24) & 7) == site, "different receiver")
    guard(reads[...,1] == truth.reach.view("<u4"), "wrong load reach")
    guard((raw == 0) | (((raw >> 24) == 1) & ((raw & mask) < truth.triangles) & (site != 0)),
          "unmapped source")
    guard(((b & 0x01000000) != 0) == accepted, "different clipping or acceptance")
    guard(~accepted | ((raw != 0) & ((raw & mask) == (city[...,0] & mask))), "wrong hardware city")
    twice = (arm == "late_rgb") & accepted & ((site == 1) | (site == 2))
    guard(n == np.where(twice, 2, raw != 0), "wrong read count")
    for word, what in ((c,"independent original"),(a,"first load"),(b,"last load")):
        guard((word & mask) == (raw & mask), what)
    return int(twice.sum())


def verify(shot, snapshot, candidate, runs, pages, truth):
    """runs[arm] = ((raw_path, raw_record), (load_path, load_record)).
    pages[(run, shot)] is a trusted external receipt, never constructed here.
    """
    require(candidate in read_id.probe._F["GP_MODES"][2:], "candidate required")
    arms = ("off", "split", candidate)
    require(all(k in runs for k in arms), "missing off/split/candidate")
    entries = [v for k in arms for v in runs[k]]
    require(all(len(runs[k]) == 2 for k in arms) and len(entries)==6 and len({r["run"] for _,r in entries}) == 6 and
            len({r["common"]["package"] for _,r in entries}) == 6, "independent runs required")
    ref = runs["off"][0][1]
    truth.verify(shot, snapshot, ref["frames"][shot])
    identity = (truth.triangles,truth.order,truth.table)
    read_id.compare_pair(shot,snapshot,runs["off"][0],runs[candidate][0],candidate,split=runs["split"][0])
    counts = {}
    coverage = {}
    for arm in arms:
        (path,r), (lp,lr) = runs[arm]
        meta,_,city,_ = read_id.load_pair(path,shot,r,arm,snapshot)
        other,loads,reads,_ = read_id.load_pair(lp,shot,lr,arm,snapshot,loads=True)
        require(meta == other, "different replay frame")
        for rec in (r,lr):
            truth.verify(shot,snapshot,rec["frames"][shot])
            for key in ("build","device","os","scene","quality","period","weather","climate","atmosphere",
                        "rt","fx","aircraft","replay","resources","input","output"):
                require(rec["common"].get(key) == ref["common"].get(key), "different replay: "+key)
            page = pages.get((rec["run"],shot))
            require(type(page) is Page and page.verify(rec,shot,meta[0],snapshot) == identity,
                    "independent page attestation required")
        counts[arm] = validate_loads(loads,reads,city,arm,truth)
        site = (city[...,0] >> 24) & 7
        coverage[arm] = int((((site == 1) | (site == 2)) & (city[...,1] != 0)).sum())
    require(min(coverage.values()) > 0, "no accepted glass city, control only")
    return dict(diagnostic_only=True,release_approved=False,double_reads=counts,
                glass_cities=coverage, scope="registered city material reads only")


@dataclass(frozen=True)
class TwinRows:
    # Raw little-endian float4 table and per-primitive uint64 object keys for
    # the independent 37/63 fixture, never populated from GP capture words.
    table: bytes
    objects: bytes

    def verify(self, truth):
        require(truth.triangles >= 64 and type(self.table) is bytes and type(self.objects) is bytes
                and len(self.table) == 16*truth.triangles and len(self.objects) == 8*truth.triangles
                and sha256(self.table).hexdigest() == truth.table
                and sha256(self.objects).hexdigest() == truth.order, "wrong fixture bytes")
        objects = np.frombuffer(self.objects,dtype="<u8")
        colors = np.frombuffer(self.table,dtype="<u4").reshape(-1,4)
        values = colors[37].view("<f4")
        require(objects[37] != objects[63] and np.array_equal(colors[37],colors[63]) and
                np.isfinite(values).all() and 65536 <= values[3] < (1<<24) and
                float(values[3]).is_integer(), "need distinct objects with identical valid material")


def verify_fault(shot, snapshot, arm, runs, pages, truth, control, fault, twins, expected):
    """Negative run only. A package or parse failure is not an observed rejection.
    expected is an independent, pre-registered affected-lane mask for this fixture.
    """
    import payload
    require(fault in payload.FAULTS.get(arm,()), "unknown fault")
    require(type(twins) is TwinRows, "missing independent fixture")
    twins.verify(truth)
    verify(shot,snapshot,arm,runs,pages,truth)
    path,rec = control
    refpath,ref = runs[arm][1]
    meta,a,b,_ = read_id._read_pair(path,shot,rec,arm,snapshot,loads=True,fault=fault)
    target,x,y,_ = read_id.load_pair(refpath,shot,ref,arm,snapshot,loads=True)
    require(meta == target and all(rec["run"] != r["run"] and
            rec["common"]["package"] != r["common"]["package"]
            for k in ("off","split",arm) for _,r in runs[k]), "not an independent control")
    for key in ("build","device","os","quality","scene","weather","rt","fx","aircraft","replay",
                "resources","input","output","period","climate","atmosphere"):
        require(ref["common"].get(key)==rec["common"].get(key),"wrong control context")
    truth.verify(shot,snapshot,rec["frames"][shot])
    page = pages.get((rec["run"],shot))
    require(type(page) is Page and page.verify(rec,shot,meta[0],snapshot) ==
            (truth.triangles,truth.order,truth.table), "missing fault page evidence")
    require(isinstance(expected,np.ndarray) and expected.dtype==np.dtype(bool)
            and expected.shape==truth.raw.shape and expected.any(), "empty or invalid fault plan")
    site = (y[...,0] >> 24) & 7
    eligible = ((site==1) | (site==2)) & ((truth.raw==0x01000025) | (truth.raw==0x0100003f))
    if fault == "late":
        eligible &= (x[...,1] & 0x01000000) != 0
    require(np.all(~expected | eligible), "fault plan outside fixture")
    # Require exact sticky sentinel and unchanged non-target words. A truncated
    # file, unknown build, absent lane or merely wrong ID cannot pass this test.
    require(np.all(a[expected] == (0xe7000000,0)) and np.all(b[expected] == 0)
            and np.array_equal(a[~expected],x[~expected]) and np.array_equal(b[~expected],y[~expected]),
            "missing or unexpected sticky 7")
    return dict(negative_only=True,release_approved=False,rejected_pixels=int(expected.sum()))
