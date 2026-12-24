#!/bin/bash
# Reopen the installed game after first-time trust. No signing or reinstall.
set -euo pipefail
cd "$(dirname "$0")"
exec ./Install-iPhone-Duo.command --verify-installed
