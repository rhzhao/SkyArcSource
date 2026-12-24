#!/bin/bash
# A local iOS development build and test. No Air, simulator or upload fallback.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
exec /usr/bin/python3 platform/Apple/install-duo.py "$@"
