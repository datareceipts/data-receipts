#!/bin/bash
# Monthly refresh. Re-reads the vendor APIs, regenerates the site, publishes
# only if the new numbers survive a sanity check.
#
# The guard is the point. This repo has already shipped two price bugs of the
# same shape: Azure's Inter-AZ meter (~9x too low, not internet egress at all)
# and a deprecated GCP "Americas to APAC" egress SKU still priced at zero.
# Both looked like ordinary numbers. An unattended job that publishes whatever
# the API returned would put "$0.00" on a public page whose whole claim is that
# its numbers are real -- worse than a stale page, because a stale page is
# merely old and a wrong page is a lie with a date on it.
#
# So: a value that is zero, or that moved more than MAX_MOVE since the last
# published run, stops the refresh. Stale beats wrong.
set -uo pipefail
cd "$(dirname "$0")"
# --dry-run exercises the whole chain but never commits or pushes. An
# unattended job that has never been run once is a job that fails on its first
# real firing, in the background, with nobody reading the log.
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
MAX_MOVE=0.35
LOG="$HOME/youtube-os/logs/refresh-$(date +%Y%m).log"
mkdir -p "$(dirname "$LOG")"
exec > >(tee -a "$LOG") 2>&1
echo "=== refresh $(date '+%F %T') ==="

export GCP_API_KEY="$(cat "$HOME/youtube-os/pipeline/secrets/gcp_api_key" 2>/dev/null)"

cp 102-cloud-pricing/data-4vendor.json /tmp/prev-4vendor.json 2>/dev/null

echo "-- collectors"
python3 cloudprice.py --all --out /tmp/new-cloudprice.json || { echo "FAIL: cloudprice"; exit 1; }
python3 gcpprice.py --json /tmp/new-gcp.json >/dev/null || { echo "FAIL: gcpprice"; exit 1; }

echo "-- assemble"
python3 assemble.py --azure /tmp/new-cloudprice.json --gcp /tmp/new-gcp.json \
  --out /tmp/assembled.json || { echo "FAIL: assemble"; exit 1; }

echo "-- sanity check"
python3 - "$MAX_MOVE" <<'PY' || { echo "ABORT: refusing to publish; previous numbers left in place"; exit 1; }
import json, sys
maxmove = float(sys.argv[1])
prev = json.load(open("/tmp/prev-4vendor.json"))["values"]

new = json.load(open("/tmp/assembled.json"))["values"]

FIELDS = ("total_usd", "compute_usd", "egress_usd")
bad = []
for name, row in new.items():
    if not isinstance(row, dict):
        continue
    old = prev.get(name)
    if not isinstance(old, dict):
        bad.append(f"{name}: no previous reading to compare against")
        continue
    for f in FIELDS:
        if f not in row:
            bad.append(f"{name}.{f} missing from this run")
            continue
        v, o = row[f], old.get(f)
        # Zero is only wrong if it USED to be something. Hetzner's egress is a
        # real 0.00 -- 500 GB sits inside its included allowance -- and a rule
        # that says "zero is an error" would reject a correct number every
        # month. A value that WAS 59.88 and is now 0.00 is the dead-SKU bug.
        if v == 0 and o:
            bad.append(f"{name}.{f}: {o} -> 0.00 (was non-zero; dead SKU?)")
        elif v is None:
            bad.append(f"{name}.{f} is null")
        elif o and abs(v - o) / o > maxmove:
            bad.append(f"{name}.{f} moved {(v-o)/o:+.0%} ({o} -> {v}), "
                       f"over the {maxmove:.0%} guard")
missing = set(prev) - set(new)
if missing:
    bad.append("vendor(s) absent from this run: " + ", ".join(sorted(missing)))

if bad:
    print("  SANITY CHECK FAILED:")
    for b in bad:
        print("   ", b)
    print("  A real price move this large is a story worth writing by hand,")
    print("  not something to publish unattended. Check the collector first.")
    sys.exit(1)
print(f"  ok -- {len(new)} vendors, {len(FIELDS)*len(new)} values within guard")
PY

cp /tmp/assembled.json 102-cloud-pricing/data-4vendor.json

echo "-- staleness of hand-read datasets"
python3 - <<'PY'
import datetime, json, pathlib
# These come from vendor pricing pages, which publish no API. Nothing here can
# refresh itself; the job of this block is to say so out loud rather than let a
# page quietly age while the automated ones stay current.
SRC = {"103-egress/data.json": "retrieved",
       "106-llm-pricing/prices.json": "retrieved",
       "109-gpu-pricing/compare.json": "retrieved",
       "111-storage-tiers/costs.json": "generated",
       "112-monitoring-cost/vendors.json": "read_on"}
today = datetime.date.today()
stale = []
for f, key in SRC.items():
    p = pathlib.Path(f)
    if not p.exists():
        continue
    raw = (json.load(open(p)).get(key) or "")[:10]
    try:
        age = (today - datetime.date.fromisoformat(raw)).days
    except ValueError:
        print(f"  {f}: no readable {key} date"); continue
    mark = "  STALE" if age > 90 else ""
    print(f"  {f.split('/')[0]:24} {raw}  {age:4}d{mark}")
    if age > 90:
        stale.append(f.split("/")[0])
if stale:
    print("  -> re-read the vendor pages for: " + ", ".join(stale))
PY

echo "-- regenerate"
python3 site.py || { echo "FAIL: site.py"; exit 1; }

if [ "$DRY" = "1" ]; then
  echo "-- dry run: would publish the following, but will not"
  git status --porcelain | sed 's/^/     /'
  git checkout -- docs 102-cloud-pricing/data-4vendor.json 2>/dev/null
  echo "-- dry run complete"; exit 0
fi

if [ -z "$(git status --porcelain)" ]; then
  echo "-- no change; nothing to publish"; exit 0
fi

echo "-- publish"
git add -A
git commit -q -m "data: monthly refresh $(date +%Y-%m)

Automated. Vendor APIs re-read, site regenerated, sanity check passed."
T=$(sed -n 's/^export GITHUB_TOKEN=//p' "$HOME/.zshenv" | tr -d '"'"'"' ')
git -c credential.helper= push "https://x-access-token:$T@github.com/datareceipts/data-receipts.git" main 2>&1 \
  | sed -E 's/(github_pat_|ghp_|gho_)[A-Za-z0-9_]+/<redacted>/g; s#x-access-token:[^@]*@#<redacted>@#g'
echo "-- done $(date '+%F %T')"
