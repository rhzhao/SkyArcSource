#!/bin/bash
set -euo pipefail
cd "$K"
if [[ ! -d $D/mountain ]]; then
 cp -cR "$D/template" "$D/mountain"
 python3 -B -c "from HILL08.patch import apply;print(apply('$D/mountain'))"
 python3 -B prep_host.py "$D/mountain"
fi
if [[ ! -d $D/occView ]];then
 cp -cR "$D/occ" "$D/occView"
 python3 -B prep_host.py "$D/occView"
fi
if [[ ! -d $D/dyn2 ]];then
 cp -cR "$D/dyn" "$D/dyn2"
 python3 -B - <<'PY'
from prep_host import Path,once,os
p=Path(os.environ['D'])/'dyn2/graphics/src/apple/dyn_world.rs'
once(p,'                quality: 1,','                quality: if self.t.size[0]==2853 {2} else {1},')
PY
fi
for target in mountain occView dyn2;do
 if [[ ! -e "$D/bin/$target" ]]; then
 python3 -B serial.py bash build.sh "$target" "$target" > "$D/logs/build-$target" 2>&1
 tail -1 "$D/logs/build-$target"
 fi
done
