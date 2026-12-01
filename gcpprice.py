#!/usr/bin/env python3
"""Google Cloud pricing from the Cloud Billing Catalog API.

Why this exists: every cloud comparison on this channel so far has been AWS vs
Azure vs a cheap host, with the third hyperscaler silently absent, because the
catalog API needs a key and we did not have one. It is public data behind a free
key, not a paid feed.

Two things about GCP's model that the comparison has to respect:

  1. **It does not price whole instances.** An n2-standard-4 is not a SKU; it is
     4 x "N2 Instance Core" plus 16 x "N2 Instance Ram". Any figure here is a
     sum we computed, not a number Google publishes, and it is labelled that way.
  2. **Egress is tiered and regional.** The rate depends on destination and on
     how much you have already sent. We read the tiers rather than taking the
     first one, which is the same mistake that made Azure's egress look 9x too
     cheap the first time (the cheapest bandwidth meter there is Inter-AZ).

The SKU list is ~34,000 entries over many pages and takes minutes to walk, so it
is cached to disk. Pass --refresh to re-fetch.

  export GCP_API_KEY=...        # never commit the key; see README
  python3 gcpprice.py --region us-east1
  python3 gcpprice.py --refresh
"""
import argparse, json, os, pathlib, sys, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).parent
CACHE = ROOT / ".cache" / "gcp-skus-compute.json"
COMPUTE_SERVICE = "6F81-5844-456A"          # "Compute Engine"
API = "https://cloudbilling.googleapis.com/v1"


def key():
    k = os.environ.get("GCP_API_KEY")
    if not k:
        sys.exit("GCP_API_KEY not set.\n"
                 "  export GCP_API_KEY=\"$(cat ~/youtube-os/pipeline/secrets/gcp_api_key)\"")
    return k


def fetch_skus(k, service=COMPUTE_SERVICE):
    out, tok = [], ""
    while True:
        u = (f"{API}/services/{service}/skus?pageSize=5000&currencyCode=USD"
             f"&key={k}" + (f"&pageToken={tok}" if tok else ""))
        try:
            with urllib.request.urlopen(u, timeout=90) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            # Never let the key reach a log or a traceback.
            sys.exit(f"Cloud Billing API HTTP {e.code}: "
                     f"{e.read().decode()[:200].replace(k, '<key>')}")
        out += d.get("skus", [])
        tok = d.get("nextPageToken")
        print(f"  …{len(out)} SKUs", end="\r", file=sys.stderr)
        if not tok:
            break
    print(f"  fetched {len(out)} SKUs       ", file=sys.stderr)
    return out


def load(refresh=False):
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text())
    skus = fetch_skus(key())
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(skus))
    return skus


def tiers(sku):
    pe = sku["pricingInfo"][0]["pricingExpression"]
    return pe["usageUnit"], [
        (float(t.get("startUsageAmount", 0)),
         int(t["unitPrice"].get("units", 0)) + t["unitPrice"].get("nanos", 0) / 1e9)
        for t in pe["tieredRates"]]


def pick(skus, region, description=None, group=None):
    """On-demand SKUs for one region. Commitments and spot are excluded here
    rather than filtered later -- a committed-use rate quietly entering an
    on-demand comparison is the same class of error as mixing H100 variants."""
    hits = []
    for s in skus:
        if region not in s.get("serviceRegions", []):
            continue
        c = s.get("category", {})
        if c.get("usageType") != "OnDemand":
            continue
        d = s.get("description", "")
        if any(w in d for w in ("Commitment", "Spot", "Preemptible", "Sole Tenancy",
                                "Custom", "Reserved")):
            continue
        if description and d != description:
            continue
        if group and c.get("resourceGroup") != group:
            continue
        hits.append(s)
    return hits


def tiered_cost(tier_list, qty):
    """Walk the tiers. Taking tier[0] and multiplying is how you get a figure
    that is wrong by an order of magnitude on any metered resource."""
    total, remaining = 0.0, qty
    bands = sorted(tier_list)
    for i, (start, rate) in enumerate(bands):
        nxt = bands[i + 1][0] if i + 1 < len(bands) else float("inf")
        used = max(0.0, min(qty, nxt) - start)
        if used <= 0:
            continue
        total += used * rate
        remaining -= used
    return round(total, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="us-east1")
    ap.add_argument("--vcpu", type=int, default=4)
    ap.add_argument("--ram-gb", type=int, default=16)
    ap.add_argument("--hours", type=int, default=730)
    ap.add_argument("--egress-gb", type=int, default=500)
    ap.add_argument("--egress-dest", default="Americas",
                    help="destination region for egress pricing; the default "
                         "matches a US workload serving US users")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--json", help="write the result here")
    a = ap.parse_args()

    skus = load(a.refresh)
    core = pick(skus, a.region, description="N2 Instance Core running in Americas")
    ram = pick(skus, a.region, description="N2 Instance Ram running in Americas")
    egr = pick(skus, a.region, group="PremiumInternetEgress")
    if not (core and ram):
        sys.exit(f"no N2 on-demand core/ram SKU in {a.region} — "
                 f"check the region name against serviceRegions")

    cu, ct = tiers(core[0])
    ru, rt = tiers(ram[0])
    core_cost = ct[0][1] * a.vcpu * a.hours
    ram_cost = rt[0][1] * a.ram_gb * a.hours

    # Egress: fifteen destination SKUs share this group, from $59.88 to $115.00
    # for the same 500 GB. Report all of them, then select by NAMED DESTINATION.
    #
    # Selecting the cheapest would be wrong twice over. The catalog still
    # carries a deprecated "Americas to APAC" SKU priced at zero, superseded by
    # "Apac(Excluding Korea and Indonesia)" -- so "cheapest" returned $0.00
    # egress and a total that was nonsense. That is the same failure as the
    # Azure Inter-AZ meter, which is ~9x too low and is not internet egress at
    # all. A zero internet-egress rate is a dead SKU, not a bargain.
    eg = []
    for sku in egr:
        u, t = tiers(sku)
        cost = tiered_cost(t, a.egress_gb)
        eg.append({"description": sku["description"], "unit": u,
                   "tiers": t, f"cost_{a.egress_gb}gb": cost,
                   "suspect_zero_rate": cost == 0})
    eg.sort(key=lambda x: x[f"cost_{a.egress_gb}gb"])

    # A US workload serving US users. This is the row that lines up with the
    # AWS and Azure figures the other collectors produce.
    want = a.egress_dest.lower()
    chosen = next((e for e in eg
                   if e["description"].lower().endswith("to " + want)
                   and not e["suspect_zero_rate"]), None)
    if chosen is None:
        sys.exit(f"no non-zero egress SKU for destination {a.egress_dest!r}.\n"
                 "  available: " + "\n             ".join(
                     e["description"].split(" to ")[-1] for e in eg))

    res = {
        "vendor": "GCP",
        "region": a.region,
        "machine": f"n2-standard-{a.vcpu} equivalent (computed, not a published SKU)",
        "workload": {"vcpu": a.vcpu, "ram_gb": a.ram_gb, "hours": a.hours,
                     "egress_gb": a.egress_gb},
        "core_usd_per_hour": ct[0][1],
        "ram_usd_per_gb_hour": rt[0][1],
        "compute_usd": round(core_cost + ram_cost, 2),
        "egress_options": eg,
        "egress_usd": chosen[f"cost_{a.egress_gb}gb"],
        "egress_basis": chosen["description"],
        "total_usd": round(core_cost + ram_cost + chosen[f"cost_{a.egress_gb}gb"], 2),
        "source": f"{API}/services/{COMPUTE_SERVICE}/skus (Cloud Billing Catalog API)",
        "caveats": [
            "GCP prices vCPU and RAM as separate SKUs; the instance total here is "
            "summed by this script, not published by Google as one figure.",
            "On-demand only. Committed-use and spot SKUs are excluded by filter, "
            "not adjusted for.",
            "Sustained-use discounts are NOT applied. GCP applies them "
            "automatically on real bills, so this on-demand total is an upper "
            "bound and the comparison says so.",
            "No free egress allowance is applied. The AWS and Azure figures in "
            "data/102-cloud-pricing.json are normalised to 100 GB free; the "
            "catalog does not encode a comparable GCP allowance, so this "
            "egress figure is NOT normalised the same way and the comparison "
            "must say so rather than placing the three side by side as equals.",
        ],
    }

    print(json.dumps(res, indent=1))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(res, indent=1))
        print(f"\n  wrote {a.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
