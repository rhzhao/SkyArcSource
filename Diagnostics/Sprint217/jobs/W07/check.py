"""W07. CPU-only projected state transitions, no Rust or Metal execution."""
from pathlib import Path
import hashlib, json, runpy
D = Path(__file__).resolve().parents[2]
K = D.parents[1]/'Workspace/SkyArcEngine/bench/render030'
src = D/'frozen/graphics/src'
apple = src/'apple'
probe = runpy.run_path(str(K/'STREAM/patch.py'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def inspect():
    files = [apple/f'{s}.rs' for s in ('geometry','scene','trace','route')]
    files += [src/'world.rs', src/'session.rs', D/'frozen/crates/sky-world/src/lib.rs', K/'STREAM/patch.py']
    g, scene, trace, route, world, session, lib, patch = [p.read_text() for p in files]
    assert all(k in g for k in ('self.jobs.remove(&id);\n            if keep[id]', 'self.costs[id] = Some(size);', 'self.jobs.contains(&id)', 'else { 2 };','DETAIL: f32 = 6400.', 'v.clamp_length_max(430.) * 1.15'))
    assert all(k in scene for k in ('b.add(&terrain, true);','self.stream.active.get(&t.id)','key.mark(tile.id);','&self.land.above_water.tiles','accel.bind(e, quad);'))
    assert 'self.add_terrain(m);' in trace and '200. * t + 10. * a * a' in route
    assert 'id: j * SIDE + i' in world and 'HALF_EXTENT: f64 = 24576.' in lib and '(self.p, self.v)' in session
    b = D/'proof/M03stable/src/graphics/src/apple/geometry.rs'
    assert b.read_text() == g
    patched = probe['transform'](g)
    assert 'p.row.stale += 1;' in patched
    return dict(sha256={str(p):digest(p) for p in files+[b]},stream_anchors=len(probe['EDITS']))
def track():
    # Analytical route::at at n/30. Only classify containment, never estimate residency.
    events = []
    prev = None
    for n in range(234,274):
        t = n/30
        a = t-1
        z = 1390-200*t-10*a*a
        ahead = z-1.15*(200+20*a)
        def tile(pos):
            return int((pos+24576)//1024)*48+25
        now = (tile(z),tile(ahead))
        row = dict(n=n,z=round(z,3),ahead=round(ahead,3),cells=now)
        if prev is None or prev['cells'] != now:
            events.append([prev,row])
        prev = row
    assert events[-1][1]['cells'][0] == 1081
    return events

# Projection to one tile, no other competing requests, valid nonzero size, non-settle.
# revision represents affected inputs, not a camera epoch. "versioned" is a proposed guard.
def replay(steps, versioned):
    job = active = cost_revision = None
    out = []
    for keep, revision, receive in steps:
        if versioned and cost_revision != revision:
            active = cost_revision = None
        if not keep:
            active = None
        stale = dropped_version = uploaded = requested = 0
        if receive:
            assert job is not None
            result, job = job, None
            if not keep:
                stale = 1
            elif versioned and result != revision:
                dropped_version = 1
            else:
                active = cost_revision = result
                uploaded = 1
        if keep and active is None and job is None:
            job, requested = revision, 1
        counters = dict(requested=requested, gen_worker=int(receive), stale=stale, uploads=uploaded,
                        active=int(active is not None),jobs_in_flight=int(job is not None),
                        pending=int(job is not None or (keep and active is None)))
        out.append(dict(keep=keep,target=revision,active_revision=active,cost_revision=cost_revision,
                        job_revision=job,drop_version=dropped_version,stream_projection=counters,
                        invalid=any(v is not None and v != revision for v in (active,cost_revision))))
    return out
def cases():
    first=(1,1,0)
    tests={'outside':[first,(0,1,1)],'static_ABA':[first,(0,1,0),(1,1,1)],
           'edited_ABA':[first,(0,2,0),(1,2,1)],'same_cell_change':[first,(1,2,1)],
           'resident_change':[first,(1,1,1),(1,2,0)],'undo_new_epoch':[first,(0,2,0),(1,3,1)]}
    rows={}
    for name,steps in tests.items():
        old = replay(steps,False)
        new = replay(steps,True)
        assert old[-1]['invalid'] == (name not in ('outside','static_ABA'))
        if new[-1]['job_revision'] is not None:
            new = replay(steps+[(1,steps[-1][1],1)], True)
        assert not any(r['invalid'] for r in new)
        assert new[-1]['active_revision'] == (steps[-1][1] if steps[-1][0] else None)
        rows[name] = dict(id_only=old, versioned=new)
    assert rows['outside']['id_only'][-1]['stream_projection']['stale']==1
    def counters(name):
        return [r['stream_projection'] for r in rows[name]['id_only']]
    assert counters('static_ABA') == counters('edited_ABA')
    return rows

# Simulated future change affecting every named derived input. Tags denote validated compatibility.
def publish():
    parts = 'main mirror rt hit leaves sea_bounds'.split()
    old = dict.fromkeys(parts,1)
    new = dict.fromkeys(parts,2)
    live=old.copy()
    results=[]
    def swap(candidate,target,current):
        return candidate if set(candidate)==set(parts) and all(candidate[k]==target[k] for k in parts) else current
    for missing in parts:
        staged={**new,missing:1}
        assert staged != new
        live=swap(staged,new,live)
        assert live == old
        results.append(dict(stale=missing,unsafe=staged,held=live))

    live=swap(new,new,live)
    assert live==new and swap(old,new,live)==new
    return dict(partials=results,complete=live,late_old=swap(old,new,live))
def edge_cases():
    # 216 plan(): budget sufficient. Old empty tile with new positive geometry.
    def eligible(cost):
        return cost is None or 0 < cost <= 112*1024*1024
    assert not eligible(0) and eligible(None) and eligible(4096)
    # Future policy allowing replacement before previous result arrives.
    old, new = (1129,1,19), (1129,2,20)
    pending={1129:new}
    broken=pending.copy()
    broken.pop(old[0],None)
    if pending.get(old[0])==old:
        pending.pop(old[0])
    assert not broken and pending[1129]==new
    return dict(empty_tile_old_key=eligible(0),empty_tile_reset=eligible(None),
                newer_job_after_old_completion=dict(id_only=broken, ticket_match=pending))

if __name__=='__main__':
    print(json.dumps(dict(inputs=inspect(),route28=track(),synthetic=cases(),publication=publish(),edges=edge_cases()),indent=2))
