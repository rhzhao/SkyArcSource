from pathlib import Path
p=Path(__file__).with_name('extend159.py')
src=p.read_text()
i=src.index("save(m/'mobile/survey.rs',[" )+len("save(m/'mobile/survey.rs',[")
src=src[:i]+r"""
 ('    picture: Option<Texture>,','    picture: Option<Texture>,\n    cold_photo: Option<Row>,'),
 ('            picture: None,','            picture: None,\n            cold_photo: None,'),
 ('let dest = self.path.join(format!("{:02}.png", self.id));','''let cold=self.cursor==0 && self.cold_photo.is_none();
        let dir=if cold { let p=self.path.join("warmup"); fs::create_dir_all(&p)?; p } else {self.path.clone()};
        let dest=dir.join(format!("{:02}.png",self.id));'''),
 ('png.write_header()?.write_image_data(&bytes)?;\n        self.cursor += 1;', '''let mut writer=png.write_header()?;
        writer.write_image_data(&bytes)?;
        writer.finish()?;
        if cold { self.cold_photo=Some(self.frames.pop().ok_or_else(||io::Error::other("missing photo stamp"))?); }
        else {self.cursor+=1;}'''),
 ('let mut out = io::BufWriter::new(fs::File::create(self.path.join("flight.csv"))?);','''if let Some(row)=&self.cold_photo {
            self.write_rows(self.path.join("warmup/flight.csv"),std::slice::from_ref(row))?;
        }
        self.write_rows(self.path.join("flight.csv"),&self.frames)
    }
    fn write_rows(&self,file:PathBuf,rows:&[Row])->io::Result<()> {
        let mut out = io::BufWriter::new(fs::File::create(file)?);'''),
 ('for r in &self.frames {','for r in rows {'),"""+src[i:]
a="pub fn native_wait(wait:f64) {"
src=src.replace(a,'''#[no_mangle]
pub unsafe extern "C" fn arc_lab_composite(raw:*mut c_void) {
    if raw.is_null(){return;}
    if LAB.with(|l|l.borrow().as_ref().is_some_and(|t|t.diagnostic)){
        let p=unsafe{RenderPassDescriptorRef::from_ptr(raw.cast())};
        wgpu::hal::metal::lab_meter::attach(p,"Composite");
    }
}
'''+a)
j=src.index("(d/'inputs/159-compare.patch')")
src=src[:j]+"""save(Path('platform/Apple/FlightLab/Game.h'),add='\\nvoid arc_lab_composite(void *);\\n')
save(Path('platform/Apple/FlightLab/FlightFX.swift'),[
 ('      guard let enc = cmd.makeRenderCommandEncoder(descriptor: p)', '''      arc_lab_composite(Unmanaged.passUnretained(p as AnyObject).toOpaque())
      guard let enc = cmd.makeRenderCommandEncoder(descriptor: p)''')])
"""+src[j:]
p.with_name("extend159b.py").write_text(src)
