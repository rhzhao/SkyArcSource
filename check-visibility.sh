#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .build
xcrun clang++ -O3 -std=c++17 -c Core/Flight.cpp -o .build/visibility-core.o
xcrun swiftc -O -module-cache-path .build/modules -import-objc-header Core/Flight.h App/Mesh.swift App/Terrain.swift App/Forest.swift App/Environment.swift Checks/Visibility.swift .build/visibility-core.o -lc++ -o .build/visibility
.build/visibility
