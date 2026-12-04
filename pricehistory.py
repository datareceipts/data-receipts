#!/usr/bin/env python3
"""AWS price history: what a thing cost, every version AWS ever published.

AWS keeps dated snapshots of its price lists going back to December 2015 -- 125
versions of the EC2 list, 60 of the data-transfer list. They are public and, as
far as I can tell, nobody has ever charted them. That is the whole premise: not
"what does this cost today" (which every vendor page answers) but "what has this
cost for the last decade", which no vendor wants assembled.

Scale forces the design. One region's EC2 list is ~290 MB and the all-region
file is 8.8 GB, so nothing is stored: each version is streamed and filtered in
flight, and only the extracted rows are kept. Extraction is cached per version
because a published version never changes.

Rows are parsed with csv, not grep. A grep chain for 'OnDemand' on this file
happily returns Reserved rows, because the token appears in other columns -- the
same class of mistake as the Azure Inter-AZ meter and the dead GCP APAC SKU.

  python3 pricehistory.py ec2 --instance m4.xlarge
  python3 pricehistory.py egress
"""
import argparse, csv, io, json, pathlib, sys, urllib.request

BASE = "https://pricing.us-east-1.amazonaws.com"
CACHE = pathlib.Path(__file__).parent / ".cache"


def versions(offer):
    u = f"{BASE}/offers/v1.0/aws/{offer}/index.json"
    with urllib.request.urlopen(u, timeout=90) as r:
        d = json.load(r)
    return {k: v for k, v in d["versions"].items()}


def stream_rows(url):
    """Yield dict rows. The CSV carries a preamble before the real header."""
    req = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=600) as r:
        raw = io.TextIOWrapper(r, encoding="utf-8", errors="replace")
        header = None
        for line in raw:
            if header is None:
                # the header row is the one that names SKU first
                if line.startswith('"SKU"'):
                    header = next(csv.reader([line]))
                continue
            try:
                vals = next(csv.reader([line]))
            except Exception:
                continue
            if len(vals) == len(header):
                yield dict(zip(header, vals))


def ec2_ondemand(url, instance):
    """The plain Linux shared-tenancy on-demand hourly rate."""
    for row in stream_rows(url):
        if (row.get("TermType") == "OnDemand"
                and row.get("Instance Type") == instance
                and row.get("Tenancy") == "Shared"
                and row.get("Operating System") == "Linux"
                and row.get("Pre Installed S/W", "") in ("", "NA")
                and row.get("License Model", "") in ("", "No License required")
                and row.get("CapacityStatus", "") == "Used"
                and row.get("Unit") == "Hrs"):
            try:
                return float(row["PricePerUnit"])
            except (KeyError, ValueError):
                continue
    return None


def egress_rate(url, region="US East (N. Virginia)"):
    """First paid tier of internet data transfer OUT, USD/GB.

    Not the cheapest meter in the file. 'AWS Outbound' covers intra-AWS and
    CloudFront paths that are not what anyone means by egress.
    """
    best = None
    for row in stream_rows(url):
        if row.get("TermType") != "OnDemand":
            continue
        if row.get("From Location") != region:
            continue
        # To LOCATION is "External", not To Location Type -- that column says
        # "AWS Region" here and filtering on it returns nothing at all.
        if row.get("To Location") != "External":
            continue
        if row.get("Transfer Type") != "AWS Outbound":
            continue
        # Exclude the accelerated (Global Accelerator) meters, which are a
        # different product at a flat $0.04 and are not what a bill calls egress.
        if row.get("usageType") != "DataTransfer-Out-Bytes":
            continue
        if row.get("Unit") not in ("GB", "GB-Mo"):
            continue
        try:
            price = float(row["PricePerUnit"])
            start = float(row.get("StartingRange") or 0)
        except ValueError:
            continue
        if price <= 0:
            continue          # the free tier, not a rate
        if best is None or start < best[0]:
            best = (start, price)
    return best[1] if best else None


def run(offer, path_tmpl, extract, label, every):
    vs = versions(offer)
    keys = sorted(vs)
    keys = keys[::every] + ([keys[-1]] if keys[::every][-1] != keys[-1] else [])
    cache = CACHE / f"pricehist-{label}.json"
    done = json.loads(cache.read_text()) if cache.exists() else {}
    out = []
    for i, k in enumerate(keys, 1):
        begin = vs[k]["versionEffectiveBeginDate"][:10]
        if k in done:
            out.append((begin, done[k]))
            continue
        url = BASE + path_tmpl.format(version=k)
        print(f"  [{i}/{len(keys)}] {begin} …", end=" ", flush=True, file=sys.stderr)
        try:
            val = extract(url)
        except Exception as e:
            print(f"failed ({str(e)[:60]})", file=sys.stderr)
            continue
        print(val, file=sys.stderr)
        done[k] = val
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(done))
        out.append((begin, val))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["ec2", "egress"])
    ap.add_argument("--instance", default="m4.xlarge")
    ap.add_argument("--every", type=int, default=4, help="sample every Nth version")
    ap.add_argument("--json")
    a = ap.parse_args()

    if a.what == "ec2":
        series = run("AmazonEC2",
                     "/offers/v1.0/aws/AmazonEC2/{version}/us-east-1/index.csv",
                     lambda u: ec2_ondemand(u, a.instance),
                     f"ec2-{a.instance}", a.every)
    else:
        series = run("AWSDataTransfer",
                     "/offers/v1.0/aws/AWSDataTransfer/{version}/index.csv",
                     egress_rate, "egress", a.every)

    series = [(d, v) for d, v in series if v is not None]
    print(json.dumps({"series": series}, indent=1))
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps({"series": series}, indent=1))


if __name__ == "__main__":
    main()
