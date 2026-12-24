"""Per-run, integer-only GP mirror. No data is sent to a device."""
from dataclasses import dataclass
from hashlib import sha256
import re
import numpy as np
from hit_guard import require
from joint import fingerprint,scope


def mask(ids,seed):
    x = np.asarray(ids,dtype="<u4")[...,None] ^ np.uint32(seed)
    x = x ^ np.array([0x243f6a88,0x85a308d3,0x13198a2e,0x03707344],"<u4")
    x ^= x >> 16
    x *= np.uint32(0x7feb352d)
    x ^= x >> 15
    x *= np.uint32(0x846ca68b)
    return x ^ (x >> 16)


def fold(values):
    return ((values[...,0]^values[...,2]).astype("<u8") |
            ((values[...,1]^values[...,3]).astype("<u8") << np.uint64(32)))


@dataclass(frozen=True)
class Stamp:
    nonce: str
    attempt: int
    seed: int
    digest: str
    update: str  # external C03 receipt for the joint original/mirror publication


def build(truth,table,page,nonce,update):
    """Return the first injective version. Failure invalidates the replay."""
    require(type(nonce) is str and re.fullmatch("[0-9a-f]{32}",nonce)
            and type(update) is str and re.fullmatch("[0-9a-f]{64}",update)
            and page.snapshot==truth.snapshot and page.shot==truth.shot,"wrong mirror scope")
    rows = table.rows(truth)
    ids = np.arange(len(rows),dtype="<u4")
    for attempt in range(3):
        seed = int(fingerprint([scope(truth),page.page,page.run,nonce,update,attempt])[:8],16)
        image = rows ^ mask(ids,seed)
        # Test both representations. Never accept a colliding truncated key.
        if len(np.unique(image.view("V16"))) == len(rows) and len(np.unique(fold(image))) == len(rows):
            return Stamp(nonce,attempt,seed,sha256(image).hexdigest(),update),image
    raise ValueError("mirror not injective after three seeds")


def reverse(image,values,expected):
    """Reject unknown folds, exact-row mismatch (including fold aliases), or wrong IDs."""
    keys = fold(image)
    order = np.argsort(keys)
    sorted_keys = keys[order]
    require(np.all(sorted_keys[1:]!=sorted_keys[:-1]),"ambiguous mirror index")
    where = np.searchsorted(sorted_keys,fold(values))
    require(np.all(where<len(order)),"unknown mirror word")
    found = order[where]
    require(np.array_equal(image[found],values),"unknown or torn mirror row")
    require(np.array_equal(found,expected),"mirror wrong row")
    return found


def twin_census(truth,table,planes,arm,*,groups=(),pair_limit=1000000):
    """Recompute each snapshot. Pair lists cover read rows and all possible aliases."""
    from binding import validate_loads
    from read_id import validate_planes
    gp,city,loads,reads = planes
    truth.verify(truth.shot,truth.snapshot,dict(frame=truth.frame,camera=truth.camera,reach=truth.reach))
    truth.verify_hits(gp,city)
    validate_planes(gp,city,truth.reach)
    validate_loads(loads,reads,city,arm,truth)
    rows = table.rows(truth)
    rgb = rows[:,:3].view("<f4").astype("f8")
    require(np.isfinite(rgb).all(),"unknown RGB, no census")
    same_w,exact = {},{}
    for i,row in enumerate(rows):
        same_w.setdefault(int(row[3]),[]).append(i)
        exact.setdefault(row.tobytes(),[]).append(i)
    site = (city[...,0]>>24)&7
    index = truth.raw&0xffffff
    accepted = city[...,1]!=0
    first = truth.raw!=0
    require(type(pair_limit) is int and pair_limit>0,"invalid pair limit")
    if arm=="simd_coalesce":
        from witness import targets
        _,_,points = targets(truth,city,arm,None,groups)
        read_points = (("leader",points==4),("divergent",points==5))
    elif arm=="late_rgb":
        read_points = (("first_w",first),("late_rgb",accepted))
    else:
        read_points = (("full",first),)
    denom = []
    for receiver in (1,2):
        region = site==receiver
        for point,active in read_points:
            keep = region & active
            counts = dict(receiver=receiver,point=point,emitted=int(region.sum()),
                          glass_cities=int((region&accepted).sum()),reads=int(keep.sum()),
                          hidden=int((keep&accepted&(((gp[...,0]>>24)&7)==6)).sum()))
            unique,n = np.unique(index[keep],return_counts=True)
            pairs = {k:set() for k in ("full","w","near")}
            hits = dict.fromkeys(pairs,0)
            for raw,pixels in zip(unique.tolist(),n.tolist()):
                w = same_w[int(rows[raw,3])]
                require(len(w)<=pair_limit+1,"pair limit exceeded, no partial census")
                color = rgb[raw]
                group = rgb[w]
                # Symmetric componentwise relative difference. Equal zeros pass.
                scale = np.maximum(abs(group),abs(color))
                close = np.all((group==color) | (abs(group-color)<scale*(2**-10)),axis=1)
                for key,others in (("full",exact[rows[raw].tobytes()]),("w",w),
                                   ("near",np.asarray(w)[close].tolist())):
                    neighbors = {tuple(sorted((raw,j))) for j in others if j!=raw}
                    if neighbors:
                        hits[key] += pixels
                        pairs[key].update(neighbors)
                        require(len(pairs[key])<=pair_limit,"pair limit exceeded, no partial census")
            counts.update(pixels=hits,pairs={k:sorted(v) for k,v in pairs.items()})
            denom.append(counts)
    return dict(scope=scope(truth),arm=arm,rows=denom,release_approved=False)
