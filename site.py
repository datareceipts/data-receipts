#!/usr/bin/env python3
"""Generate the static pages under docs/ from the collected datasets.

Why a site at all, when the channel exists: YouTube's feed has to CHOOSE to
show a video, and for this channel it has declined 27 times. A page matching
"ec2 price history" does not need to be chosen -- it needs to match intent.
The collectors already produce the data; this turns them into pages that can
be found.

Pages are plain static HTML with inline SVG. No build step, no dependencies,
no JavaScript -- the whole thing has to survive being regenerated monthly by a
cron job with nobody watching.

  python3 site.py            # writes docs/
"""
import datetime, html, json, pathlib

ROOT = pathlib.Path(__file__).parent
DOCS = ROOT / "docs"
ACCENT, WARN = "#00E5A0", "#FF4D4D"

CSS = """
:root{--bg:#0B0D10;--fg:#E8EAED;--dim:#9AA1A9;--accent:#00E5A0;--warn:#FF4D4D;
      --rule:#20242A;--card:#12151A;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
 font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:860px;margin:0 auto;padding:0 20px}
header{padding-block:56px 32px;border-bottom:1px solid var(--rule)}
.mark{font-weight:700;font-size:13px;letter-spacing:.14em;text-transform:uppercase;
 color:var(--accent);margin:0 0 18px}
.mark a{color:inherit;border:0}
h1{font-size:clamp(28px,5vw,42px);line-height:1.15;margin:0 0 18px;letter-spacing:-.02em}
.lede{font-size:19px;color:var(--dim);margin:0;max-width:40em}
section{padding-block:42px;border-bottom:1px solid var(--rule)}
section:last-of-type{border-bottom:0}
h2{font-size:22px;margin:0 0 16px;letter-spacing:-.01em}
h3{font-size:16px;margin:28px 0 10px}
p{margin:0 0 16px;max-width:42em}
a{color:var(--accent);text-decoration:none;border-bottom:1px solid transparent}
a:hover{border-bottom-color:var(--accent)}
table{border-collapse:collapse;width:100%;margin:0 0 18px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:9px 12px;border-bottom:1px solid var(--rule);white-space:nowrap}
th:first-child,td:first-child{text-align:left}
th{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--dim);font-weight:600}
tr:last-child td{border-bottom:0}
td.up{color:var(--warn)} td.down{color:var(--accent)}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
figure{margin:0 0 22px}
figcaption{font-size:13px;color:var(--dim);margin-top:8px}
.note{background:var(--card);border-left:3px solid var(--accent);padding:14px 18px;
 margin:0 0 18px;font-size:15px}
.note strong{color:var(--fg)}
.caveat{border-left-color:var(--warn)}
ul{margin:0 0 16px;padding-left:20px;max-width:42em}
li{margin-bottom:8px}
footer{padding-block:36px 64px;color:var(--dim);font-size:14px}
code{font:13px/1.5 ui-monospace,Menlo,Consolas,monospace;background:var(--card);
 padding:2px 6px;border-radius:3px}
.updated{font-size:13px;color:var(--dim);margin:0 0 28px}
@media (max-width:560px){th,td{padding:8px 8px;font-size:14px}}
"""


def page(title, desc, body, canonical, extra_head=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{canonical}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="article">
<style>{CSS}</style>
{extra_head}
</head>
<body>
<div class="wrap">
<p class="mark"><a href="/data-receipts/">Data Receipts</a></p>
{body}
<footer>
<p>Every figure is pulled from a vendor's own pricing API by a script in
<a href="https://github.com/datareceipts/data-receipts">the repository</a>.
No estimates, no sponsored placements, no affiliate links.</p>
</footer>
</div>
</body>
</html>
"""


def svg_line(series, ymax, fmt, width=820, height=300, pad_l=62, pad_b=34, pad_t=14):
    """Inline SVG line chart. Zero baseline always: these series are mostly flat
    and an auto-zoomed axis would manufacture drama that is not in the data."""
    def day(lab):
        t = str(lab)
        if len(t) == 4:
            return int(t) * 365.25
        y, m, d = (t.split("-") + ["01", "01"])[:3]
        return int(y) * 365.25 + int(m) * 30.44 + int(d)

    x0, x1 = pad_l, width - 14
    y0, y1 = pad_t, height - pad_b
    days = [day(l) for l, _ in series[0]["points"]]
    d0, d1 = min(days), max(days)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'style="max-width:{width}px">']
    for i in range(5):
        gy = y1 - (y1 - y0) * i / 4
        val = ymax * i / 4
        out.append(f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" '
                   f'stroke="#20242A" stroke-width="1"/>')
        out.append(f'<text x="{x0-10}" y="{gy+4:.1f}" fill="#9AA1A9" font-size="12" '
                   f'text-anchor="end" font-family="system-ui">{fmt.format(val)}</text>')
    for s in series:
        col = s.get("color", ACCENT)
        pts = " ".join(
            f"{x0 + (x1-x0)*((day(l)-d0)/(d1-d0 or 1)):.1f},"
            f"{y1 - (y1-y0)*(v/ymax):.1f}" for l, v in s["points"])
        out.append(f'<polyline points="{pts}" fill="none" stroke="{col}" '
                   f'stroke-width="2.5" stroke-linejoin="round"/>')
        lx, lv = s["points"][-1]
        out.append(f'<circle cx="{x1:.1f}" cy="{y1-(y1-y0)*(lv/ymax):.1f}" r="4" fill="{col}"/>')
    for i in range(5):
        tx = d0 + (d1 - d0) * i / 4
        j = min(range(len(days)), key=lambda k: abs(days[k] - tx))
        lab = str(series[0]["points"][j][0])[:4]
        px = x0 + (x1 - x0) * ((days[j] - d0) / (d1 - d0 or 1))
        out.append(f'<text x="{px:.1f}" y="{height-10}" fill="#9AA1A9" font-size="12" '
                   f'text-anchor="middle" font-family="system-ui">{lab}</text>')
    out.append("</svg>")
    return "".join(out)


def price_history_page():
    d = json.load(open(ROOT / "117-price-history/data.json"))
    gens, eg = d["generations"], d["egress_usd_per_gb_history"]
    m4h = d["m4_usd_hr_history"]
    h = d["headline"]

    rows = "".join(
        f'<tr><td>{g["type"]}</td><td>{g["launched"]}</td>'
        f'<td>${g["usd_hr"]:.4f}</td><td>${g["usd_month"]:,.2f}</td>'
        f'<td class="{"up" if g["pct_vs_m4"] > 0 else ("down" if g["pct_vs_m4"] < 0 else "")}">'
        f'{g["pct_vs_m4"]:+.1f}%</td>'
        f'<td style="text-align:left;color:var(--dim)">{html.escape(g["processor"])}</td></tr>'
        for g in gens)

    eg_rows = "".join(f'<tr><td>{r["date"]}</td><td>${r["usd"]:.2f}</td></tr>' for r in eg)

    gen_chart = svg_line(
        [{"points": [[str(g["launched"]), g["usd_month"]] for g in gens], "color": WARN}],
        200, "${:,.0f}")
    eg_chart = svg_line(
        [{"points": [[r["date"], r["usd"]] for r in eg], "color": ACCENT}],
        0.12, "${:,.2f}")
    m4_chart = svg_line(
        [{"points": [[r["date"], round(r["usd"] * 730, 2)] for r in m4h], "color": ACCENT}],
        200, "${:,.0f}")

    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "Dataset",
        "name": "AWS EC2 and data-transfer price history, 2015-2026",
        "description": ("Published AWS price-list versions assembled into a time "
                        "series: EC2 on-demand rates by instance generation at a "
                        "fixed 4 vCPU / 16 GiB spec, and internet egress per GB."),
        "creator": {"@type": "Organization", "name": "Data Receipts"},
        "license": "https://opendatacommons.org/licenses/by/1-0/",
        "isAccessibleForFree": True,
        "dateModified": d["retrieved"],
        "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json",
                          "contentUrl": "https://github.com/datareceipts/data-receipts/"
                                        "blob/main/117-price-history/data.json"}],
    })

    body = f"""
<header>
<h1>AWS price history: the newest server costs more than the 2015 one</h1>
<p class="lede">Eleven years of Amazon's own published price list, at a fixed
spec. Compute did not get cheaper, and egress has not moved at all.</p>
</header>

<section>
<p class="updated">Updated {d["retrieved"]} · {d["sources"]["ec2"].split("(")[-1].rstrip(")")}
of the EC2 list, {d["sources"]["datatransfer"].split("(")[-1].rstrip(")")} of the
data-transfer list</p>

<h2>Same spec, every generation</h2>
<p>4 vCPU, 16 GiB, Linux, shared tenancy, on-demand, us-east-1. The specification
is verified from the vCPU and Memory columns of the price list rather than
assumed from the instance name — all five rows below are the identical machine
size.</p>
<figure>{gen_chart}
<figcaption>Monthly on-demand cost by generation launch year. Zero baseline.</figcaption></figure>
<div class="scroll"><table>
<thead><tr><th>Instance</th><th>Launched</th><th>$/hour</th><th>$/month</th>
<th>vs m4</th><th style="text-align:left">Processor</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p>The newest general-purpose instance costs <strong>{h["newest_vs_oldest_pct"]:+.1f}%</strong>
more than the one from 2015, and <strong>{h["newest_vs_cheapest_pct"]:+.1f}%</strong>
more than the cheapest rung.</p>

<div class="note caveat"><strong>The counterargument, which is a good one.</strong>
Newer silicon does more work per core — Granite Rapids beats Haswell
comfortably. This measures price per vCPU-hour, not price per unit of work, and
the second number almost certainly did fall. What the table shows is that the
sticker price of “a 4 vCPU / 16 GiB box” does not drift downward over time,
which is what a lot of capacity planning quietly assumes.</div>
</section>

<section>
<h2>AWS does not cut the price of a server you already rent</h2>
<p>m4.xlarge has cost exactly ${gens[0]["usd_hr"]:.2f}/hour at every published
version checked. Amazon does not reduce the price of an instance type that
already exists; it launches a new generation at a new price and leaves yours
alone. A price cut only reaches you if you perform a migration.</p>
<figure>{m4_chart}
<figcaption>m4.xlarge, {len(m4h)} published versions. No change at any of them.</figcaption></figure>
</section>

<section>
<h2>Egress has been ${eg[-1]["usd"]:.2f}/GB since {eg[0]["date"][:4]}</h2>
<p>The first paid tier of internet data transfer out of us-east-1, at every one
of the {len(eg)} published versions below. Not one cent of movement in
{int(eg[-1]["date"][:4]) - int(eg[0]["date"][:4])} years, while the hardware
underneath went through four generations.</p>
<figure>{eg_chart}
<figcaption>AWS internet egress, first paid tier, us-east-1.</figcaption></figure>
<details><summary style="cursor:pointer;color:var(--dim);margin-bottom:14px">
Every reading</summary>
<div class="scroll"><table><thead><tr><th>Price-list date</th><th>$/GB</th></tr></thead>
<tbody>{eg_rows}</tbody></table></div></details>
<p>Accelerated (Global Accelerator) meters are excluded — a different product at
a flat $0.04, and including them would show a price cut that did not happen.</p>
</section>

<section>
<h2>Method</h2>
<ul>
<li>AWS publishes dated snapshots of its price lists: 125 versions of the EC2
list back to December 2015, 60 of the data-transfer list.</li>
<li>One region's EC2 file is 290 MB and the all-region file is 8.8 GB, so each
version is streamed and filtered in flight rather than stored.</li>
<li>Rows are parsed as CSV, not grepped. A grep for <code>OnDemand</code> on
this file returns Reserved rows — that mistake produced a wrong first pass.</li>
<li>Both extractors are validated against independently known values before
anything is charted: m6i.xlarge reproduces $0.192/hr, egress reproduces $0.09/GB.</li>
<li>History starts in 2018 because per-region files do not exist in earlier
versions.</li>
</ul>
<p>Collector: <a href="https://github.com/datareceipts/data-receipts/blob/main/pricehistory.py">pricehistory.py</a>
 · Data: <a href="https://github.com/datareceipts/data-receipts/blob/main/117-price-history/data.json">data.json</a></p>
</section>
"""
    return page(
        "AWS EC2 price history 2015-2026: the newest server costs more",
        "Eleven years of AWS's published price list at a fixed 4 vCPU / 16 GiB "
        "spec. m8i.xlarge costs 5.8% more than m4.xlarge did in 2015, and "
        "egress has been $0.09/GB since 2018. Full data and collector.",
        body, "https://datareceipts.github.io/data-receipts/aws-price-history/",
        f'<script type="application/ld+json">{jsonld}</script>')


def compare_page():
    d = json.load(open(ROOT / "102-cloud-pricing/data-4vendor.json"))
    w, v = d["workload"], d["values"]
    order = sorted(v, key=lambda k: v[k]["total_usd"])
    cheap, dear = v[order[0]], v[order[-1]]

    rows = "".join(
        f'<tr><td>{k.upper() if k in ("aws","gcp") else k.title()}</td>'
        f'<td style="text-align:left;color:var(--dim)">{html.escape(v[k]["sku"])}</td>'
        f'<td>${v[k]["compute_usd"]:,.2f}</td><td>${v[k]["egress_usd"]:,.2f}</td>'
        f'<td><strong>${v[k]["total_usd"]:,.2f}</strong></td></tr>' for k in order)

    bars = []
    top = dear["total_usd"] * 1.1
    for i, k in enumerate(order):
        t = v[k]["total_usd"]
        wpc = t / top * 100
        col = ACCENT if k == order[0] else (WARN if k == order[-1] else "#6C7480")
        bars.append(
            f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:10px">'
            f'<div style="width:72px;font-size:14px;color:var(--dim)">'
            f'{k.upper() if k in ("aws","gcp") else k.title()}</div>'
            f'<div style="flex:1;background:#12151A;border-radius:3px;overflow:hidden">'
            f'<div style="width:{wpc:.1f}%;height:26px;background:{col};border-radius:3px"></div>'
            f'</div><div style="width:84px;text-align:right;font-variant-numeric:tabular-nums">'
            f'${t:,.2f}</div></div>')

    notes = "".join(f"<li>{html.escape(n)}</li>" for n in d["methodology_notes"])

    body = f"""
<header>
<h1>AWS vs Azure vs GCP vs Hetzner: the same server, priced</h1>
<p class="lede">One fixed workload — {w["vcpu"]} vCPU, {w["ram_gb"]} GB RAM,
{w["egress_gb_month"]} GB of egress, {w["hours"]} hours — priced from each
vendor's own API on the same day.</p>
</header>

<section>
<p class="updated">Updated {d["retrieved"]} · list prices, on-demand, no
commitments or discounts applied</p>
{''.join(bars)}
<div class="scroll"><table>
<thead><tr><th>Vendor</th><th style="text-align:left">Instance</th><th>Compute</th><th>Egress</th>
<th>Total / month</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p>{order[-1].upper()} costs <strong>{dear["total_usd"]/cheap["total_usd"]:.1f}x</strong>
what {order[0].title()} does for the same specification —
<strong>${(dear["total_usd"]-cheap["total_usd"])*12:,.0f} a year</strong> on a
single machine.</p>
</section>

<section>
<h2>The gap is bandwidth, not compute</h2>
<p>Compute is within ${max(v[k]["compute_usd"] for k in ("aws","azure","gcp")) - min(v[k]["compute_usd"] for k in ("aws","azure","gcp")):,.2f}
across all three hyperscalers. Egress ranges from ${min(v[k]["egress_usd"] for k in ("aws","azure","gcp")):,.2f}
to ${max(v[k]["egress_usd"] for k in ("aws","azure","gcp")):,.2f} for the same
{w["egress_gb_month"]} GB. The thing everyone compares is nearly identical; the
thing nobody checks is where the difference lives.</p>
<div class="note caveat"><strong>Read this before quoting the GCP number.</strong>
Google applies sustained-use discounts automatically for full-month usage and
the catalog publishes on-demand rates only, so a steady workload never pays the
${v["gcp"]["total_usd"]:,.2f} shown. Treat it as a ceiling. The AWS and Azure
egress figures are also normalised to 100 GB free and the GCP catalog encodes no
comparable allowance, so the three are not normalised identically.</div>
</section>

<section>
<h2>Every caveat</h2>
<ul>{notes}</ul>
<p>Collectors:
<a href="https://github.com/datareceipts/data-receipts/blob/main/cloudprice.py">cloudprice.py</a>,
<a href="https://github.com/datareceipts/data-receipts/blob/main/gcpprice.py">gcpprice.py</a>
 · Data:
<a href="https://github.com/datareceipts/data-receipts/blob/main/102-cloud-pricing/data-4vendor.json">data-4vendor.json</a></p>
<p>See also: <a href="../aws-price-history/">eleven years of AWS price history</a>
— the same spec priced at every published version since 2015.</p>
</section>
"""
    return page(
        "AWS vs Azure vs GCP vs Hetzner pricing: same server compared",
        f"The same {w['vcpu']} vCPU / {w['ram_gb']} GB server with "
        f"{w['egress_gb_month']} GB egress, priced from each vendor's own API: "
        f"Hetzner ${v['hetzner']['total_usd']:,.2f}, Azure "
        f"${v['azure']['total_usd']:,.2f}, AWS ${v['aws']['total_usd']:,.2f}, "
        f"GCP ${v['gcp']['total_usd']:,.2f} a month.",
        body, "https://datareceipts.github.io/data-receipts/cloud-pricing/")


def main():
    for name, fn in (("aws-price-history", price_history_page),
                     ("cloud-pricing", compare_page)):
        out = DOCS / name
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(fn())
        print(f"  wrote docs/{name}/index.html "
              f"({len((out/'index.html').read_text()):,} bytes)")


if __name__ == "__main__":
    main()
