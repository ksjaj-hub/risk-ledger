#!/usr/bin/env python3
"""Ticker lookup data: what a company newly wrote about in its recent 10-K and 10-Q filings.

A reading aid, not a signal. The flag is the 'new mention' of research/disclosure/preregistration3.json
(a theme that appears in a filing and in none of the company's filings of the 400 days before it),
checked on unseen companies in round 3. No score, no index, no price claim.

  python scripts/ticker_page.py            # writes docs/ticker/index.json and docs/ticker/c/<TICKER>.json
  python scripts/ticker_page.py --requote  # read every sentence again (after changing how a sentence is cut)
  python scripts/ticker_page.py --offline  # no network: only quotes already in research/disclosure/ticker_quotes.json

Source: SEC EDGAR primary documents. One short quoted sentence per flag is stored, never the filing text.
"""
import csv, datetime as dt, html, json, pathlib, re, sys
sys.argv.append("--round3")  # the themes and definitions of the round that passed
import disclosure_index as di

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, DOCS = ROOT / "research" / "disclosure", ROOT / "docs" / "ticker"
DAYS = 730  # how far back the page looks
QP = OUT / "ticker_quotes.json"


def text_of(raw):
    t = raw.decode("utf-8", "replace")
    t = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", t)
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]*>", " ", t)
    t = html.unescape(t).replace("\xa0", " ").replace("’", "'").replace("‐", "-").replace("‑", "-")
    return re.sub(r"\s+", " ", t)


def quote(t, pat):
    m = re.compile(pat, re.I).search(t)
    if not m:
        return None
    a, b = max(0, m.start() - 260), min(len(t), m.end() + 260)
    left, right = t[a:m.start()], t[m.end():b]
    STOP = r"(?<!U\.S)(?<!U\.K)(?<!\b[A-Z])(?<!\bNo)(?<!\bInc)(?<!\bCo)[.?] |; | • |^• "
    ends = [x.end() for x in re.finditer(STOP, left)]
    head = left[ends[-1]:] if ends else "… " + left[left.find(" ") + 1:]
    nxt = re.search(STOP, right)
    tail = right[:nxt.start() + 1].rstrip(" •") if nxt else right[:right.rfind(" ")] + " …"
    out = (head + t[m.start():m.end()] + tail).strip()
    if len(out) < 90:  # a bare list item says little: give the words around it instead
        left, right = t[max(0, m.start() - 170):m.start()], t[m.end():m.end() + 170]
        out = "… " + left[left.find(" ") + 1:] + t[m.start():m.end()] + right[:right.rfind(" ")] + " …"
    return out


def main(offline=False):
    names, rows = {}, []
    for u in ("universe.json", "universe3.json"):
        U = json.loads((OUT / u).read_text())
        for c in U["companies"]:
            names[str(c["cik"])] = (c["ticker"], c["name"])
    for f in ("filings2.csv", "filings3.csv"):
        rows += list(csv.DictReader(open(OUT / f)))
    by = {}
    for r in rows:
        r["d"] = di.day(r["filed"])
        for k in di.THEMES:
            r[k] = int(r[k])
        by.setdefault(r["cik"], []).append(r)
    asof = max(r["d"] for r in rows)
    quotes = json.loads(QP.read_text()) if QP.exists() else {}
    if not offline:
        quotes = {} if "--requote" in sys.argv else {k: v for k, v in quotes.items() if v}
    index, n_flags, missing = [], 0, 0
    (DOCS / "c").mkdir(parents=True, exist_ok=True)
    for old in (DOCS / "c").glob("*.json"):
        old.unlink()
    for cik, fs in sorted(by.items(), key=lambda kv: names[kv[0]][0]):
        fs.sort(key=lambda r: r["d"])
        ticker, name = names[cik]
        flags = []
        for i, r in enumerate(fs):
            if (asof - r["d"]).days > DAYS:
                continue
            prior = [q for q in fs[:i] if 0 < (r["d"] - q["d"]).days <= 400]
            if len(prior) < 3:
                continue
            for k in di.THEMES:
                if r[k] > 0 and not any(q[k] > 0 for q in prior):
                    key = r["acc"] + "|" + k
                    if key not in quotes and not offline:
                        try:
                            quotes[key] = quote(text_of(di.get(di.doc_url(cik, r["acc"], r["doc"]), gap=0.35)), di.PLAN["themes"][k])
                        except Exception as e:  # noqa: BLE001
                            print("could not read", ticker, r["filed"], e)
                        QP.write_text(json.dumps(quotes, indent=0, ensure_ascii=False, sort_keys=True))
                    if not quotes.get(key):
                        missing += 1
                        continue  # no sentence to show means nothing is shown
                    flags.append({"theme": k, "form": r["form"], "filed": r["filed"], "latest": i == len(fs) - 1,
                                  "url": di.doc_url(cik, r["acc"], r["doc"]), "quote": quotes[key]})
        last = fs[-1]
        merged = {}  # one sentence can name two themes: show it once
        for f in flags:
            m = merged.setdefault((f["url"], f["quote"]), {**f, "themes": []})
            m["themes"].append(f.pop("theme"))
        flags = [{k: v for k, v in m.items() if k != "theme"} for m in merged.values()]
        flags.sort(key=lambda x: x["filed"], reverse=True)
        n_flags += len(flags)
        safe = re.sub(r"[^A-Z0-9.-]", "_", ticker.upper())
        (DOCS / "c" / f"{safe}.json").write_text(json.dumps({
            "ticker": ticker, "name": name, "latest": {"form": last["form"], "filed": last["filed"], "url": di.doc_url(cik, last["acc"], last["doc"])},
            "filings_read": sum((asof - r["d"]).days <= DAYS for r in fs), "flags": flags}, ensure_ascii=False, separators=(",", ":")))
        index.append([ticker, name, safe, len(flags), int(any(f["latest"] for f in flags))])
    (DOCS / "index.json").write_text(json.dumps({"asof": asof.isoformat(), "days": DAYS, "themes": di.THEMES, "companies": index},
                                                ensure_ascii=False, separators=(",", ":")))
    print("companies", len(index), "flags shown", n_flags, "without a quote", missing, "as of", asof)


if __name__ == "__main__":
    main("--offline" in sys.argv)
