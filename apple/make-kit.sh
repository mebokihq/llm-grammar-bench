#!/bin/bash
# Builds the Apple Intelligence kit: apple/kit/ (+ apple/meboki-grammar-bench-apple.zip) with the runner binary
# (meboki-eval-run from a clone of github.com/mebokihq/meboki, built against the macOS 26 SDK, signed ad hoc), cases.jsonl and run-apple.sh.
# Copy the zip to a macOS 26 Mac, unzip, run ./run-apple.sh.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# The Meboki source: a clone next to this repo by default (git clone https://github.com/mebokihq/meboki).
APP="${MEBOKI_APP:-$HERE/../../meboki}"
[ -f "$APP/Package.swift" ] || { echo "Meboki source not found at $APP (set MEBOKI_APP)"; exit 1; }
KIT="$HERE/kit"

(cd "$APP" && swift build -c release --product meboki-eval-run)
BIN="$(cd "$APP" && swift build -c release --show-bin-path)/meboki-eval-run"
python3 "$HERE/../cases.py"

rm -rf "$KIT" "$HERE/meboki-grammar-bench-apple.zip"
mkdir -p "$KIT"
cp "$BIN" "$KIT/meboki-eval-run"
cp "$HERE/../cases.jsonl" "$HERE/run-apple.sh" "$KIT/"
chmod +x "$KIT/meboki-eval-run" "$KIT/run-apple.sh"
codesign --force --sign - --identifier com.meboki.eval-run "$KIT/meboki-eval-run"
(cd "$HERE" && /usr/bin/ditto -c -k --norsrc --noextattr --keepParent kit meboki-grammar-bench-apple.zip)
echo "Kit: $HERE/meboki-grammar-bench-apple.zip"
