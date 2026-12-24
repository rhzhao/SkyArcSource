from pathlib import Path
import os,hashlib
y=Path(os.environ['Y'])/'ship5'
def digest(f):
 return hashlib.sha256(Path(f).read_bytes()).hexdigest()
frozen={f:sha for sha,f in (r.split('  ',1) for r in (y/'frozen.sha256').read_text().splitlines())}
for file,sha in frozen.items():
 if digest(y/'frozen'/file)!=sha:
  raise ValueError(file)
changed={f for f,sha in frozen.items() if digest(f)!=sha}
allowed={'./graphics/src/world/proxy.rs','./bench/render020/proxy/metal/probe.rs','./bench/render020/proxy/metal/README.md'}
assert changed<=allowed, changed
assert '#[cfg(test)]\n#[allow(dead_code)]\npub(crate) mod proxy;' in Path('graphics/src/world.rs').read_text()
assert '#[cfg(all(test, target_os = "macos"))]\n#[path = "../../../bench/render020/proxy/metal/probe.rs"]\nmod proxy_metal_check;' in Path('graphics/src/apple/mod.rs').read_text()
print(len(frozen),'frozen verified, production drift 0. Bench/test-only drift:')
for f in sorted(changed):
 print(frozen[f],digest(f),f)
