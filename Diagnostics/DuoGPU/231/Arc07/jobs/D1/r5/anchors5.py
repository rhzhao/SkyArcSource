"""Read original indexed vertices again, including the normal-selection sentinel."""
from shared5 import *
LIB=r'''
fn inspect(tag:u32,pg:usize,m:&Mesh,f:&mut BufWriter<File>){
    for line in std::fs::read_to_string("wants.csv").unwrap().lines().skip(1){
        let v:Vec<usize>=line.split(',').map(|x|x.parse().unwrap()).collect();
        if v[0]!=tag as usize ||v[1]!=pg{continue}
        let i=v[2];assert_eq!(i%3,0);
        for lane in 0..3{
            let j=m.indices[i+lane] as usize;
            let v=&m.vertices[j];
            let raw:&[u8]=bytemuck::bytes_of(v);
            let packed=SurveyVertex::quantize(v);
            let q:Vec<u8>=match tag{
                0=>bytemuck::bytes_of(&FacadeVertex::encode(v)).to_vec(),
                1=>raw.to_vec(),
                _=>bytemuck::bytes_of(&packed).to_vec(),
            };
            let hex=|a:&[u8]|a.iter().map(|b|format!("{b:02x}")).collect::<String>();
            writeln!(f,"{tag},{pg},{i},{lane},{j},{},{},{},{},{},{},{},{}",v.p[0],v.p[1],v.p[2],v.part,v.paint[3],packed.normal_class[3],hex(raw),hex(&q)).unwrap();
        }
    }
}
fn outfile(path:&str)->BufWriter<File>{csv_file(path,"mesh,page,first,lane,vertex,x,y,z,part,info,survey_class,raw_le,submitted_le")}
'''
FAC=r'''
pub fn run(){
    let mut out=outfile("raw-facade-fine.csv");let mut pg=0;
    for pack in PACKS{
        let bytes=std::fs::read(pack).unwrap();
        append_city(&mut Mesh::default(),true,&bytes,Some(&mut |m|{
            pg+=1;inspect(0,pg,&m,&mut out)
        }));
    }
    for l in std::fs::read_to_string("tile_ids.csv").unwrap().lines().skip(1){
        let uid=l.parse().unwrap();let m=detailed(uid);inspect(1,uid,&m,&mut out);
    }
}
'''
PAGE=r'''
pub fn run(){let mut out=outfile("raw-page0.csv");inspect(2,0,&page_zero(),&mut out);}
'''
def run():
    guard()
    tris={};drawn={int(r['tile'])for r in read('active.csv')}
    for name in ('facade','terrain','surface'):
        for t in b.load_z(name+'-tris.csv.z'):
            if t['kind']not in ('facade','fine','town','town_water'):continue
            mesh={'facade':0,'terrain':1,'surface':2}[name]
            pg,i=nums(t,'page first')
            if mesh==1 and pg not in drawn:continue
            k=(mesh,pg,i)
            items=list(zip(nums(t,'i0 i1 i2'),g.unpack(t)))
            assert tris.setdefault(k,items)==items
    table('wants.csv','mesh page first',sorted(tris))
    a=exact(bytes4.generate(),'include!("'+str(Q/'attest.rs')+'");',LIB+FAC)
    cpu('anchors_town_later',a)
    c=src(Q/'surfaces4.rs').split('fn traffic(')[0]
    a=exact(surfaces.source(),'include!("'+str(Q/'surfaces4.rs')+'");',c+LIB+PAGE)
    cpu('anchors_town',a)
    n=0
    for p in ('raw-facade-fine.csv','raw-page0.csv'):
        for r in read(p):
            key=nums(r,'mesh page first')
            x=tris[key][int(r['lane'])]
            assert x[0]==int(r['vertex'])and x[1]==struct.unpack_from('<3f',bytes.fromhex(r['raw_le']))
            n+=1
    assert n==len(tris)*3
    print('complete index, position and raw source checks',n,flush=True)
    store('anchors.sha256')
if __name__=='__main__':run()
