#!/usr/bin/env bash
# Upload one processed day as assets of the monthly data release (data-YYYY-MM).
set -euo pipefail
DAY="$1"
TAG="data-${DAY:0:7}"
# parallel jobs of the same month can race to create its release: tolerate losing
if ! gh release view "$TAG" >/dev/null 2>&1; then
  gh release create "$TAG" --title "Data ${DAY:0:7}" \
    --notes "India ADS-B points and coverage, derived from adsb.lol globe history (ODbL 1.0). Attribution: adsb.lol contributors." \
    || { sleep 10; gh release view "$TAG" >/dev/null; }
fi
cp "data/points/date=$DAY/points.parquet" "points-$DAY.parquet"
cp "data/coverage/date=$DAY/coverage.parquet" "coverage-$DAY.parquet"
for i in 1 2 3 4 5; do
  gh release upload "$TAG" "points-$DAY.parquet" "coverage-$DAY.parquet" --clobber && exit 0
  sleep $((i * 20))
done
exit 1
