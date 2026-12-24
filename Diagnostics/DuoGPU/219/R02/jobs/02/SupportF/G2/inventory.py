"""Use only sealed first-corner statistics, never infer pixel or draw coverage."""
import csv
import io
import json
from patch import ROOT, require, digest, A1, source
from oracle import Dispatch, fn

D=ROOT.parents[3]
INPUT=D/'reviews/R2/F1/input/F1'
PINS={
    'tiles':'fdf6bc90e4107ff374ead6174f4ac7c9b4292561b1b4980e8108a6def97d06d5',
    'face_inventory':'8d43874bbf0ee8f9dbba3eff431a8be4d7b5ca2f92a8de12f7b9c2641a8d4276',
    'scene':'8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc',
    'pipeline':'59694974d7aad7d2cff0b59e8124dec45a40a9947a896ca172aedefd52bcbbc1',
}


def sealed(key):
    p=(D/'baseline/src218/graphics/src/apple'/(key+'.rs') if key in ('scene','pipeline')
       else INPUT/'evidence'/(key+'.csv'))
    text=p.read_bytes().decode()
    require(digest(text)==PINS[key],key+' drift')
    return text


def inventory():
    scene=sealed('scene')
    pipeline=sealed('pipeline')
    require('opaque: depth(d, true, true)' in scene and 'MTLCompareFunction::GreaterEqual' in scene
            and 'z.set_depth_write_enabled(write)' in scene,'reverse opaque depth')
    for label,entry in [('facade','facade_fs'),('facade_mirror','facade_clip_fs'),
                        ('town','land_fs'),('mirror_land','mirror_land_fs')]:
        require(any(label+': pipe(' in l and '"'+entry+'"' in l for l in pipeline.splitlines()),label)
    dome=[{k:r[k] for k in ('source','sha256','k','dome_count','dome_witness_0')}
          for r in csv.DictReader(io.StringIO(sealed('face_inventory'))) if int(r['dome_count'])]
    rows=list(csv.DictReader(io.StringIO(sealed('tiles'))))
    mixed=[r for r in rows if len(r['materials'].split())>1]
    selected=[r for r in mixed if r['district']=='06' and (r['bx'],r['bz'])==('3','-7')]
    paths={}
    for lib in ['clear_dusk','daylight']:
        a=(A1/(lib+'.metal')).read_text()
        paths[lib]={}
        for arm in ['A','FS','F']:
            s=source(a,arm)
            for entry in ('land_fs','mirror_land_fs','facade_clip_fs'):
                require(fn(s,entry)==fn(a,entry),'mixed, wet or mirror entry changed')
            dispatch=Dispatch(s)
            lookup={str(k):dispatch(k,0.) for k in range(128)}
            distinct=[r for r in selected if len({lookup[k] for k in r['materials'].split()})>1]
            require(distinct,'missing mixed tile witnesses')
            paths[lib][arm]={r['page_0']+'/'+r['tile_0']:{k:lookup[k] for k in r['materials'].split()}
                             for r in distinct}
        require(paths[lib]['A']==paths[lib]['FS']==paths[lib]['F'],'real tag-set route drift')
    # Concrete 221 material labels; equal reverse-Z coverage is synthetic.
    # Opaque comparison chooses the later draw. Ray traversal uses lower ID.
    def depth_winner(draws):
        z=0.
        chosen=None
        for ident,d in draws:
            if d>=z:
                z=d
                chosen=ident
        return chosen
    samples=[('k47',.5),('k33',.5)]
    ordered=depth_winner(samples)
    sorted_by_material=depth_winner(samples[::-1])
    require(ordered!=sorted_by_material,'depth order fixture failed')
    return dict(pins=PINS,scope='first corner only, no visibility or actual overlap claim',
                dome=dome,dome_faces=sum(int(r['dome_count']) for r in dome),
                tile_count=len(rows),mixed_tiles=len(mixed),overlapping_bin_mixed=len(selected),
                bin_06='floor(x/448)=3, floor(z/448)=-7',distinct_routes=paths,
                reverse_z=dict(inputs=samples,real_rule=ordered,reordered=sorted_by_material,
                               status='CPU_WITNESS',hardware='UNVERIFIED'))


if __name__=='__main__':
    r=inventory()
    print(json.dumps(r,indent=2,sort_keys=True))
