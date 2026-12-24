set -e
export CARGO_TARGET_DIR=/tmp/sky163/reference-target
cd /tmp/skyarc159/restore
shasum -a 256 -c SWRT.sha256 > /tmp/sky163/verify
cargo test --locked --offline --release -p sky-arc --lib atlas_review --no-run
for x in day dusk sunset night;do
 env ATLAS_SETTLE=1 ATLAS_SHOTS=/tmp/sky163/dev/$x ATLAS_$(echo "$x" | tr a-z A-Z)=1 cargo test --locked --offline --release -p sky-arc --lib atlas_review -- --ignored --nocapture
done
