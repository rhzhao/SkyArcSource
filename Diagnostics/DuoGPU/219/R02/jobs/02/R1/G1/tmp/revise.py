from pathlib import Path
p=Path('patch.py')
s=p.read_text()
a=s.index('HEADER = ')
b=s.index('CHAIN = ')
s=s[:a]+'''HEADER = """// duo219 GP219-v1: reuse the original color(0) in a diagnostic-only replay.
struct GP219 { uint bits; uint winner; uint candidates; float weight; };
inline metal::float4 gp219_pack(thread const GP219& gp, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    uint flags = 0xd0000000u | gp.bits | (gp.winner << 19u) | (gp.candidates << 24u);
    // The high nibble keeps the bit pattern finite and normal in RG32Float.
    return metal::float4(as_type<float>(flags), gp.weight, 0.0f, 1.0f);
}

"""
''' + s[b:]
a=s.index('# Every unblended')
b=s.index('def one(')
s=s[:a]+'''# The secondary draw stops immediately after sky. Transparent draws neither
# write depth nor label the underlying receiver. Mirror callers still pass an
# empty thread-local value, but never encode it in their outputs.
PSO = {'air':'air_vs', 'skin':'air_vs', 'deck':'deck_vs', 'facade':'facade_vs',
       'land':'land_vs', 'town':'settlement_vs', 'ridge':'ridge_vs', 'sea':'sea_vs',
       'grove':'grove_vs', 'sky':'sky_vs', 'traffic':'traffic_vs'}
FRAG = {key: {'land':'terrain', 'town':'land', 'grove':'tree'}.get(key,key)+'_fs' for key in PSO}
MIRROR = ('mirror_ridge_fs','mirror_land_fs','facade_clip_fs')


''' + s[b:]
a=s.index('    for name in OPAQUE:')
b=s.index('def host_edits():')
s=s[:a]+'''    for name in (*FRAG.values(), *MIRROR):
        key = f'fragment {name}Output {name}(\\n'
        if s.count(key) != 1:
            raise ValueError('GP219 missing ' + name)
        pos = s.index('\\n) {\\n', s.index(key)) + 5
        end = s.index('\\n}', pos)
        body = s[pos:end]
        if name not in MIRROR:
            ret = 'return ' + name + 'Output { '
            lines = [line for line in body.splitlines() if ret in line]
            if not lines:
                raise ValueError('GP219 no output ' + name)
            for line in lines:
                if not line.endswith(' };'):
                    raise ValueError('GP219 unexpected return ' + line)
                expr = line.split(ret)[1][:-3]
                new = line.replace(ret + expr, ret + 'gp219_pack(gp, g.direction.w, ' + expr + ')')
                body = one(body, line, new)
        s = s[:pos] + '    GP219 gp = {};\\n' + body + s[end:]
    return s


''' + s[b:]
a=s.index("        ('pipeline.rs',")
b=s.index("        ('render.rs', 't.save_photo")
s=s[:a]+'''        ('pipeline.rs', 'pub(super) struct Programs {', """#[derive(Clone)]
pub(super) struct Programs {
    pub(super) gp219: Option<Box<Programs>>,"""),
        ('pipeline.rs', '    let p = RenderPipelineDescriptor::new();', """    make219(d, lib, vs, fs, alpha, false)
}
fn make219(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();"""),
        ('pipeline.rs', '        a.set_pixel_format(if matches!(fs, "cloud_fs" | "shock_fs") {',
         """        a.set_pixel_format(if probe {
            super::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {"""),
        ('pipeline.rs', '        Ok(Self {\\n            air: pipe("air_vs", "air_fs")?,',
         """        let mut result = Self {
            gp219: None,
            air: pipe("air_vs", "air_fs")?,"""),
        ('pipeline.rs', '            post: make(d, &post, "vs", "fs", false)?,\\n        })',
         """            post: make(d, &post, "vs", "fs", false)?,
        };
        if rt && matches!(super::lab218::arm(), super::lab218::Arm::GP)
            && src.contains("struct GP219 {")
        {
            // Same selected library object, no independent compile or AS.
            let mut raw = result.clone();
""" + ''.join(f'            raw.{k} = make219(d, &shader, "{vs}", "{FRAG[k]}", false, true)?;\\n'
                  for k,vs in PSO.items()) + """            result.gp219 = Some(Box::new(raw));
        }
        Ok(result)"""),
        ('scene.rs', 'pub(super) struct Targets {', """pub(super) struct Targets {
    pub(super) gp219: Option<super::gp219::Targets>,"""),
        ('scene.rs', '            image: texture(d, size, COLOR, false)?,', """            gp219: super::gp219::Targets::new(d, size)?,
            image: texture(d, size, COLOR, false)?,"""),
        ('render.rs', '            scene.encode(\\n                &self.d,', """            if let Some(gp) = &s.targets.gp219 {
                gp.request(trial.as_ref().is_some_and(|t| t.wants_gp219()));
            }
            scene.encode(
                &self.d,"""),
        ('trial.rs', '    fn capture(&self) -> bool {', """    pub(super) fn wants_gp219(&self) -> bool {
        !self.interrupted && (self.capture() ||
            (self.gp219_east && (550..580).contains(&(self.frames.len()+1))))
    }
    fn capture(&self) -> bool {"""),
''' + s[b:]
p.write_text(s)
