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
    snapshot: int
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
    mapping: str
    plan: str = ""
    mirror: str = ""

    def verify(self, rec, shot, serial, snapshot):
        f = rec["frames"][shot]
        require(type(snapshot) is int and 0 <= snapshot < 1<<64 and type(snapshot) is type(self.snapshot) and snapshot == self.snapshot and
                (self.run,self.shot,self.serial,self.library,self.package,self.resources) ==
                (rec["run"],shot,serial,rec["library_sha256"],rec["common"]["package"],rec["common"]["resources"]),
                "wrong binding scope")
        require(all(type(x) is str and x.strip() for x in (self.page,self.as_id)), "empty binding ID")
        for v in (self.order,self.as_order,self.mapping,self.table,self.c03,self.c05):
            require(type(v) is str and re.fullmatch("[0-9a-f]{64}", v), "missing external evidence")
        require(self.order == self.as_order and self.order != self.mapping and self.c03 != self.c05, "unmatched primitive order or contract")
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
                        slot=self.slot, as_slot=self.as_slot, order=self.order, as_order=self.as_order, mapping=self.mapping, table=self.table,
                        submitted=self.submitted, completed=self.completed, generation=self.snapshot)
        actual = f.get("binding")
        require(type(actual) is dict and all(type(actual.get(k)) is type(v) and actual[k] == v
                                            for k,v in expected.items()), "frame/page mismatch")
        return self.triangles,self.order,self.table,self.mapping


@dataclass(frozen=True)
class Truth:
    # Independently registered plan, never inferred from either replay.
    snapshot: int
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
    mapping: str
    primitives: bytes  # ordered (object, instance, local primitive, geometry revision) u64x4

    routes: bytes  # one byte/pixel: site and high bit for accepted city
    hit_sha: str   # independent GP words followed by city words

    def verify_hits(self, gp, city):
        h = sha256(gp)
        h.update(city)
        route = (((city[...,0]>>24)&7) | ((city[...,1]!=0).astype("<u4")<<7)).astype("u1")
        require(type(self.routes) is bytes and self.routes==route.tobytes() and
                self.hit_sha==h.hexdigest(),"wrong external ray plan")

    @property
    def identity(self):
        return self.triangles,self.order,self.table,self.mapping

    def verify_order(self):
        require(type(self.primitives) is bytes and len(self.primitives)==32*self.triangles
                and sha256(self.primitives).hexdigest()==self.order, "wrong primitive order")
        ids = np.frombuffer(self.primitives,"<u8").reshape(-1,4)
        require(sha256(ids[:,0].tobytes()).hexdigest()==self.mapping and
                len(np.unique(ids[:,:3],axis=0))==self.triangles, "ambiguous primitive mapping")
        return ids

    def verify(self, shot, snapshot, frame):
        require(type(snapshot) is int and 0 <= snapshot < 1<<64 and type(self.snapshot) is type(snapshot) and self.snapshot == snapshot and self.shot == shot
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


def verify(shot, snapshot, candidate, runs, pages, truth, *, _retain=None):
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
    truth.verify_order()
    identity = truth.identity
    read_id.compare_pair(shot,snapshot,runs["off"][0],runs[candidate][0],candidate,split=runs["split"][0])
    counts = {}
    coverage = {}
    for arm in arms:
        (path,r), (lp,lr) = runs[arm]
        meta,gp,city,_ = read_id.load_pair(path,shot,r,arm,snapshot)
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
        truth.verify_hits(gp,city)
        counts[arm] = validate_loads(loads,reads,city,arm,truth)
        if arm == "off":
            baseline = gp,city
        else:
            require(np.array_equal(gp,baseline[0]) and np.array_equal(city,baseline[1]),
                    "changed raw record during join")
        if _retain is not None:
            _retain[arm] = gp,city,loads,reads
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

    def rows(self, truth):
        truth.verify_order()
        require(type(self.table) is bytes and type(self.objects) is bytes
                and len(self.table) == 16*truth.triangles and len(self.objects) == 8*truth.triangles
                and sha256(self.table).hexdigest() == truth.table
                and sha256(self.objects).hexdigest() == truth.mapping, "wrong fixture bytes")
        return np.frombuffer(self.table,dtype="<u4").reshape(-1,4)

    def verify(self, truth):
        colors = self.rows(truth)
        require(truth.triangles >= 64, "missing twin rows")
        objects = np.frombuffer(self.objects,dtype="<u8")
        values = colors[37].view("<f4")
        require(objects[37] != objects[63] and np.array_equal(colors[37],colors[63]) and
                np.isfinite(values).all() and 65536 <= values[3] < (1<<24) and
                float(values[3]).is_integer(), "need distinct objects with identical valid material")


def verify_fault(*args, **kwargs):
    """R7 pairs original and keyed captures. The original table alone earns no credit."""
    from witness import verify_fault as check
    return check(*args, **kwargs)
