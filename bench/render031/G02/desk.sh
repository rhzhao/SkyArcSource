#!/bin/bash
set -eu
cd "$K"
function desk_block {
 python3 -B serial.py env EXCLUSIVE217=1 python3 -B G02/desktop31.py "$@"
}
for args in '1 1 mac' '0 1 mac' '1 2 mac' '0 2 mac' '1 1 restricted';do
 desk_block $args v1 survey4 phase4 auditclass4 auditclass8 audit8 audit4
done
for args in '1 1 mac' '0 1 mac' '1 2 mac' '0 2 mac';do
 desk_block $args tim1 mrt empty4 direct4 direct4 empty4 mrt
 desk_block $args tim2 organize4 organize8 prove4 prove8 prove8 prove4 organize8 organize4
 desk_block $args tim3 prove8 prove4 organize8 organize4 organize4 organize8 prove4 prove8
done
