#!/bin/bash
set -euo pipefail

engine=$1
base=$2
dir=$(dirname "$0")

# A locally built SDK can change without changing its tag.
if ! id=$("$engine" image inspect --format '{{.Id}}' "$base" 2>/dev/null); then
    "$engine" pull "$base" >&2
    id=$("$engine" image inspect --format '{{.Id}}' "$base")
fi
key=$({ echo "$id"; cat "$dir/mesa.Dockerfile"; } | sha256sum)
image="localhost/proton-salkim-sdk:${key%% *}"

if ! "$engine" image inspect "$image" >/dev/null 2>&1; then
    "$engine" build --build-arg "STEAMRT_IMAGE=$base" -t "$image" \
        -f "$dir/mesa.Dockerfile" "$dir/context" >&2
fi
echo "$image"
