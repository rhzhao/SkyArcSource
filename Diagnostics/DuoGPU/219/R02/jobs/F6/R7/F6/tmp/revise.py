from pathlib import Path
import sys
parent=Path(sys.argv[1])/'profile'
p=Path('profile/selector.rs')
s=(parent/p.name).read_text()
a=s.index('#[derive(Clone, Copy, Debug, PartialEq, Eq)]\npub struct PaintKey')
b=s.index('#[derive(Clone, Copy, PartialEq, Eq)]\npub struct RaySet',a)
s=s[:a]+Path('tmp/paint.rs').read_text()+s[b:]
s=s.replace('pub struct FrameSnapshot {',"pub struct FrameSnapshot<'a> {").replace('pub paint12: PaintPlan,',"pub paint12: PaintPlan<'a>,")
s=s.replace("snapshot: &'a FrameSnapshot,","snapshot: &'a FrameSnapshot<'a>,").replace('f.paint12.valid(f.generation)','f.paint12.valid(f.raster)')
s=s.replace("pub fn verify_frame(mode: Mode, f: &FrameSnapshot) -> Result<VerifiedFrame<'_>", "pub fn verify_frame<'a>(mode: Mode, f: &'a FrameSnapshot<'a>) -> Result<VerifiedFrame<'a>")
s=s.replace('impl FrameSnapshot {',"impl FrameSnapshot<'_> {").replace('fn frame(model: Aircraft, generation: u64) -> FrameSnapshot {',"fn frame<'a>(model: Aircraft, generation: u64) -> FrameSnapshot<'a> {")
a=s.index('        let mut paint12 = PaintPlan::new')
b=s.index('        FrameSnapshot {',a)
s=s[:a]+'''        // Isolated policy fixtures have no actual paint draws. The asset
        // and binding fixtures below provide explicit frozen draw schedules.
        let paint12=PaintAudit::new(None,&[]).seal();
'''+s[b:]
s=s.replace('            content: [49; 32],','            texture_view: Storage{id:120,incarnation:2,revision:1},\n            content: [49; 32],')
p.write_text(s)
p=Path('profile/asset_cases.rs')
s=(parent/p.name).read_text()
s=s.replace('    let verified: Vec<_> = sequence','''    let manifests:Vec<_>=sequence.iter().map(|(_,f)|[paint_draw(PaintPass::Main, f.body, 23)]).collect();
    for ((_,f),manifest) in sequence.iter_mut().zip(&manifests) {
        if f.raster.model==Arc49 {
            let k=paint(f.generation);
            let mut audit=PaintAudit::new(Some(k),manifest);
            audit.record(paint_draw(PaintPass::Main, f.body, 23),Some(k));
            f.paint12=audit.seal();
        }
    }
    let verified: Vec<_> = sequence''')
a=s.index('                if s.raster.model == Arc49 {')
b=s.index('                let plan = verify_frame',a)
s=s[:a]+'''                let pass=match (view,shock) {
                    ("mirror",_)=>PaintPass::Mirror,
                    (_,true)=>PaintPass::Shock,
                    _=>PaintPass::Main,
                };
                let planned=[paint_draw(pass,s.body,17)];
                if s.raster.model==Arc49 {
                    let k=paint(s.generation);
                    let mut audit=PaintAudit::new(Some(k),&planned);
                    audit.record(paint_draw(pass,s.body,17),Some(k));
                    s.paint12=audit.seal();
                }
'''+s[b:]
p.write_text(s)
