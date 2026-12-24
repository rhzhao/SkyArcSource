"""Offline R6 negative controls. Data are synthetic unless marked b221 aggregates."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from selfcheck import BIN, HERE
import patch
import residency as r

SOURCE='a'*64
VIEW='b'*64
IDENTITY={'run':'CPU-R6','scene':3}
TILE={'tile':1,'cost':4096,'source':SOURCE}
ACTIVE=dict(TILE,serial=1)


def event(op, **rest):
    return dict(IDENTITY,op=op,generation=1,**rest)


def fixture():
    plan=dict(IDENTITY,generation=1,view=VIEW,ranked=[dict(TILE)],
              outside_lod=[i for i in range(r.TILES) if i!=1],keep=[1],complete=True)
    journal=[event('plan'),event('request',tile=1,request=1,source=SOURCE),
             event('install',**ACTIVE,request=1,ok=True),event('checkpoint'),event('checkpoint')]
    def snapshot(at, phase):
        return dict(IDENTITY,generation=1,view=VIEW,phase=phase,at=at,active=[dict(ACTIVE)],
                    pending=False,jobs=0,stopped=False,errors=0,limit=r.BUDGET,overflow=False,
                    resident_bytes=4096)
    for i,e in enumerate(journal,1):
        e['seq']=i
    return [plan], journal, [snapshot(4,'quiet'),snapshot(5,'end')]


def save(root, data):
    manifest=dict(IDENTITY,protocol='terrain-plan-r6',origin='cpu-fixture',
                  scope='map',build=218,geometry=r.GEOMETRY,sources={})
    for name, rows in zip(r.FILES,data):
        raw=b''.join((json.dumps(e)+'\n').encode() for e in rows)
        (root/name).write_bytes(raw)
        manifest['sources'][name]=dict(sha256=sha256(raw).hexdigest(),rows=len(rows))
    raw=json.dumps(manifest).encode()
    (root/'manifest.json').write_bytes(raw)
    return sha256(raw).hexdigest()


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='R6-residency-'))

    def inspect(self, data, verdict='unproven'):
        folder=Path(tempfile.mkdtemp(dir=self.root))
        pin=save(folder,data)
        result=r.inspect(folder,pin)
        self.assertEqual(result['verdict'],verdict,result)
        self.assertIsNone(result['terrain_covered'])
        self.assertIsNone(result['actual_use'])
        self.assertFalse(result['acceptance'])
        return result

    def test_full_boundary_and_single_boundary_scope(self):
        data=fixture()
        cp=self.inspect(data,'fixture_only')['checkpoints']
        self.assertTrue(all(b['matches'] for b in cp))
        self.assertIsNone(cp[0]['changed_since_prior'])
        self.assertFalse(cp[1]['changed_since_prior'])
        data[1].pop()
        data[2].pop()
        data[2][0]['phase']='end'
        self.assertIsNone(self.inspect(data,'fixture_only')['checkpoints'][0]['changed_since_prior'])

    def test_independent_equal_count_equal_charge_swap(self):
        data=fixture()
        data[2][-1]['active'][0].update(tile=2303)
        end=self.inspect(data,'fixture_only')['checkpoints'][-1]
        self.assertFalse(end['matches'])
        self.assertEqual(end['wanted'],end['active'])
        self.assertEqual(end['difference']['missing'],[1])
        self.assertEqual(end['difference']['extra'],[2303])
        self.assertEqual(end['difference']['missing_in_journal'],[2303])

    def test_same_id_old_version_or_false_serial(self):
        for key,value in [('source','c'*64),('serial',9),('cost',123)]:
            data=fixture()
            data[2][0]['active'][0][key]=value
            if key=='cost':
                data[2][0]['resident_bytes']=value
            cp=self.inspect(data,'fixture_only')['checkpoints']
            self.assertEqual(cp[0]['difference']['journal_conflict'],[1])
            self.assertTrue(cp[-1]['matches'])

    def test_reinstallation_is_never_steady(self):
        plans,journal,active=fixture()
        journal[4:4]=[event('evict',tile=1,serial=1),
            event('request',tile=1,request=2,source=SOURCE),
            event('install',**dict(ACTIVE,serial=2),ok=True,request=2)]
        for i,e in enumerate(journal,1):
            e['seq']=i
        active[-1].update(at=8,active=[dict(ACTIVE,serial=2)])
        cp=self.inspect((plans,journal,active),'fixture_only')['checkpoints']
        self.assertTrue(cp[0]['matches'] and cp[1]['matches'] and cp[1]['changed_since_prior'])
        journal[6]['serial']=1
        self.inspect((plans,journal,active))

    def test_late_install_after_replan_and_stale_unload(self):
        plans,journal,active=fixture()
        plans.append(dict(plans[0],generation=2))
        journal.insert(2,dict(event('plan'),generation=2))
        for i,e in enumerate(journal,1):
            e.update(seq=i,generation=2 if i>=3 else 1)
        for row in active:
            row.update(at=row['at']+1,generation=2)
        out=self.inspect((plans,journal,active))
        self.assertIn('stale',out['reason'])
        data=fixture()
        data[1][3]=dict(event('evict',tile=1,serial=2),seq=4)
        self.assertIn('eviction',self.inspect(data)['reason'])

    def test_failures_and_unknowns_never_prove_coverage(self):
        for key,value in [('pending',True),('jobs',1),('stopped',True),('limit',r.BUDGET-1),
                          ('errors',1),('overflow',True),('scene',2),('view','e'*64),
                          ('generation',2),('run','other'),('at',99),('resident_bytes',2048)]:
            data=fixture()
            data[2][-1][key]=value
            self.inspect(data)
        for key,value in [('op','stop'),('op','reduce'),('ok',False),('source','d'*64),
                          ('request',True),('tile',2304),('serial',2),('seq',1),('scene',4)]:
            data=fixture()
            data[1][2][key]=value
            self.inspect(data)

    def test_pending_install_and_truncated_journal(self):
        for i in range(5):
            data=fixture()
            del data[1][i]
            self.inspect(data)
        data=fixture()
        del data[1][2]
        for i,e in enumerate(data[1],1):
            e['seq']=i
        for row in data[2]:
            row['at']-=1
        self.assertIn('pending', self.inspect(data)['reason'])

    def test_empty_plan_requires_complete_scan(self):
        plans,journal,active=fixture()
        p=plans[0]
        p.update(ranked=[],keep=[],outside_lod=list(range(r.TILES)))
        del journal[1:3]
        for j in (1,2):
            journal[j]['seq']=j+1
            active[j-1].update(at=j+1,active=[],resident_bytes=0)
        data=plans,journal,active
        self.assertTrue(self.inspect(data,'fixture_only')['checkpoints'][0]['matches'])
        p['complete']=False
        self.inspect(data)
        p['complete']=True
        p['outside_lod'].pop()
        self.inspect(data)

    def test_selection_unknown_charge_missing_provenance_and_duplicate_ids(self):
        for field,value in [('source',None),('source','0'*64),('cost',None),('cost',0),('cost',False)]:
            data=fixture()
            data[0][0]['ranked'][0][field]=value
            self.inspect(data)
        for group in ['ranked','keep','outside_lod']:
            data=fixture()
            values=data[0][0][group]
            values.append(values[0])
            self.inspect(data)
        data=fixture()
        data[2][-1]['active']*=2
        self.inspect(data)

    def test_retained_page_across_two_plans_needs_matching_source(self):
        plans,journal,rows=fixture()
        plans.append(dict(plans[0],generation=2,view='c'*64))
        journal.insert(4,dict(event('plan'),seq=5,generation=2))
        journal[5].update(seq=6,generation=2)
        rows[1].update(at=6,generation=2,view='c'*64)
        data=plans,journal,rows
        last=self.inspect(data,'fixture_only')['checkpoints'][-1]
        self.assertTrue(last['matches'] and last['changed_since_prior'])
        plans[1]['ranked']=[dict(TILE,source='d'*64)]
        last=self.inspect(data,'fixture_only')['checkpoints'][-1]
        self.assertFalse(last['matches'])
        self.assertEqual(last['difference']['source_conflict'],[1])
        plans[1].update(ranked=[dict(TILE,tile=2)],keep=[2],
                        outside_lod=[i for i in range(r.TILES) if i!=2])
        end=self.inspect(data,'fixture_only')['checkpoints'][-1]
        self.assertEqual(end['difference']['plan_minus_installed'],[2])
        self.assertEqual(end['difference']['installed_minus_plan'],[1])

    def test_pinned_sources_only(self):
        folder=self.root/'pin'
        folder.mkdir()
        pin=save(folder,fixture())
        for bad in (None,'', 'e'*64):
            self.assertEqual(r.inspect(folder,bad)['verdict'],'unproven')
        for file in (*r.FILES,'manifest.json'):
            path=folder/file
            original=path.read_bytes()
            path.write_bytes(original+b' ')
            self.assertEqual(r.inspect(folder,pin)['verdict'],'unproven')
            path.write_bytes(original)
        (folder/'stale').write_bytes(b'x')
        self.assertEqual(r.inspect(folder,pin)['verdict'],'unproven')
        with self.assertRaises(ValueError):
            r.decode('{"run":"a","run":"b"}')

    def test_frozen_rust_plan_parity(self):
        source=patch.D/'baseline/src218'
        geometry=(source/'graphics/src/apple/geometry.rs').read_text()
        self.assertEqual(sha256(geometry.encode()).hexdigest(),r.GEOMETRY)
        world=(source/'graphics/src/world.rs').read_text()
        extent=(source/'crates/sky-world/src/lib.rs').read_text()
        self.assertIn('pub const HALF_EXTENT: f64 = 24576.;',extent)
        self.assertIn('pub const SIDE: usize = 2 * sky_world::HALF_EXTENT as usize / 1024;',world)
        self.assertIn('pub const TILE_COUNT: usize = SIDE * SIDE;',world)
        self.assertEqual((2*24576//1024)**2,r.TILES)
        rust=['const TILE_COUNT:usize=2304;']
        for prefix in ['pub(super) const SLOTS:', 'const LIMIT:']:
            line=next(s for s in geometry.splitlines() if s.startswith(prefix))
            rust.append(line.replace('pub(super) ',''))
        rust.append(geometry[geometry.index('fn plan('):geometry.index('pub(super) struct Stream')])
        rust.append('fn main() {')
        cases=[[0,1,r.BUDGET,3],[r.BUDGET,1],[1]*169,[0]*7,[],[1,2,3,r.BUDGET-6]]
        for costs in cases:
            rust.append('''{
                let mut costs=[None;TILE_COUNT];
                let charges:&[u64]=&%s;
                let mut wanted=Vec::new();
                for (i,c) in charges.iter().enumerate() {
                    costs[i]=Some(*c);wanted.push((i,i as f32));
                }
                plan(&mut wanted,&costs,LIMIT);
                println!("{:?}",wanted.iter().map(|v| v.0).collect::<Vec<_>>());
            }'''%costs)
        rust.append('}')
        exe=self.root/'frozen-plan'
        subprocess.run([BIN/'rustc','--edition','2021','-','-o',exe],input='\n'.join(rust).encode(),check=True)
        lines=subprocess.run([exe],check=True,capture_output=True).stdout.splitlines()
        self.assertEqual(len(lines),len(cases))
        for charges,line in zip(cases,lines):
            plan=fixture()[0][0]
            plan.update(ranked=[dict(TILE,tile=i,cost=c) for i,c in enumerate(charges)],
                        outside_lod=list(range(len(charges),r.TILES)),keep=json.loads(line))
            wanted,excluded=r.selection(plan)
            self.assertEqual(list(wanted),json.loads(line))
            self.assertEqual(len(wanted)+sum(map(len,excluded.values())),len(charges))

    def test_legacy_221_cannot_promote_aggregate_counts(self):
        paths=sorted((patch.D/'frames/b221/map').glob('cmpMap[1-8]/01-*/stream.csv'))
        self.assertEqual(len(paths),8)
        proc=subprocess.run([sys.executable,'-B',HERE/'residency.py','--legacy-stream',*paths],
                            capture_output=True)
        self.assertEqual(proc.returncode,2)
        self.assertEqual(proc.stdout,(HERE/'b221-residency.json').read_bytes())
        for row in json.loads(proc.stdout):
            self.assertEqual(row['verdict'],'unproven')
            self.assertIsNone(row['terrain_covered'])
            self.assertEqual(len(row['missing_fields']),6)
            last=row['last_aggregate_raw']
            self.assertEqual((last['wanted'],last['active'],last['resident_bytes']),
                             ('83','83','117367948'))


if __name__=='__main__':
    unittest.main(verbosity=2)
