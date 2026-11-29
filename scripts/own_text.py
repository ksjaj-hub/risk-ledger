#!/usr/bin/env python3
"""Own-indicator search, candidates made from official text (catalog: later_batches T2 and T4).

    python scripts/own_text.py probe    which documents can be fetched from here, and what they look like. Reads no outcome.
    python scripts/own_text.py build    counts words in every document, writes research/own/text_docs.json and the two
                                        candidate series. Reads no outcome.

The word lists are ours, short, and fixed in research/own/catalog.json before any document was scored. No licensed
dictionary is used.
"""
import calendar, datetime as dt, html, io, json, re, sys, time

import numpy as np

import own_core as C
import own_data as D

OUT = D.ROOT / "research" / "own"
FED = "https://www.federalreserve.gov"
MPLS = "https://www.minneapolisfed.org/beige-book-reports"
CAT = {x["id"]: x for x in json.loads((OUT / "catalog.json").read_text())["later_batches"]}
MIN_WORDS = 800  # a shorter page is an error page or a stub, not a document
MONTHS = "January February March April May June July August September October November December".split()


def words_of(spec):
    """'risk* uncertain* loss losses' -> (exact words, stems)."""
    w = spec.split()
    return {x for x in w if not x.endswith("*")}, tuple(x[:-1] for x in w if x.endswith("*"))


def count(tokens, spec):
    exact, stems = words_of(spec)
    return sum(1 for t in tokens if t in exact or (stems and t.startswith(stems)))


def text_of(raw, url):
    if url.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
    s = raw.decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", s)))


def tokens(text):
    return re.findall(r"[a-z]+", text.lower())


def get(url):
    time.sleep(0.25)
    return D.http(url, ua="Mozilla/5.0 (compatible; AFMX research; AFMX.risk@gmail.com)", timeout=60)


# ------------------------------------------------------------------ FOMC minutes
def fomc_links():
    """{meeting day: url}. Minutes from 1993 on (earlier documents are of another kind and are not mixed in)."""
    found, pages = {}, [f"{FED}/monetarypolicy/fomccalendars.htm"] + [f"{FED}/monetarypolicy/fomchistorical{y}.htm" for y in range(1993, dt.date.today().year + 1)]
    seen_pages = {}
    for page in pages:
        try:
            src = get(page).decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            seen_pages[page] = f"{type(e).__name__} {getattr(e, 'code', '')}"
            continue
        n = 0
        for href in re.findall(r'href="([^"]+)"', src):
            low = href.lower()
            m = re.search(r"((?:19|20)\d{6})", href)
            if "minutes" not in low and not re.search(r"\d{8}min", low):
                continue
            if not m or not low.endswith((".htm", ".html", ".pdf")) or "moa" in low or "minutesofactions" in low.replace("-", "").replace("_", ""):
                continue
            day = D.iso(m.group(1))
            if day < "1993-01-01":
                continue
            url = href if href.startswith("http") else FED + href
            if day not in found or (found[day].lower().endswith(".pdf") and not low.endswith(".pdf")):
                found[day] = url
            n += 1
        seen_pages[page] = n
    return found, seen_pages


def minutes_body(text):
    a = re.search(r"(?i)minutes of the federal open market committee", text)
    b = [m.start() for m in re.finditer(r"(?i)(return to top|last update:)", text)]
    return text[a.start() if a else 0:b[-1] if b and b[-1] > (a.start() if a else 0) + 2000 else len(text)]


def fomc_available(day):
    """The day the minutes could be read: three weeks after the meeting since December 2004; before that they came
    out after the following meeting, so nine weeks are allowed."""
    d = dt.date.fromisoformat(day)
    return (d + dt.timedelta(days=21 if day >= "2004-12-01" else 63)).isoformat()


# ------------------------------------------------------------------ Beige Book
def beige_url(y, m):
    return f"{MPLS}/{y}/{y}-{m:02d}-su"


def beige_day(text, y, m):
    """Release day printed on the page, else the month's last day."""
    for mo, d_, yy in re.findall(r"(" + "|".join(MONTHS) + r")\s+(\d{1,2}),\s+(\d{4})", text[:6000]):
        if int(yy) == y and MONTHS.index(mo) + 1 == m:
            return f"{y}-{m:02d}-{int(d_):02d}"
    return f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"


def beige_body(text):
    a = re.search(r"(?i)(national summary|summary of commentary|overall economic activity)", text)
    return text[a.start() if a else 0:]


# ------------------------------------------------------------------ stages
def probe():
    out = {}
    links, pages = fomc_links()
    by_year = {}
    for d in links:
        by_year[d[:4]] = by_year.get(d[:4], 0) + 1
    out["fomc"] = {"documents": len(links), "by_year": by_year, "pages": {k.rsplit("/", 1)[1]: v for k, v in pages.items()}, "samples": {}}
    for d in [x for x in sorted(links) if x[:4] in ("1993", "1996", "2001", "2005", "2009", "2015", "2024")][::8][:9]:
        try:
            raw = get(links[d])
            t = minutes_body(text_of(raw, links[d]))
            tk = tokens(t)
            out["fomc"]["samples"][d] = {"url": links[d], "bytes": len(raw), "words": len(tk), "risk_per_1000": round(1000 * count(tk, CAT["T2"]["words"]) / max(1, len(tk)), 2),
                                         "head": t[:160], "tail": t[-160:]}
        except Exception as e:  # noqa: BLE001
            out["fomc"]["samples"][d] = {"url": links[d], "error": f"{type(e).__name__} {getattr(e, 'code', '')} {str(e)[:100]}"}
    out["beige_minneapolis"] = {}
    for y in (1983, 1990, 1996, 2010, 2024):
        for m in range(1, 13):
            try:
                raw = get(beige_url(y, m))
                t = beige_body(text_of(raw, ""))
                tk = tokens(t)
                out["beige_minneapolis"][f"{y}-{m:02d}"] = {"bytes": len(raw), "words": len(tk), "day": beige_day(text_of(raw, ""), y, m), "weak": count(tk, CAT["T4"]["weak_words"]),
                                                           "strong": count(tk, CAT["T4"]["strong_words"]), "head": t[:160]}
            except Exception as e:  # noqa: BLE001
                out["beige_minneapolis"][f"{y}-{m:02d}"] = f"{type(e).__name__} {getattr(e, 'code', '')}"
    out["beige_board"] = {}
    for page in ("beige-book-archive.htm", "beigebook1996.htm", "beigebook2010.htm", "beigebook2024.htm", "beige-book-default.htm"):
        try:
            src = get(f"{FED}/monetarypolicy/{page}").decode("utf-8", "replace")
            hrefs = [h for h in re.findall(r'href="([^"]+)"', src) if "beige" in h.lower()]
            out["beige_board"][page] = {"links": len(hrefs), "sample": hrefs[:12]}
        except Exception as e:  # noqa: BLE001
            out["beige_board"][page] = f"{type(e).__name__} {getattr(e, 'code', '')}"
    (OUT / "text_probe.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out)[:6000])


def build():
    import own_run as R
    M, docs, log = R.Mk(), {"fomc_minutes": [], "beige_book": []}, {}
    links, _ = fomc_links()
    for day in sorted(links):
        try:
            tk = tokens(minutes_body(text_of(get(links[day]), links[day])))
        except Exception as e:  # noqa: BLE001
            docs["fomc_minutes"].append({"meeting": day, "url": links[day], "error": f"{type(e).__name__} {getattr(e, 'code', '')}"})
            continue
        docs["fomc_minutes"].append({"meeting": day, "readable_from": fomc_available(day), "url": links[day], "words": len(tk), "risk_words": count(tk, CAT["T2"]["words"])})
    for y in range(1983, dt.date.today().year + 1):
        for m in range(1, 13):
            try:
                full = text_of(get(beige_url(y, m)), "")
            except Exception as e:  # noqa: BLE001
                if getattr(e, "code", None) != 404:
                    docs["beige_book"].append({"month": f"{y}-{m:02d}", "error": f"{type(e).__name__} {getattr(e, 'code', '')}"})
                continue
            tk = tokens(beige_body(full))
            docs["beige_book"].append({"month": f"{y}-{m:02d}", "released": beige_day(full, y, m), "words": len(tk), "weak": count(tk, CAT["T4"]["weak_words"]),
                                       "strong": count(tk, CAT["T4"]["strong_words"])})
    (OUT / "text_docs.json").write_text(json.dumps(docs, indent=0))
    good = [d for d in docs["fomc_minutes"] if d.get("words", 0) >= MIN_WORDS]
    good.sort(key=lambda d: d["meeting"])
    rate = [1000 * d["risk_words"] / d["words"] for d in good]
    obs = [(good[k]["readable_from"], rate[k] - float(np.mean(rate[max(0, k - 16):k]))) for k in range(8, len(good))]  # against the two years before it
    t2 = D.asof(sorted(obs), M.days, 1, 150)
    goodb = [d for d in docs["beige_book"] if d.get("words", 0) >= 300 and d["weak"] + d["strong"] > 0]
    t4 = D.asof(sorted((d["released"], (d["weak"] - d["strong"]) / (d["weak"] + d["strong"])) for d in goodb), M.days, 1, 120)
    for cid, raw, n, bad in (("T2", t2, len(good), len(docs["fomc_minutes"]) - len(good)), ("T4", t4, len(goodb), len(docs["beige_book"]) - len(goodb))):
        rk = C.past_rank_fast(raw, C.WARM)
        log[cid] = {"name": CAT[cid]["name"], "clock": CAT[cid]["clock"], "documents_used": n, "documents_unreadable_or_too_short": bad, **R.describe(M, raw, rk)}
        if log[cid]["ok"]:
            R.save_series(cid, M, rk)
        print(cid, json.dumps(log[cid]), flush=True)
    (OUT / "build_text.json").write_text(json.dumps(log, indent=1))


STABILITY_PAGES = {
    "fed": [f"{FED}/publications/financial-stability-report.htm"],
    "ecb": ["https://www.ecb.europa.eu/press/financial-stability-publications/fsr/html/index.en.html", "https://www.ecb.europa.eu/pub/financial-stability/fsr/html/index.en.html",
            "https://www.ecb.europa.eu/press/financial-stability-publications/fsr/html/all_releases.en.html", "https://www.ecb.europa.eu/pub/pdf/fsr/financialstabilityreview200412en.pdf",
            "https://www.ecb.europa.eu/pub/pdf/fsr/financialstabilityreview201211en.pdf"],
    "boj": ["https://www.boj.or.jp/en/research/brp/fsr/index.htm"] + [f"https://www.boj.or.jp/en/research/brp/fsr/fsr{y}/index.htm" for y in (2008, 2015, 2023)],
}


def probe3():
    """Can the financial stability reports of the Fed, the ECB and the Bank of Japan be listed and read by a script? Reads no outcome."""
    out = {}
    for bank, pages in STABILITY_PAGES.items():
        out[bank] = {}
        for page in pages:
            try:
                raw = get(page)
            except Exception as e:  # noqa: BLE001
                out[bank][page] = f"{type(e).__name__} {getattr(e, 'code', '')}"
                continue
            if page.endswith(".pdf"):
                try:
                    tk = tokens(text_of(raw, page))
                    out[bank][page] = {"bytes": len(raw), "words": len(tk), "risk_words": count(tk, CAT["T2"]["words"])}
                except Exception as e:  # noqa: BLE001
                    out[bank][page] = {"bytes": len(raw), "pdf_error": f"{type(e).__name__} {str(e)[:80]}"}
                continue
            src = raw.decode("utf-8", "replace")
            hrefs = re.findall(r'href="([^"]+)"', src)
            keep = [h for h in hrefs if re.search(r"(?i)(fsr|stability)", h)]
            out[bank][page] = {"bytes": len(raw), "links": len(hrefs), "matching": len(keep), "pdf": [h for h in keep if h.lower().endswith(".pdf")][:60],
                               "other": [h for h in keep if not h.lower().endswith(".pdf")][:60], "includes": re.findall(r'(?i)(?:data-snippets|data-src|src)="([^"]+(?:include|json|snippet)[^"]*)"', src)[:20]}
    (OUT / "text_probe3.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out)[:8000])


def stability_reports():
    """[(bank, release day, pdf url)] found on the three index pages."""
    out, seen = [], set()
    src = get(STABILITY_PAGES["fed"][0]).decode("utf-8", "replace")
    for h in re.findall(r'href="([^"]*financial-stability-report-(\d{8})\.pdf)"', src):
        out.append(("fed", D.iso(h[1]), h[0] if h[0].startswith("http") else FED + h[0]))
    src = get("https://www.ecb.europa.eu/press/financial-stability-publications/fsr/html/all_releases.en.html").decode("utf-8", "replace")
    for h in re.findall(r'href="([^"]*(?:ecb\.fsr|financialstabilityreview)(\d{6})[^"]*\.pdf)"', src):
        y, m = int(h[1][:4]), int(h[1][4:])
        if 2004 <= y <= 2100 and 1 <= m <= 12 and "annex" not in h[0].lower():
            out.append(("ecb", f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}", h[0] if h[0].startswith("http") else "https://www.ecb.europa.eu" + h[0]))
    boj = "https://www.boj.or.jp"
    src = get(STABILITY_PAGES["boj"][0]).decode("utf-8", "replace")
    for h, ymd in re.findall(r'href="(/en/research/brp/fsr/fsr(\d{6})[a-z]?\.htm)"', src):
        try:
            page = get(boj + h).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        pdfs = [p for p in re.findall(r'href="([^"]+\.pdf)"', page) if "fsr" in p.lower()]
        best = next((p for p in pdfs if p.lower().endswith("a.pdf")), pdfs[0] if pdfs else None)
        if best:
            out.append(("boj", f"20{ymd[:2]}-{ymd[2:4]}-{ymd[4:]}", best if best.startswith("http") else boj + best))
    uniq = []
    for r in sorted(out, key=lambda r: (r[0], r[1])):
        if (r[0], r[1]) not in seen:
            seen.add((r[0], r[1]))
            uniq.append(r)
    return uniq


def build3():
    import own_run as R
    M, docs, t0 = R.Mk(), [], time.time()
    for bank, day, url in stability_reports():
        try:
            tk = tokens(text_of(get(url), url))
            docs.append({"bank": bank, "released": day, "url": url, "words": len(tk), "risk_words": count(tk, CAT["T2"]["words"])})
        except Exception as e:  # noqa: BLE001
            docs.append({"bank": bank, "released": day, "url": url, "error": f"{type(e).__name__} {getattr(e, 'code', '')} {str(e)[:60]}"})
        print(bank, day, docs[-1].get("words"), docs[-1].get("error", ""), f"{time.time() - t0:.0f}s", flush=True)
    (OUT / "stability_docs.json").write_text(json.dumps(docs, indent=0))
    per_bank = []
    for bank in ("fed", "ecb", "boj"):
        good = sorted((d for d in docs if d["bank"] == bank and d.get("words", 0) >= 5000), key=lambda d: d["released"])
        rate = [1000 * d["risk_words"] / d["words"] for d in good]
        obs = [(good[k]["released"], rate[k] - float(np.mean(rate[max(0, k - 4):k]))) for k in range(2, len(good))]
        if obs:
            per_bank.append(D.asof(obs, M.days, 1, 300))
    with np.errstate(invalid="ignore"):
        raw = np.nanmean(np.array(per_bank), axis=0) if per_bank else np.full(M.N, np.nan)
    rk = C.past_rank_fast(raw, C.WARM)
    n = {b: sum(1 for d in docs if d["bank"] == b and d.get("words", 0) >= 5000) for b in ("fed", "ecb", "boj")}
    log = {"T3": {"name": CAT["T3"]["name"], "clock": CAT["T3"]["clock"], "reports_used": n, "unreadable": sum(1 for d in docs if "error" in d), **R.describe(M, raw, rk)}}
    if log["T3"]["ok"]:
        R.save_series("T3", M, rk)
    (OUT / "build_stability.json").write_text(json.dumps(log, indent=1))
    print(json.dumps(log))


if __name__ == "__main__":
    {"probe": probe, "build": build, "probe3": probe3, "build3": build3}[sys.argv[1]]()
