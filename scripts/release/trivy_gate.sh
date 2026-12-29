#!/bin/bash
# Vulnerability gate: fail on HIGH and CRITICAL findings, except those in a reasoned allowlist.
#
# usage: trivy_gate.sh [--allowlist FILE] [--severity LIST] [--ignore-unfixed] [image|fs|config] TARGET
#   image  scan a built image (default)         fs  scan a directory (lockfiles)
#   config scan Dockerfiles and compose files
#
# Allowlist (default scripts/release/trivy-allowlist.txt): one entry per line,
# `CVE-2025-0001 exp:2025-04-01 # reason`, with the expiry in Trivy's .trivyignore syntax. Every entry needs
# both: a line with no reason, no date or a date that has passed is rejected (exit 2). As in Trivy, an entry has
# expired from 00:00 UTC on its date. Blank lines and lines that start with # are comments.
# Exit: 0 clean, 1 findings, 2 unusable input or a scan that did not run (never reported as clean).
set -euo pipefail

allowlist="scripts/release/trivy-allowlist.txt"
severity="${SCAN_SEVERITY:-HIGH,CRITICAL}"
extra=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --allowlist)
            allowlist="$2"; shift 2
            ;;
        --severity)
            severity="$2"; shift 2
            ;;
        --ignore-unfixed)
            extra+=(--ignore-unfixed); shift
            ;;
        *) break ;;
    esac
done
mode="image"
if [[ "${1:-}" =~ ^(image|fs|config)$ ]]; then
    mode="$1"
    shift
fi
target="${1:-}"
[[ -n "$target" ]] || {
    echo "usage: trivy_gate.sh [options] [image|fs|config] TARGET" >&2; exit 2
}
command -v trivy > /dev/null || {
    echo "trivy_gate: trivy is not installed" >&2; exit 2
}

# Checked in bash, not with `date -d`: the gate also runs on macOS.
is_date() {
    local year=$((10#${1:0:4})) day=$((10#${1:8:2})) last=0
    case "${1:5:2}" in
        01 | 03 | 05 | 07 | 08 | 10 | 12) last=31 ;;
        04 | 06 | 09 | 11) last=30 ;;
        02)
            last=28
            if ((year % 4 == 0 && (year % 100 != 0 || year % 400 == 0))); then last=29; fi
            ;;
    esac
    ((day >= 1 && day <= last))
}

entry='^[[:space:]]*([A-Za-z0-9_.:/-]+)[[:space:]]+exp:([0-9]{4}-[0-9]{2}-[0-9]{2})[[:space:]]+#[[:space:]]*[^[:space:]]'
today="$(date -u +%F)"
ignorefile="$(mktemp)"
trap 'rm -f "$ignorefile"' EXIT
if [[ -f "$allowlist" ]]; then
    lineno=0
    while IFS= read -r line || [[ -n "$line" ]]; do
        lineno=$((lineno + 1))
        [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
        where="trivy_gate: $allowlist:$lineno:"
        if [[ ! "$line" =~ $entry ]]; then
            echo "$where expected 'ID exp:YYYY-MM-DD # reason', with a reason and an expiry: $line" >&2
            exit 2
        fi
        id="${BASH_REMATCH[1]}"
        expires="${BASH_REMATCH[2]}"
        if ! is_date "$expires"; then
            echo "$where $expires is not a date" >&2
            exit 2
        fi
        if [[ ! "$expires" > "$today" ]]; then
            echo "$where $id expired on $expires: check for a fix, then remove the line or review it again" >&2
            exit 2
        fi
        echo "$id exp:$expires" >> "$ignorefile"
    done < "$allowlist"
fi

# Trivy exits 1 for its own errors too, so findings get a code of their own.
args=(--severity "$severity" --exit-code 10 --ignorefile "$ignorefile")
# `trivy config` rejects --no-progress and --scanners (0.76) and would print its usage instead of scanning.
[[ "$mode" == "config" ]] || args+=(--no-progress --scanners vuln)

# Trivy's cache takes one scan at a time, and every project's gate on a machine shares it. A scan that finds
# it locked waits for it (TRIVY_LOCK_WAIT seconds, default 45 min) instead of failing the gate.
errlog="$(mktemp)"
trap 'rm -f "$ignorefile" "$errlog"' EXIT
deadline=$((SECONDS + ${TRIVY_LOCK_WAIT:-2700}))
while :; do
    status=0
    trivy "$mode" "${args[@]}" ${extra[@]+"${extra[@]}"} "$target" 2> "$errlog" || status=$?
    cat "$errlog" >&2
    if [[ "$status" -ne 1 ]] || ! grep -q 'cache may be in use' "$errlog" || ((SECONDS >= deadline)); then
        break
    fi
    echo "trivy_gate: the trivy cache is in use by another scan; trying again in 30 s" >&2
    sleep 30
done
case "$status" in
    0) exit 0 ;;
    10) exit 1 ;;
    *)
        echo "trivy_gate: trivy did not finish the scan (exit $status)" >&2
        exit 2
        ;;
esac
