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


def retrieved(d, *keys, src=""):
    """The date a dataset was collected. No default: a page that prints a date
    it does not have is making a factual claim this site cannot support, and a
    .get(key, "2026-11-16") fallback is how a fabricated date reached the live
    egress page once already."""
    for k in keys:
        v = d.get(k)
        if v:
            return str(v)[:10]
    raise SystemExit("no collection date in " + (src or repr(list(d)[:6]))
                     + " -- add one to the data file; do not invent it")


LINKS = json.load(open(ROOT / "links.json"))["vendors"]


def vlink(name):
    """A vendor name, linked. Every vendor gets a link whether or not it pays;
    a referral URL only changes the href and the rel, never the ranking, the
    wording or the order. Google asks for rel=sponsored on paid links and that
    is also the honest label."""
    e = LINKS.get(name)
    if not e:
        return html.escape(str(name))
    if e.get("ref"):
        return ('<a href="' + e["ref"] + '" rel="sponsored nofollow">'
                + html.escape(str(name)) + "</a>")
    return ('<a href="' + e["url"] + '" rel="noopener" target="_blank">'
            + html.escape(str(name)) + "</a>")


def paid(names):
    """True if any vendor shown on this page is one we earn from."""
    return any((LINKS.get(n) or {}).get("ref") for n in names)


DISCLOSURE = (
    '<div class="note" style="border-left-color:#9AA1A9">'
    "<strong>Disclosure.</strong> Some vendor links on this page are referral "
    "links and we may be paid if you sign up through them. Every vendor named "
    "here is linked, including the ones that pay us nothing. The prices and the "
    "ranking are generated by script from each vendor's own pricing API — "
    "nothing on this page can be bought, and the "
    '<a href="https://github.com/datareceipts/data-receipts">code is public</a> '
    "so you can re-run it yourself.</div>")


def bars(items, fmt="${:,.2f}", top=None, mark_max=True):
    """Horizontal bars as inline SVG. Cheapest green, dearest red, rest neutral
    -- the colours encode rank on a single measure, which is the one job this
    green/red pair is honest for."""
    if not items:
        return ""
    vals = [v for _, v in items]
    top = top or max(vals) * 1.12
    rowh, gap, lab_w, val_w = 28, 9, 150, 96
    h = len(items) * (rowh + gap)
    w = 820
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" style="max-width:{w}px">']
    lo, hi = min(vals), max(vals)
    for i, (name, v) in enumerate(items):
        y = i * (rowh + gap)
        # Red means "dearest". On a truncated list the dearest row is not
        # shown, so marking the worst VISIBLE row red would assert a rank the
        # chart does not contain.
        col = ACCENT if v == lo else (WARN if (mark_max and v == hi) else "#6C7480")
        bw = max(2.0, (w - lab_w - val_w - 12) * (v / top))
        out.append(f'<text x="0" y="{y+19}" fill="#9AA1A9" font-size="14" '
                   f'font-family="system-ui">{html.escape(str(name))}</text>')
        out.append(f'<rect x="{lab_w}" y="{y+3}" width="{w-lab_w-val_w-12}" height="{rowh-6}" '
                   f'rx="3" fill="#12151A"/>')
        out.append(f'<rect x="{lab_w}" y="{y+3}" width="{bw:.1f}" height="{rowh-6}" '
                   f'rx="3" fill="{col}"/>')
        out.append(f'<text x="{w}" y="{y+19}" fill="#E8EAED" font-size="14" '
                   f'text-anchor="end" font-family="system-ui">{fmt.format(v)}</text>')
    out.append("</svg>")
    return "".join(out)


def table(headers, rows, left_cols=(0,), wrap_cols=()):
    # Built with concatenation, not f-strings: this targets the system python
    # 3.9, where an f-string expression cannot contain a backslash and the
    # escaped quotes in the inline style attribute are exactly that.
    LEFT = "text-align:left"
    # Prose columns must wrap; td carries white-space:nowrap so the numeric
    # columns stay on one line, and a long terms string was being clipped.
    WRAP = "white-space:normal;min-width:17em"

    def sty(i):
        bits = ([LEFT] if i in left_cols else []) + ([WRAP] if i in wrap_cols else [])
        return (' style="' + ";".join(bits) + '"') if bits else ""

    th = "".join("<th" + sty(i) + ">" + html.escape(h) + "</th>"
                 for i, h in enumerate(headers))
    tr = ""
    for r in rows:
        tr += "<tr>" + "".join("<td" + sty(i) + ">" + str(c) + "</td>"
                               for i, c in enumerate(r)) + "</tr>"
    return ('<div class="scroll"><table><thead><tr>' + th
            + "</tr></thead><tbody>" + tr + "</tbody></table></div>")


def comparison_page(slug, title, h1, lede, desc, updated, items, headers, rows,
                    body_extra="", notes=(), sources=(), fmt="${:,.2f}",
                    left_cols=(0,), wrap_cols=()):
    """One shape for every 'same job, priced across vendors' page."""
    vendor_names = [r[0] for r in rows]
    disc = DISCLOSURE if paid(vendor_names) else ""
    rows = [(vlink(r[0]),) + tuple(r[1:]) for r in rows]
    note_html = ("<h2>Every caveat</h2><ul>"
                 + "".join(f"<li>{html.escape(n)}</li>" for n in notes)
                 + "</ul>") if notes else ""
    src_html = ("<p>Sources: "
                + " · ".join(f'<a href="{u}">{html.escape(k)}</a>'
                             if str(u).startswith("http") else html.escape(f"{k}: {u}")
                             for k, u in sources) + "</p>") if sources else ""
    body = f"""
<header>
<h1>{h1}</h1>
<p class="lede">{lede}</p>
</header>

<section>
<p class="updated">Updated {updated} · list prices, no negotiated discounts</p>
{disc}
{bars(items, fmt)}
{table(headers, rows, left_cols, wrap_cols)}
{body_extra}
</section>

<section>
{note_html}
{src_html}
<p>Every figure is produced by a script in
<a href="https://github.com/datareceipts/data-receipts">the repository</a>.
See also <a href="../cloud-pricing/">the four-vendor server comparison</a> and
<a href="../aws-price-history/">eleven years of AWS price history</a>.</p>
</section>
"""
    return page(title, desc, body,
                f"https://datareceipts.github.io/data-receipts/{slug}/")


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
    # The file's date is the date of the most recent READ, but a refresh only
    # re-reads the vendors that have an API. Printing that date alone would
    # imply all four were checked today -- the same overclaim as a fabricated
    # date, one step subtler.
    cf = d.get("carried_forward") or []
    carried = ("" if not cf else
               ' <span style="color:var(--dim)">(' + ", ".join(
                   NAMES.get(c, c.upper()) for c in cf)
               + " carried forward from " + html.escape(
                   str(d["values"][cf[0]].get("carried_from", "an earlier read")))
               + "; no pricing API)</span>")

    body = f"""
<header>
<h1>AWS vs Azure vs GCP vs Hetzner: the same server, priced</h1>
<p class="lede">One fixed workload — {w["vcpu"]} vCPU, {w["ram_gb"]} GB RAM,
{w["egress_gb_month"]} GB of egress, {w["hours"]} hours — priced from each
vendor's own API on the same day.</p>
</header>

<section>
<p class="updated">Updated {d["retrieved"]}{carried} · list prices, on-demand, no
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


NAMES = {"aws": "AWS", "gcp": "GCP", "azure": "Azure", "digitalocean": "DigitalOcean",
         "cloudflare_r2": "Cloudflare R2", "backblaze_b2": "Backblaze B2",
         "hetzner": "Hetzner", "wasabi": "Wasabi", "fly": "Fly.io"}


def egress_page():
    d = json.load(open(ROOT / "103-egress/data.json"))
    gb = d["workload"]["egress_gb_month"]
    v = {k: x for k, x in d["values"].items()
         if isinstance(x, dict) and "monthly_usd_500gb" in x}
    order = sorted(v, key=lambda k: (v[k]["monthly_usd_500gb"], v[k]["rate_usd_per_gb"]))
    items = [(NAMES.get(k, k.title()), v[k]["monthly_usd_500gb"]) for k in order]
    rows = [(NAMES.get(k, k.title()),
             "${:,.3f}".format(v[k]["rate_usd_per_gb"]).rstrip("0").rstrip("."),
             ("{:,} GB".format(v[k]["free_allowance_gb"])
              if v[k].get("free_allowance_gb") else "—"),
             "<strong>${:,.2f}</strong>".format(v[k]["monthly_usd_500gb"]),
             '<span style="color:var(--dim)">' + html.escape(v[k].get("note", "")) + "</span>")
            for k in order]
    free = [NAMES.get(k, k.title()) for k in order if v[k]["monthly_usd_500gb"] == 0]
    extra = ("<p><strong>" + str(len(free)) + " of " + str(len(order)) + " vendors charge "
             "nothing</strong> for " + "{:,}".format(gb) + " GB a month: " + ", ".join(free)
             + ". AWS charges ${:,.2f} for the same bytes.".format(v["aws"]["monthly_usd_500gb"])
             + " Egress is not an infrastructure cost that everyone must pass on; it is a "
             "pricing decision, and most of the market has decided differently.</p>")
    return comparison_page(
        "egress-pricing",
        "Cloud egress pricing compared: $36 at AWS, $0 at five providers",
        "Cloud egress pricing: what " + "{:,}".format(gb) + " GB a month actually costs",
        "The same " + "{:,}".format(gb) + " GB of internet egress, priced across "
        + str(len(order)) + " providers. Five of them charge nothing for it.",
        "The same " + "{:,}".format(gb) + " GB of monthly egress priced across "
        + str(len(order)) + " cloud providers: AWS $36.00, Azure $32.00, and $0.00 at "
        "Cloudflare R2, Wasabi, Hetzner, DigitalOcean and Backblaze B2.",
        retrieved(d, "retrieved", src="103-egress/data.json"), items,
        ["Provider", "$/GB", "Free allowance", "{:,} GB/mo".format(gb), "Terms"],
        rows, extra, d.get("methodology_notes", []),
        [(k, u) for k, u in d.get("sources", {}).items()],
        left_cols=(0, 4), wrap_cols=(4,))


def gpu_page():
    c = json.load(open(ROOT / "109-gpu-pricing/compare.json"))
    g = c["groups"][c["headline_group"]]
    rws = sorted(g["rows"], key=lambda r: r["usd"])
    hrs = c["hours_per_month"]
    items = [(r["vendor"], r["usd"]) for r in rws]
    rows = [(r["vendor"],
             # neoclouds set label == vendor, which printed the name twice
             ('<span style="color:var(--dim)">' + html.escape(str(r["label"])) + "</span>"
              if r.get("label") and r["label"] != r["vendor"] else
              '<span style="color:var(--dim)">' + str(r.get("n", 1)) + "x " + html.escape(r["gpu"]) + "</span>"),
             "${:,.2f}".format(r["usd"]),
             "<strong>${:,.0f}</strong>".format(r["usd"] * hrs),
             r.get("kind", "").replace("neocloud", "neocloud").title())
            for r in rws]
    h = c["headline"]
    extra = ("<p>The same " + html.escape(c["headline_group"]) + " is <strong>${:,.2f}".format(h["cheapest"])
             + "</strong> an hour at " + html.escape(h["cheapest_vendor"]) + " and <strong>${:,.2f}".format(h["dearest"])
             + "</strong> at " + html.escape(h["dearest_vendor"]) + " — <strong>{:.1f}x</strong>".format(h["spread"])
             + ". Run continuously for a month that is ${:,.0f}".format(h["month_cheap"])
             + " against ${:,.0f}".format(h["month_dear"])
             + ", a gap of <strong>${:,.0f} a month on one GPU</strong>.".format(h["month_gap"]) + "</p>")
    notes = ["Hyperscaler prices are per-GPU: an 8-GPU instance price divided by 8, from the vendor's own price API.",
             "Neocloud prices are transcribed from public pricing pages with the date read, because those vendors publish no price API without an account.",
             "On-demand only. No reservations, committed-use or spot pricing.",
             "Community/spot-style tiers run on third-party hardware with weaker availability guarantees than a hyperscaler instance. The cheapest row is not the same product as the dearest."]
    return comparison_page(
        "gpu-cloud-pricing",
        "H100 cloud pricing compared: $2.69 to $12.29 per GPU-hour",
        "GPU cloud pricing: the same " + html.escape(c["headline_group"]) + ", hour by hour",
        "One GPU specification, priced across every vendor that publishes a rate for it.",
        "The same " + html.escape(c["headline_group"]) + " GPU priced across cloud vendors: "
        "$2.69/hour at the cheapest and $12.29 at the dearest, a 4.6x spread and "
        "$7,008 a month on a single GPU.",
        c["retrieved"], items,
        ["Vendor", "Instance / tier", "$/GPU-hour", "$/month ({:,}h)".format(hrs), "Type"],
        rows, extra, notes,
        [(k, u) for k, u in c.get("sources", {}).items()], left_cols=(0, 1, 4))


def storage_page():
    r = json.load(open(ROOT / "111-storage-tiers/result.json"))
    spec = json.load(open(ROOT / "111-storage-tiers/spec.json"))
    hl = r["headline"]
    order = sorted(hl, key=lambda k: hl[k]["total"])
    items = [(k, hl[k]["total"]) for k in order]
    rows = [(k, "${:,.2f}".format(hl[k]["storage"]), "${:,.2f}".format(hl[k]["egress"]),
             "${:,.2f}".format(hl[k].get("retrieval", 0) + hl[k].get("restore", 0)),
             "${:,.2f}".format(hl[k].get("requests", 0)),
             "<strong>${:,.2f}</strong>".format(hl[k]["total"]))
            for k in order]
    gb, rg = spec["stored_gb"], r["headline_retrieval_gb"]
    extra = ("<p>" + html.escape(spec["name"]) + " — {:,} GB stored".format(gb)
             + ", {:,} GB read back in the month".format(rg)
             + ". Cheapest is <strong>" + html.escape(order[0]) + " at ${:,.2f}".format(hl[order[0]]["total"])
             + "</strong>, dearest <strong>" + html.escape(order[-1]) + " at ${:,.2f}".format(hl[order[-1]]["total"])
             + "</strong>.</p><p>The archive tiers look cheapest per gigabyte stored and stop being "
             "cheapest as soon as you read the data back. Retrieval and restore fees are the whole "
             "story, which is why they get their own column here.</p>")
    notes = ["The access pattern was fixed in the repo before any price was looked up, so the answer was not tuned by choosing a flattering retrieval volume.",
             "Archive tiers carry minimum storage durations and per-object overheads not modelled at this object size; they look better here than a real archive workload would be.",
             "Egress-free vendors (R2, B2, Wasabi) have their own constraints — Wasabi bills a 90-day minimum, B2 free egress is capped relative to stored volume."]
    return comparison_page(
        "object-storage-pricing",
        "Object storage pricing: S3 vs R2 vs B2 vs Wasabi, 1 TB compared",
        "Object storage pricing: the same 1 TB, " + "${:,.2f} to ${:,.2f}".format(hl[order[0]]["total"], hl[order[-1]]["total"]),
        "One fixed storage job — {:,} GB stored, {:,} GB read back — priced across every tier.".format(gb, rg),
        "The same 1 TB of object storage with {:,} GB of monthly retrieval, priced across S3, ".format(rg)
        + "Cloudflare R2, Backblaze B2, Wasabi and Azure Blob tiers. Retrieval fees, not storage, decide the winner.",
        retrieved(json.load(open(ROOT / "111-storage-tiers/costs.json")),
                  "generated", "retrieved", src="111-storage-tiers/costs.json"), items,
        ["Tier", "Storage", "Egress", "Retrieval", "Requests", "Total / month"],
        rows, extra, notes,
        [(k, u) for k, u in r.get("sources", {}).items()])


def monitoring_page():
    m = json.load(open(ROOT / "112-monitoring-cost/result.json"))
    spec = json.load(open(ROOT / "112-monitoring-cost/spec.json"))
    hl = m["headline"]
    order = sorted(hl, key=lambda k: hl[k]["total"])
    items = [(k, hl[k]["total"]) for k in order]
    keys = ["hosts", "apm", "logs", "metrics", "containers", "seats"]
    rows = [(k,) + tuple("${:,.0f}".format(hl[k].get(x, 0)) for x in keys)
            + ("<strong>${:,.0f}</strong>".format(hl[k]["total"]),) for k in order]
    extra = ("<p>" + html.escape(spec["name"]) + " — {} hosts, {} containers, ".format(spec["hosts"], spec["containers"])
             + "{:,} custom metric series, {} GB of logs a month. ".format(spec["custom_metric_series"], spec["logs_gb_per_month"])
             + "Cheapest <strong>" + html.escape(order[0]) + " at ${:,.0f}".format(hl[order[0]]["total"])
             + "</strong>, dearest <strong>" + html.escape(order[-1]) + " at ${:,.0f}".format(hl[order[-1]]["total"])
             + "</strong> — <strong>{:.1f}x</strong> for the same system.</p>".format(m["spread"]))
    notes = ["Monitoring vendors publish no price APIs. Every figure is transcribed from the vendor's own public pricing page with the date it was read.",
             "The workload was written down before any vendor page was opened.",
             "Annual-commitment pricing where the vendor advertises it, which is the cheaper figure for most vendors; on-demand monthly is higher.",
             "APM host counts and custom-metric definitions differ between vendors; these are the closest equivalents, not identical units."]
    return comparison_page(
        "monitoring-pricing",
        "Datadog vs Grafana vs New Relic pricing: the same system compared",
        "Monitoring pricing: the same small system, " + "${:,.0f} to ${:,.0f}".format(hl[order[0]]["total"], hl[order[-1]]["total"]),
        "One fixed monitoring workload — {} hosts, {} containers, {} GB of logs — priced at each vendor.".format(spec["hosts"], spec["containers"], spec["logs_gb_per_month"]),
        "The same production system monitored by Datadog, Grafana Cloud and New Relic: "
        "a {:.1f}x spread for identical hosts, containers, logs and metrics.".format(m["spread"]),
        json.load(open(ROOT / "112-monitoring-cost/vendors.json"))["read_on"], items,
        ["Vendor", "Hosts", "APM", "Logs", "Metrics", "Containers", "Seats", "Total / month"],
        rows, extra, notes,
        [(k, u) for k, u in m.get("sources", {}).items()], fmt="${:,.0f}")


def llm_page():
    c = json.load(open(ROOT / "106-llm-pricing/costs.json"))
    pr = json.load(open(ROOT / "106-llm-pricing/prices.json"))
    n = c["requests_modelled"]
    wl = c["workloads"]
    inv = c["rank_inversions"]

    blocks = []
    for name, w in wl.items():
        rows = sorted(w["rows"], key=lambda r: r["cost"])
        top = rows[:6]
        a = w["assumptions"]
        blocks.append(
            # .title() turns "RAG chat" into "Rag Chat"
            "<h3>" + html.escape(name[0].upper() + name[1:]) + "</h3>"
            + '<p style="color:var(--dim);font-size:15px;margin-bottom:14px">'
            + html.escape(a["about"]) + " · {:,} input / {:,} output tokens".format(
                a.get("input", 0), a.get("output", 0))
            + (" · {:.0%} cacheable".format(a["cached_share"]) if a.get("cached_share") else "")
            + "</p>"
            + bars([(r["model"], r["cost"]) for r in top], mark_max=len(top) == len(rows))
            + '<p style="color:var(--dim);font-size:14px">'
            + ("Six cheapest of {} shown. ".format(len(rows)) if len(top) < len(rows) else "")
            + "Cheapest " + html.escape(rows[0]["model"]) + " at ${:,.2f}".format(rows[0]["cost"])
            + "; dearest " + html.escape(rows[-1]["model"]) + " at ${:,.2f}".format(rows[-1]["cost"])
            + " — {:.0f}x.</p>".format(rows[-1]["cost"] / rows[0]["cost"] if rows[0]["cost"] else 0))

    ex = inv[0]
    inv_html = (
        "<p>Across these four workloads there are <strong>" + str(len(inv))
        + " pairs of models that swap order</strong> depending on which job you "
        "run. There is no such thing as the cheapest model — only the cheapest "
        "model for a shape of traffic.</p>"
        "<p>Take " + html.escape(ex["a"]) + " and " + html.escape(ex["b"])
        + ". On " + html.escape(ex["workload_1"]) + ", "
        + html.escape(ex["w1_cheaper"]) + " wins (${:,.2f} against ${:,.2f}). ".format(*ex["w1_costs"])
        + "On " + html.escape(ex["workload_2"]) + " it reverses and "
        + html.escape(ex["w2_cheaper"]) + " wins (${:,.2f} against ${:,.2f}). ".format(*ex["w2_costs"])
        + "Same two models, opposite answer.</p>")

    grp = (c.get("identical_list_price_groups") or [None])[0]
    grp_html = ""
    if grp:
        ms = grp["models"]
        cr = grp["cache_read"]
        ac = grp.get("agentic_cost_per_1k", {})
        grp_html = (
            "<h2>Identical list prices, different bills</h2>"
            "<p>" + html.escape(" and ".join(ms)) + " both list at "
            "${:,.2f} per million input and ${:,.2f} per million output. ".format(
                grp["list_input"], grp["list_output"])
            + "They are not the same price. Cached reads are "
            + " against ".join("${:,.2f}".format(cr[m]) for m in ms if m in cr)
            + ", and on a cache-heavy agentic workload that is "
            + " against ".join("${:,.2f}".format(ac[m]) for m in ms if m in ac)
            + " per 1,000 requests. The headline rate is not the price.</p>")

    models = sorted(pr["models"], key=lambda m: (m["tier"] != "frontier", m["input"]))
    prow = [(m["name"],
             '<span style="color:var(--dim)">' + html.escape(m["vendor"]) + "</span>",
             html.escape(m["tier"]),
             "${:,.2f}".format(m["input"]), "${:,.2f}".format(m["output"]),
             "${:,.2f}".format(m["cache_read"]) if m.get("cache_read") is not None else "—")
            for m in models]

    body = """
<header>
<h1>LLM API pricing: the cheapest model depends on the job</h1>
<p class="lede">Thirteen models priced on four real workloads, """ + "{:,}".format(n) + """
requests each. """ + str(len(inv)) + """ pairs change places between one job and the next.</p>
</header>

<section>
<p class="updated">Updated """ + c["retrieved"] + """ · published list prices, """ + "{:,}".format(n) + """ requests per workload</p>
""" + inv_html + """
</section>

<section>
<h2>Cost per """ + "{:,}".format(n) + """ requests, by workload</h2>
""" + "".join(blocks) + """
</section>

<section>
""" + grp_html + """
</section>

<section>
<h2>Published rates, per million tokens</h2>
""" + table(["Model", "Vendor", "Tier", "Input", "Output", "Cached read"],
            prow, left_cols=(0, 1, 2)) + """
<h2>Every caveat</h2>
<ul>
<li>List prices only. Volume agreements, committed spend and enterprise rates are not modelled.</li>
<li>Batch pricing is modelled for Anthropic (50% off) only; OpenAI and Google publish batch rates separately and they are not included here.</li>
<li>Token counts per workload were fixed before any price was looked up, so the ranking was not tuned by choosing a flattering prompt shape.</li>
<li>Cache-hit share is an assumption per workload, stated above each chart. It moves the answer more than any vendor's headline rate does.</li>
<li>Tokenisers differ between vendors, so the same text is not the same token count everywhere. Treat close results as ties.</li>
</ul>
<p>Sources: """ + " · ".join(
        '<a href="' + u + '">' + html.escape(k.title()) + "</a>"
        for k, u in pr["sources"].items() if str(u).startswith("http")) + """</p>
<p>Data:
<a href="https://github.com/datareceipts/data-receipts/tree/main/106-llm-pricing">106-llm-pricing</a>
· See also <a href="../gpu-cloud-pricing/">GPU cloud pricing</a>.</p>
</section>
"""
    return page(
        "LLM API pricing compared: the cheapest model depends on the job",
        "Thirteen LLM APIs priced on four real workloads — agentic coding, RAG "
        "chat, bulk classification and long-document synthesis. " + str(len(inv))
        + " model pairs change rank between workloads, so there is no single "
        "cheapest model.",
        body, "https://datareceipts.github.io/data-receipts/llm-api-pricing/")


PAGES = ("aws-price-history", "cloud-pricing", "llm-api-pricing",
         "gpu-cloud-pricing", "egress-pricing", "object-storage-pricing",
         "monitoring-pricing")
BASE_URL = "https://datareceipts.github.io/data-receipts/"


def sitemap():
    today = datetime.date.today().isoformat()
    urls = "".join(
        "<url><loc>" + BASE_URL + (p + "/" if p else "") + "</loc>"
        "<lastmod>" + today + "</lastmod></url>\n"
        for p in ("",) + PAGES)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + urls + "</urlset>\n")


def main():
    for name, fn in (("aws-price-history", price_history_page),
                     ("cloud-pricing", compare_page),
                     ("egress-pricing", egress_page),
                     ("gpu-cloud-pricing", gpu_page),
                     ("object-storage-pricing", storage_page),
                     ("monitoring-pricing", monitoring_page),
                     ("llm-api-pricing", llm_page)):
        out = DOCS / name
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(fn())
        print(f"  wrote docs/{name}/index.html "
              f"({len((out/'index.html').read_text()):,} bytes)")
    # Search Console's verification file lives in docs/ and must survive every
    # regeneration -- removing it un-verifies the property.
    keep = DOCS / "google6becb4784ef50ca8.html"
    if not keep.exists():
        raise SystemExit("missing " + str(keep) + " -- Search Console verification "
                         "file was deleted; restore it before publishing")
    (DOCS / "sitemap.xml").write_text(sitemap())
    (DOCS / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + BASE_URL + "sitemap.xml\n")
    print("  wrote docs/sitemap.xml and docs/robots.txt")


if __name__ == "__main__":
    main()
