"""R6 regression suite updated for the R7 transcript. No frame, device, GPU or timing access."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, replace
import io
from pathlib import Path
import struct
import unittest
from unittest.mock import patch as mock
import zlib

import numpy as np

import binding
import joint
import mirror
import patch
import payload
import probe
import read_id
import witness as w
from hit_guard import SITES, KINDS
from test_hits import sample
from test_payload import digest,fixture,load_words,paired_runs,primitives,receipt,twins
from test_probe import FIXTURE_SIZES


@contextmanager
def memory(arm):
    files = {}
    original = Path.open
    def opened(p,*args,**kw):
        return io.BytesIO(files[p]) if p in files else original(p,*args,**kw)
    with mock.object(read_id,"SIZES",FIXTURE_SIZES), mock.object(Path,"open",opened):
        yield paired_runs(files,arm)


def transcript(arm,fault,*,image=None,uniform=False):
    # Literal fixture transcript. Column 5 is visible, 6 is behind terrain.
    gp,city,t = fixture()
    raw = [0,1,0,0,0,37,63,0,0,0,0]
    group = ()
    point = [0,6,0,0,0,6,6,6,6,6,6]
    active = [1,5,6]
    if arm=="simd_coalesce":
        group = ((1,),(5,),(6,)) if uniform else ((1,),(5,6))
        point[1] = 13 if fault=="forced_share" else 4
        point[5]=point[6]=13 if fault=="forced_share" else (4 if uniform else 5)
    elif arm in ("late_rgb","late_control"):
        for i in active:
            point[i] = 1 if arm=="late_rgb" else 3
    words = np.zeros((1,11,16),"<u4")
    mask = np.zeros((1,11),bool)
    if fault:
        mask[0,6] = True
        mask[0,5] = fault!="forced_share"
    rows = twins().rows(t) if image is None else image
    for i,site in enumerate((0,1,1,1,1,2,1,3,4,5,6)):
        n = (2 if arm=="late_rgb" and i in (5,6) else 1) if point[i] else 0
        first = last = raw[i]
        tag = 0xd7000000 | site<<20 | n<<16 | point[i]<<12
        if mask[0,i]:
            tag |= {"first":257,"late":513,"early":769,"leader":1025,"divergent":1281,
                    "forced_share":3329}[fault]
            if fault!="late":
                tag |= 16
                first ^= 26
            if fault!="first":
                tag |= 32
                last ^= 26
        words[0,i,:6] = (tag,raw[i],first,last,1024 if n else 0,city[0,i,1])
        words[0,i,6:8] = gp[0,i]
        if n:
            words[0,i,8:12] = rows[first]
            words[0,i,12:] = rows[last]
    return words,mask,group


def make_capture(arm,runs,pages,t,fault=None,*,keyed=False,uniform=False,mutate=None):
    rec = deepcopy(runs[arm][1][1])
    run = ("key-" if keyed else "val-")+(fault or "normal").replace("_","-")
    rec.update(run=run,payload="F3-VAL",files={})
    if fault:
        rec["fault"] = fault
    rec["common"]["package"] = digest(run.encode())
    page = receipt(rec)
    stamp,image = None,None
    if keyed:
        stamp,image = mirror.build(t,twins(),page,digest(run.encode())[:32],digest(b"same-update"))
        rec["frames"]["21"]["mirror"] = asdict(stamp)
        rec["frames"]["21"]["original_sha256"] = t.table
        rec["frames"]["21"]["binding"]["table"] = stamp.digest
        page = replace(page,table=stamp.digest,mirror=joint.fingerprint(asdict(stamp)))
    src = (probe.D/"baseline/A1/clear_dusk.metal").read_text()
    rec["library_sha256"] = digest(w.source(src,arm,fault,stamp.seed if keyed else None).encode())
    words,mask,groups = transcript(arm,fault,image=image,uniform=uniform)
    if mutate:
        mutate(words,mask)
    plan = w.Plan(groups,mask,w.plan_digest(t,arm,run,fault,groups,mask))
    pages[run,"21"] = replace(page,library=rec["library_sha256"],plan=plan.digest)
    body = words.tobytes()
    data = w.header(t,arm,rec,505,fault,plan,stamp)+body+struct.pack("<I",zlib.crc32(body))
    rec["files"]["21.f3val"] = digest(data)
    return w.Capture(rec,data,plan,stamp)


def full_frame(t):
    gp,c,_ = fixture()
    samples = []
    for x,route in enumerate(t.routes):
        k = KINDS[(int(gp[0,x,0])>>24)&7]
        s = sample(k,SITES[route&7],x,index=int(t.raw[0,x])&0xffffff)
        winner = tuple(map(int,gp[0,x]))
        s = replace(s,key=replace(s.key,frame=joint.scope(t),y=0),winner=winner,generations=(7,)*8)
        if s.city_hit:
            s = replace(s,city_hit=replace(s.city_hit,distance_bits=int(c[0,x,1])))
        if s.vehicle_hit:
            s = replace(s,vehicle_hit=winner)
        samples.append(s)
    return tuple(samples)


class R6(unittest.TestCase):
    def test_value_sources(self):
        for lib in patch._RT:
            src = (probe.D/"baseline/A1"/(lib+".metal")).read_text()
            normal = w.source(src,"late_rgb","late",123)
            self.assertEqual(w.verify_source(src,"late_rgb",normal,"late",123),digest(normal.encode()))
            self.assertEqual(normal.count("== 37u ? 63u"),3)
            self.assertEqual(normal.count("f3_fail(gp, 7u, 10u);"),2)
            for a,b in (("page[j], j","page[j ^ 1u], j"),
                        ("gp.firstValue = record.value;","gp.firstValue = {};"),
                        ("gp.lastValue = record.value;","gp.lastValue = gp.firstValue;"),
                        ("f3_decode_key(gp.raw, record.source, point)","record.source"),
                        ("gp.stage = point;","gp.stage = 2u;"),
                        ("raw ^ 123u","raw ^ 124u")):
                wrong = patch.one(normal,a,b)
                self.assertRaises(ValueError,w.verify_source,src,"late_rgb",wrong,"late",123)
            simd = w.source(src,"simd_coalesce","forced_share",123)
            self.assertIn("metal::uint4 leader = {};",simd)
            self.assertIn("metal::simd_broadcast_first(leader), source}, 13u",simd)
            self.assertNotIn("if (uniformID && cityID == firstID)",simd)
            self.assertRaises(ValueError,w.source,src,"late_rgb","leader")
            self.assertRaises(ValueError,patch.transform,normal,"off")

    def test_keyed_material_words(self):
        _,_,t = fixture()
        rows = twins().rows(t).copy()
        for i,tag in enumerate((-1,0,1,2,3,4,5)):
            rows[i,3] = np.array([((tag+2)<<16)|0x80ff],"<f4").view("<u4")[0]
        rows[7,3] = 0
        table = replace(twins(),table=rows.tobytes())
        t = replace(t,table=digest(rows))
        ids = np.arange(64,dtype="<u4")
        per_row = mirror.mask(ids,123)
        image = rows ^ per_row
        restored = image ^ per_row
        self.assertTrue(np.array_equal(restored,table.rows(t)))
        self.assertTrue(np.array_equal(mirror.reverse(image,image,ids),ids))
        from hit_guard import decoded_face
        for packed in restored[:7,3].view("<f4"):
            self.assertEqual(decoded_face(int(packed),(1,0,0)),
                             tuple(-v for v in decoded_face(int(packed),(-1,0,0))))
        top = np.array([0,0xffffff],"<u4")
        self.assertTrue(np.array_equal((rows[:2]^mirror.mask(top,123))^mirror.mask(top,123),rows[:2]))

    def test_all_read_points(self):
        for arm,faults in payload.FAULTS.items():
            with memory(arm) as (runs,pages,t):
                for fault in faults:
                    with self.subTest(arm=arm,fault=fault):
                        uniform = fault=="leader"
                        positive = make_capture(arm,runs,pages,t,uniform=uniform)
                        control = make_capture(arm,runs,pages,t,fault,uniform=uniform)
                        kp = make_capture(arm,runs,pages,t,keyed=True,uniform=uniform)
                        kc = make_capture(arm,runs,pages,t,fault,keyed=True,uniform=uniform)
                        outcome = binding.verify_fault("21",7,arm,runs,pages,t,positive,control,fault,twins(),
                                                       keyed_positive=kp,keyed_control=kc)
                        n = 1 if fault=="forced_share" else 2
                        self.assertTrue(outcome["paired"] and outcome["control_verified"])
                        self.assertEqual(outcome["credited_pixels"],n)
                        self.assertEqual(outcome["mirror_column_changes"],
                                         {"first":0 if fault=="late" else n,
                                          "last":0 if fault=="first" else n})
                        self.assertFalse(outcome["release_approved"] or outcome["address_proven"])

    def test_wrong_cause_or_dropped_hidden_swap(self):
        arm = "late_rgb"
        with memory(arm) as (runs,pages,t):
            good = make_capture(arm,runs,pages,t)
            args = ("21",7,arm,runs,pages,t,good)
            def omit(words,mask):
                words[0,6] = transcript(arm,None)[0][0,6]
                mask[0,6] = False
            control = make_capture(arm,runs,pages,t,"late",mutate=omit)
            self.assertRaisesRegex(ValueError,"incomplete or extra",binding.verify_fault,
                                   *args,control,"late",twins())
            cap = make_capture(arm,runs,pages,t,"late")
            self.assertRaisesRegex(ValueError,"header",binding.verify_fault,*args,
                                   replace(cap,data=cap.data[:-1]),"late",twins())
            gp,c,_ = fixture()
            planes = (gp,c,*load_words(arm))
            for i,change in ((0,3),(0,0x300),(0,0x80),(0,0x30000),(1,26),(2,26),(3,26),
                             (4,16),(5,1),(6,1),(7,1),(8,1),(11,1),(12,1),(15,1)):
                words = w.unpack(t,arm,cap,505,"late").copy()
                words[0,6,i] ^= change
                self.assertRaises(ValueError,w.check_words,words,t,planes,arm,cap.record["run"],
                                  "late",cap.plan,twins())
            for value in (0xffffffff,64,0x01000000):
                words = w.unpack(t,arm,cap,505,"late").copy()
                words[0,5,3] = value
                self.assertRaisesRegex(ValueError,"last source",w.check_words,words,t,planes,
                                       arm,cap.record["run"],"late",cap.plan,twins())
            for altered in (replace(cap.plan,digest="0"*64),replace(cap.plan,expected=~cap.plan.expected)):
                self.assertRaisesRegex(ValueError,"mask",w.check_words,words,t,planes,arm,
                                        cap.record["run"],"late",altered,twins())

    def test_active_groups(self):
        gp,c,t = fixture()
        for group in (((1,),(5,)),((1,5),(5,6)),((1,),(5,6,7)),((1,5,6),),((1,),(6,),(5,))):
            self.assertRaises(ValueError,w.targets,t,c,"simd_coalesce","forced_share",group)
        mask,dest,_ = w.targets(t,c,"simd_coalesce","forced_share",((1,),(6,5)))
        self.assertEqual(np.flatnonzero(mask).tolist(),[5])
        self.assertEqual(dest[0,5],63)

    def test_keyed_positive_and_negative(self):
        arm = "late_rgb"
        with memory(arm) as (runs,pages,t):
            args = ("21",7,arm,runs,pages,t)
            cap = make_capture(arm,runs,pages,t,keyed=True)
            self.assertFalse(w.verify_mirror(*args,cap,twins())["release_approved"])
            stale = replace(cap,stamp=replace(cap.stamp,seed=cap.stamp.seed^1))
            self.assertRaises(ValueError,w.verify_mirror,*args,stale,twins())
            for fault in ("first","late"):
                bad = make_capture(arm,runs,pages,t,fault,keyed=True)
                match = w.verify_mirror(*args,bad,twins())
                self.assertEqual(match["mirror_changed_pixels"],2)
                self.assertEqual(match["credited_pixels"],0)
                self.assertFalse(match["paired"] or match["address_proven"])
            for how in ("tear","swap"):
                def mutate(words,mask):
                    if how=="tear":
                        words[0,6,12:14] ^= 1
                    else:
                        words[0,[5,6],8:12] = words[0,[6,5],8:12]
                bad = make_capture(arm,runs,pages,t,keyed=True,mutate=mutate)
                self.assertRaisesRegex(ValueError,"mirror",w.verify_mirror,*args,bad,twins())

    def test_keyed_single_divergent_lane(self):
        arm = "simd_coalesce"
        with memory(arm) as (runs,pages,t):
            def wrong_lane(words,mask):
                words[0,6,8:] = words[0,5,8:]
            cap = make_capture(arm,runs,pages,t,keyed=True,mutate=wrong_lane)
            self.assertRaisesRegex(ValueError,"mirror wrong row",w.verify_mirror,
                                   "21",7,arm,runs,pages,t,cap,twins())

    def test_keyed_identity(self):
        _,_,t = fixture()
        with memory("on") as (_,pages,_):
            page = next(iter(pages.values()))
        args = ("f"*32,digest(b"receipt"))
        stamp,im = mirror.build(t,twins(),page,*args)
        self.assertFalse(np.array_equal(im[37],im[63]))
        self.assertTrue(np.array_equal(im^mirror.mask(np.arange(64),stamp.seed),twins().rows(t)))
        old = replace(t,snapshot=6)
        for t2,p2 in ((old,replace(page,snapshot=6)),(t,replace(page,run="diff"))):
            _,prior = mirror.build(t2,twins(),p2,*args)
            self.assertRaisesRegex(ValueError,"mirror",mirror.reverse,im,prior[[37]],np.array([37]))
            torn = im[[37]].copy()
            torn[0,2:] = prior[37,2:]
            self.assertRaisesRegex(ValueError,"mirror",mirror.reverse,im,torn,np.array([37]))
        alias = im[[37]].copy()
        alias[0,[0,2]] ^= 1
        self.assertTrue(np.array_equal(mirror.fold(alias),mirror.fold(im[[37]])))
        self.assertRaisesRegex(ValueError,"torn",mirror.reverse,im,alias,np.array([37]))
        with mock.object(mirror,"fold",return_value=np.zeros(64,"<u8")) as collision:
            self.assertRaisesRegex(ValueError,"three seeds",mirror.build,t,twins(),page,*args)
            self.assertEqual(collision.call_count,3)
        self.assertEqual(mirror.mask([0,0xffffff],123).tolist(),
                         [[708511465,1799671897,2287510567,2869954251],
                          [1964507248,3339971748,3285801324,3348731367]])

    def test_census(self):
        gp,c,t = fixture()
        planes = (gp,c,*load_words("late_rgb"))
        tab = twins()
        # Create a same-w only row, one near row and one exactly at the strict boundary.
        rows = tab.rows(t).copy()
        f = rows.view("<f4")
        f[:,0] = .125
        f[[37,63],0] = .25
        f[2,0] = .25*(1-2**-11)
        f[3,0] = .25*(1-2**-10)
        tab = replace(tab,table=rows.tobytes())
        t = replace(t,table=digest(tab.table))
        data = mirror.twin_census(t,tab,planes,"late_rgb")
        self.assertEqual([r["reads"] for r in data["rows"]],[2,1,1,1])
        a,b = data["rows"][:2]
        self.assertEqual((a["glass_cities"],a["hidden"],b["hidden"]),(1,1,1))
        self.assertIn((37,63),a["pairs"]["full"])
        self.assertIn((2,63),a["pairs"]["near"])
        self.assertNotIn((3,63),a["pairs"]["near"])
        self.assertIn((3,63),a["pairs"]["w"])
        self.assertRaises(ValueError,mirror.twin_census,t,twins(),planes,"late_rgb")
        self.assertRaisesRegex(ValueError,"limit",mirror.twin_census,t,tab,planes,"late_rgb",pair_limit=2)
        simd = (gp,c,*load_words("simd_coalesce"))
        self.assertRaisesRegex(ValueError,"incomplete",mirror.twin_census,t,tab,simd,"simd_coalesce")
        counts = mirror.twin_census(t,tab,simd,"simd_coalesce",groups=((1,),(5,6)))["rows"]
        self.assertEqual([r["reads"] for r in counts],[1,1,0,1])

    def test_primitive_order(self):
        _,_,t = fixture()
        ids = primitives()
        ids[[2,3]] = ids[[3,2]]
        self.assertEqual(digest(ids[:,0].tobytes()),t.mapping)
        self.assertNotEqual(digest(ids),t.order)
        self.assertRaisesRegex(ValueError,"primitive order",replace(t,primitives=ids.tobytes()).verify_order)
        with memory("on") as (runs,pages,_):
            r = runs["on"][0][1]
            page = pages[r["run"],"21"]
            self.assertRaisesRegex(ValueError,"order",replace(page,as_order=digest(ids)).verify,r,"21",505,7)
            for bad in ("7",7.,True,2**64,-1):
                self.assertRaises(ValueError,page.verify,r,"21",505,bad)
            ids[3] = ids[2]
            self.assertRaisesRegex(ValueError,"ambiguous",replace(t,order=digest(ids),
                                   primitives=ids.tobytes()).verify_order)

    def test_join(self):
        with memory("on") as (runs,pages,t):
            frames = {arm:joint.Full(arm,"full-"+arm,digest(("pkg"+arm).encode()),digest(arm.encode()),
                      joint.scope(t),505,joint.context(rr[0][1]),full_frame(t)) for arm,rr in runs.items()}
            def check(data):
                registry = {a:f.digest() for a,f in data.items()}
                return joint.verify_frame("21",7,"on",runs,pages,t,twins(),data,registry)
            self.assertEqual(check(frames)["pixels"],11)
            for bad in (frames["off"],replace(frames["on"],samples=frames["off"].samples),replace(frames["on"],run=frames["off"].run),
                        replace(frames["on"],package=frames["off"].package),
                        replace(frames["on"],serial=506),replace(frames["on"],scope="b"*64)):
                self.assertRaises(ValueError,check,dict(frames,on=bad))
            for col,change in ((5,"id"),(6,"id"),(6,"distance"),(6,"row"),(6,"winner"),
                               (6,"reach"),(5,"sample"),(6,"frame"),(6,"receiver")):
                items = list(full_frame(t))
                s = items[col]
                if change=="id":
                    s = replace(s,city_hit=replace(s.city_hit,primitive_id=s.city_hit.primitive_id^26))
                    if col==5:
                        s = replace(s,winner=(s.winner[0]^26,s.winner[1]))
                elif change=="distance":
                    s = replace(s,city_hit=replace(s.city_hit,distance_bits=s.city_hit.distance_bits+1))
                elif change=="row":
                    s = replace(s,city_hit=replace(s.city_hit,packed_material=(0,)*4))
                elif change=="winner":
                    s = replace(s,winner=(s.winner[0]^26,s.winner[1]))
                elif change=="reach":
                    s = replace(s,reach_bits=s.reach_bits+1)
                else:
                    s = replace(s,key=replace(s.key,**{change:{"sample":1,"frame":"stale",
                                                                "receiver":"pane_glass"}[change]}))
                items[col] = s
                self.assertRaisesRegex(ValueError,"winner|mismatch|reach|frame|receiver",check,
                                       {k:replace(f,samples=tuple(items)) for k,f in frames.items()})


if __name__=="__main__":
    unittest.main(verbosity=2)
