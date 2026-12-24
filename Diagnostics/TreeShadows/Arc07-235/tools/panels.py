from patchlib import change,Path
import sys
D=Path(__file__).resolve().parents[1]
r=D/sys.argv[1]/'graphics/src/apple'
p=D/'jobs/ui/panels.rs'
s=p.read_text().replace('for (name, (w, h), mut s) in cases {','for (case_id,(name, (w, h), mut s)) in cases.into_iter().enumerate() {')
s=s.replace('for (suffix, under) in BACKDROPS {','for (kind,(_, under)) in BACKDROPS.into_iter().enumerate() {')
s=s.replace('format!("{name}{suffix}.png")','format!("{}-panel.png",360+case_id*2+kind)')
s=s.replace('format!("{name}.txt")','format!("{}-{name}.txt",360+case_id*2)')
(r/'panels.rs').write_text(s)
with (r/'ui.rs').open('a') as f:f.write('\n#[cfg(test)]\n#[path="panels.rs"]\nmod panels;\n')
