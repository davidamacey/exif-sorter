#!/bin/bash
# Run every command of a built image on synthetic files, as a user would.
# usage: smoke_test_image.sh IMAGE
set -euo pipefail

image="${1:?usage: smoke_test_image.sh IMAGE}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/in" "$work/out"

run() {
    docker run --rm --user "$(id -u):$(id -g)" -v "$work/in:/input" -v "$work/out:/output" "$image" "$@"
}
fail() {
    echo "smoke test: $1" >&2
    exit 1
}
count() { find "$1" -type f -name '*.jpg' | wc -l; }

echo one > "$work/in/IMG_20230501_101010.jpg"
echo two > "$work/in/IMG_20230502_101010.jpg"
touch "$work/in/.DS_Store"

run --version

# Nobody can answer the prompt, so nothing may change
if run sort /input /output < /dev/null; then fail "sort ran without approval"; fi
[[ "$(count "$work/in")" == 2 ]] || fail "files changed without approval"

# /photos is not mounted: moving there would lose the files with the container
if run sort /input /tmp/photos --yes; then fail "sort accepted an unmounted folder"; fi
[[ "$(count "$work/in")" == 2 ]] || fail "files were moved into the container"

run sort /input /output --yes --timezone America/New_York
[[ -f "$work/out/2023-05-01/IMG_20230501_101010.jpg" ]] || fail "sort did not place the file"
[[ "$(count "$work/in")" == 0 ]] || fail "sort did not move the files"

cp "$work/out/2023-05-01/IMG_20230501_101010.jpg" "$work/out/2023-05-01/IMG_20230501_101010 (1).jpg"
run audit /output
if run dedup /output --delete --yes < /dev/null; then fail "--yes approved a deletion"; fi
run dedup /output --yes
[[ "$(count "$work/out")" == 3 ]] || fail "dedup lost a file"
[[ "$(count "$work/out/00_duplicates")" == 1 ]] || fail "dedup did not set the copy aside"

log="$(find "$work/out/00_logs" -name 'sort_*.log')"
run undo "/output/00_logs/$(basename "$log")" --yes
[[ "$(count "$work/in")" == 2 ]] || fail "undo did not bring the files back"
run clean /output --yes
echo "smoke test: passed"
