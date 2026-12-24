p(){ f=$1; shift; for r in "$@"; do echo "--- $f:$r"; sed -n "${r/-/,}p" $f | cut -c1-190; done; }
p sky-aero/src/lib.rs 12 23-24 117-119 250 269-272
p sky-world/src/lib.rs 12-15 68-70 105-112 122 126
p sky-world/src/relief.rs 8 84-88
p sky-world/src/kovik.rs 8 25
p sky-world/src/plan.rs 69-74
p sky-sim/src/lib.rs 36-40 96 249 302 378-379 485-490
p sky-sim/src/field.rs 14 21-30 60-63 68
p sky-sim/src/sea.rs 31-33
p sky-view/src/lib.rs 4-8
p sky-host/src/lib.rs 36-42
