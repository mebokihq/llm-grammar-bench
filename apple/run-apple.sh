#!/bin/bash
# Grammar benchmark: Apple's on-device model (Apple Intelligence). Needs macOS 26+ with Apple Intelligence on.
# No Xcode or Python needed. Run from this folder:  ./run-apple.sh
# Writes results/apple-<macOS build>.jsonl and zips it to apple-results.zip. Takes ~10–20 minutes.
set -uo pipefail
KIT="$(cd "$(dirname "$0")" && pwd)"
cd "$KIT"
if [ -z "${BENCH_CAFFEINATED:-}" ]; then
  BENCH_CAFFEINATED=1 exec /usr/bin/caffeinate -ims /bin/bash "$KIT/$(basename "$0")" "$@"
fi

RUN="$KIT/meboki-eval-run"
if [ ! -x "$RUN" ]; then echo "meboki-eval-run missing next to this script"; exit 1; fi
mkdir -p results
BUILD="$(sw_vers -buildVersion)"
OUT="results/apple-$BUILD.jsonl"

echo "macOS $(sw_vers -productVersion) ($BUILD) · $(sysctl -n machdep.cpu.brand_string) · $(( $(sysctl -n hw.memsize) / 1073741824 )) GB"
if ! "$RUN" --probe > results/machine.json 2> results/probe.err; then
  echo "Apple's model can't run here: $(cat results/probe.err)"
  echo "If macOS blocked the binary:  xattr -dr com.apple.quarantine \"$KIT\""
  echo "Otherwise turn on Apple Intelligence (System Settings › Apple Intelligence & Siri) and wait until the model is ready."
  exit 1
fi

echo "Running $(wc -l < cases.jsonl | tr -d ' ') cases through Apple's on-device model…"
"$RUN" --apple --label "apple-$BUILD" --cases cases.jsonl --out "$OUT" --prompt us || echo "runner exited with an error; partial results kept"

rm -f apple-results.zip
/usr/bin/ditto -c -k --norsrc --noextattr --keepParent results apple-results.zip
echo
echo "Done: $KIT/apple-results.zip"
echo "Copy results/apple-$BUILD.jsonl into benchmark/results/ on the other Mac and run: python3 score.py"
