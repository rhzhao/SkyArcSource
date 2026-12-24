from pathlib import Path
def edit(path,*pairs):
 p=Path(path)
 s=p.read_text()
 for a,b in pairs:
  assert s.count(a)==1,(path,a,s.count(a))
  s=s.replace(a,b)
 p.write_text(s)
edit('graphics/src/apple/scene.rs',
 ('if u.sun[3] > 0. && u.sun[1] < 0.25','if u.sun[3] > 0. && u.sun[1] > 0. && u.sun[1] < 0.25'),
 ('                for depth in [&self.shadow, &self.district, &self.foliage] {','''                for depth in [&self.shadow, &self.district, &self.foliage]
                    .into_iter().chain(self.landing_depth.iter())
                {'''))
edit('graphics/src/world.rs',
 ('    let mut m = decode(include_bytes!("../assets/arc09-lod2.mesh"));\n    m.indices.truncate(m.cut as usize);','    let mut m = decode_parts(include_bytes!("../assets/arc09-lod2.mesh"), 0..3);'),
 ('decode_from(include_bytes!("../assets/arc09-lod1.mesh"), 3)','decode_parts(include_bytes!("../assets/arc09-lod1.mesh"), 3..u32::MAX)'),
 ('decode_from(data, 0)','decode_parts(data, 0..u32::MAX)'),
 ('fn decode_from(data: &[u8], first: u32)', 'fn decode_parts(data: &[u8], parts: Range<u32>)'),
 ('if part < first {','if !parts.contains(&part) {'))
edit('graphics/native_shaders.rs',('                clear = clear.replace(field, value);','''                let ident = |b: u8| b.is_ascii_alphanumeric() || b == b'_';
                for (i, _) in clear.match_indices(field) {
                    let s = clear.as_bytes();
                    assert!(i == 0 || (!ident(s[i - 1]) && s[i - 1] != b'.'));
                    assert!(!s.get(i + field.len()).is_some_and(|&b| ident(b)));
                }
                clear = clear.replace(field, value);'''))
edit('platform/Apple/build-native.sh',('CFBundleVersion="203"','CFBundleVersion="205"'))
