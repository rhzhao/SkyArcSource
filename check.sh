#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .build
xcrun clang++ -std=c++17 -O3 -Wall -Wextra -Werror Core/Flight.cpp Checks/FlightTests.cpp -o .build/check
.build/check
