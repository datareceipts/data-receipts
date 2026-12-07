#!/usr/bin/env python3
"""Assemble 102-cloud-pricing/data-4vendor.json from the individual collectors.

This step was missing. refresh.sh assumed one collector produced the four-vendor
file; in fact Azure comes from cloudprice.py, GCP from gcpprice.py, AWS from the
Price List API, and Hetzner is transcribed from a page that has no API at all.
The file the site reads was being assembled by hand, which is why a monthly job
built on `cloudprice.py --all` produced a file with one vendor in it.

Hetzner is carried forward from the previous file rather than re-read, and the
result says so. Carrying a number forward silently is how a page ends up quoting
a price nobody has checked in a year.

  python3 assemble.py --azure /tmp/new-cloudprice.json --gcp /tmp/new-gcp.json \
                      --out 102-cloud-pricing/data-4vendor.json
"""
import argparse, datetime, json, pathlib, sys

ROOT = pathlib.Path(__file__).parent
CUR = ROOT / "102-cloud-pricing/data-4vendor.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--azure", required=True)
    ap.add_argument("--gcp", required=True)
    ap.add_argument("--aws-compute-usd", type=float,
                    help="AWS m6i.xlarge monthly; omit to carry forward")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    prev = json.loads(CUR.read_text())
    pv = prev["values"]
    out = {}

    az = json.load(open(a.azure))["values"]["azure"]
    out["azure"] = {
        "sku": az["vm_sku"], "region": pv["azure"]["region"],
        "compute_usd": round(az["vm_monthly_usd"], 2),
        "egress_usd_per_gb": next(
            (t["usd_per_gb"] for t in az["egress_tiers_usd_per_gb"]
             if t["usd_per_gb"] > 0), None),
        "egress_usd": round(az["egress_monthly_usd"], 2),
        "total_usd": round(az["vm_monthly_usd"] + az["egress_monthly_usd"], 2)}

    g = json.load(open(a.gcp))
    out["gcp"] = {"sku": pv["gcp"]["sku"], "region": g["region"],
                  "compute_usd": g["compute_usd"],
                  "egress_usd_per_gb": round(g["egress_usd"] / 500, 4),
                  "egress_usd": g["egress_usd"], "total_usd": g["total_usd"],
                  "note": pv["gcp"].get("note", "")}

    # AWS and Hetzner have no collector wired into this path yet. Carry them
    # forward, but record that they were carried rather than read, so the age
    # is visible instead of implied by the file's own retrieved date.
    carried = []
    for name in ("aws", "hetzner"):
        out[name] = dict(pv[name])
        if name == "aws" and a.aws_compute_usd:
            out[name]["compute_usd"] = a.aws_compute_usd
            out[name]["total_usd"] = round(a.aws_compute_usd
                                           + out[name]["egress_usd"], 2)
        else:
            out[name]["carried_from"] = prev.get("retrieved", "unknown")
            carried.append(name)

    res = dict(prev)
    res["values"] = out
    res["retrieved"] = datetime.date.today().isoformat()
    if carried:
        res["carried_forward"] = carried
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(f"  assembled {a.out}")
    for k, v in out.items():
        c = "  (carried)" if k in carried else ""
        print(f"    {k:10} ${v['total_usd']:>8,.2f}{c}")


if __name__ == "__main__":
    main()
