set -euo pipefail
P="$D/stock"
test ! -e "$P/replay3"
cd "$P/hostbound"
. "$P/finish3.sh"
