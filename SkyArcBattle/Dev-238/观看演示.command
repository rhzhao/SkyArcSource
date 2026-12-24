#!/bin/zsh
set -eu
cd -- "${0:A:h}"
exec /usr/bin/open -n "./SkyArc Battle.app" --args --battle-demo --day
