// Independent all-facade rescan. Only the 33 registered pixels, 257² samples per pixel.
// Grid is inclusive at +/-0.5 pixel. Off-center values are artificial probes, not GPU samples.
const SUBGRID: usize = 257;
#[derive(Clone,Copy,Default)]
struct Best {depth:u32, first:u32, page:u8, draw:u8, tag:i16, equal:u16, count:u16}
struct Stream { maps:BTreeMap<(usize,usize,usize),Vec<Best>> }
impl Stream {
    fn new(_label:&str)->Self{
        let mut maps=BTreeMap::new();
        for line in std::fs::read_to_string("targets.csv").unwrap().lines().skip(1) {
            let t:Vec<usize>=line.split(',').map(|s|s.parse().unwrap()).collect();
            maps.insert((t[0],t[1],t[2]),vec![Best::default();SUBGRID*SUBGRID]);
        }
        Self{maps}
    }
    fn finish(self){
        let mut raw=flate2::write::ZlibEncoder::new(BufWriter::new(File::create_new("micro.bin.z").unwrap()),flate2::Compression::fast());
        let mut keys=csv_file("micro_keys.csv","serial,x,y,position0");
        for (i,((s,x,y),cells)) in self.maps.into_iter().enumerate(){
            writeln!(keys,"{s},{x},{y},{i}").unwrap();
            let mut bytes=Vec::with_capacity(16*cells.len());
            for h in cells{
                bytes.extend(h.depth.to_le_bytes());bytes.extend(h.first.to_le_bytes());
                bytes.push(h.page);bytes.push(h.draw);bytes.extend(h.tag.to_le_bytes());
                bytes.extend(h.equal.to_le_bytes());bytes.extend(h.count.to_le_bytes());
            }
            raw.write_all(&bytes).unwrap();
        }
        raw.finish().unwrap();
    }
}
impl Frame{
    fn tri(&mut self,o:&mut Stream,_kind:&str,page:usize,draw:usize,i:usize,tag:i32,_idx:[u32;3],xyz:[Vec3;3],relative:bool){
        assert!(!relative);
        self.drawn+=1;
        let s=clip(xyz.map(|p|(self.vp*(p-self.v.p).extend(1.)).as_dvec4()));
        if s.kind<2{return}
        for j in 2..s.len{
            let a=s.v[0];let b=s.v[j-1];let c=s.v[j];
            let lo=a.min(b).min(c);let hi=a.max(b).max(c);
            let x0=(lo.x-1.).ceil().max(0.)as usize;let y0=(lo.y-1.).ceil().max(0.)as usize;
            let x1=hi.x.floor()as isize;let y1=hi.y.floor()as isize;
            if x0 as isize>x1||y0 as isize>y1{continue}
            let f=self.ys.partition_point(|&k|k<y0);
            for &y in &self.ys[f..]{
                if y as isize>y1{break;}
                let row=&self.rows[y];
                for &x in &row[row.partition_point(|&k|k<x0)..]{
                    if x as isize>x1{break;}
                    let cells=o.maps.get_mut(&(self.s,x,y)).unwrap();
                    let left=((lo.x-x as f64)*256.).ceil().max(0.) as usize;
                    let top=((lo.y-y as f64)*256.).ceil().max(0.) as usize;
                    let right=((hi.x-x as f64)*256.).floor().min(256.) as usize;
                    let bottom=((hi.y-y as f64)*256.).floor().min(256.) as usize;
                    for v in top..=bottom{
                        for u in left..=right{
                            let p=DVec3::new(x as f64+u as f64/256.,y as f64+v as f64/256.,0.);
                            if let Some((z,_))=hit(p,[a,b,c]) {
                                let h=&mut cells[v*SUBGRID+u];
                                h.count+=1;
                                if v==128&&u==128{self.covered+=1;}
                                let d=z.to_bits();assert!(d>0&&d<0x7f800000);
                                if d>=h.depth{
                                    h.equal=if d==h.depth{h.equal+1}else{0};
                                    h.depth=d;h.draw=draw.try_into().unwrap();h.page=page.try_into().unwrap();
                                    h.first=i.try_into().unwrap();h.tag=tag.try_into().unwrap();
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
