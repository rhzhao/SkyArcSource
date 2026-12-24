# One rule broken at a time in a copy of the final source. Which unit tests notice?
. /Volumes/SkyArcStorage/Diagnostics/LOD/02/opus2/env.sh
cd $LOD_HOME
m() { name=$1; shift; rm -rf mut/$name; cp -R base/sky-lod mut/$name; python3 - "$name" "$@" <<'P'
import sys
name,f,a,b=sys.argv[1:5]
p=f"mut/{name}/src/{f}"; s=open(p).read(); assert s.count(a)>=1,(name,a); open(p,'w').write(s.replace(a,b,1))
P
( cd mut/$name && CARGO_TARGET_DIR=$LOD_HOME/target/mut cargo test --release --lib -- --test-threads 4 > $LOD_HOME/logs/mut-$name.log 2>&1 )
echo "== $name: $(grep -E '^test result' logs/mut-$name.log)"; grep -E "^test .*FAILED" logs/mut-$name.log; }
m outline0 simplify.rs "outline: 1., drop: true" "outline: 0., drop: true"
m retreat0 simplify.rs "retreat: 1., outline" "retreat: 0., outline"
m nocover simplify.rs "w.shown[t as usize][0] = k.is_none();" "let _ = k;"
m nocontrast simplify.rs "w.cover[id as usize] = w.cover[id as usize].max(k.unwrap_or(0.));" ""
m nojoin simplify.rs "std::array::from_fn(|i| kept.1[i] || gone.1[i ^ turned])" "{ let _ = turned; kept.1 }"
m noturn simplify.rs "gone.1[i ^ turned]" "gone.1[i ^ (turned * 0)]"
m snapcpu dag.rs "if self.start >= SNAP {" "if self.start > 2. {"
m oldpredict simplify.rs "if let Some(k) = (0..i).find(|&k| key(&fan[k].1) == key(&fan[i].1)) {" "if let Some(k) = (0..0).find(|&k: &usize| key(&fan[k].1) == key(&fan[i].1)) {"
m linear simplify.rs ".powi(2)).min(FADE)" ").min(FADE)"
m free002 simplify.rs "if depth <= 0.02 {" "if depth <= 0.2 {"
