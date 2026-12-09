#!/usr/bin/env python3
"""Read official pages from GitHub Actions and print short excerpts to the run log.

Why: the cloud container that writes the event cards cannot open most central bank and government sites (its
proxy refuses them), while GitHub Actions can. The weekday check starts .github/workflows/read_official.yml with
the pages it needs, then reads the excerpts from the run log and cites the original page.

What it prints, per page: the URL (and the final address after a redirect), HTTP status, a SHA-256 of the body, the page title, any date found near the
top, and only the paragraphs that contain a keyword (rates, per cent...), each cut to 400 characters, at most 25.
Nothing is written to the repository: full texts of other institutions' pages are not republished here.

Only https addresses on hosts in ALLOWED are opened (official central bank, statistics and government sites),
and a redirect is followed only to another such address. A page can be an
index: with --follow REGEX, links on it whose address matches REGEX are read too (same allowed hosts, at most 6).
Standard library only.

  python scripts/read_official.py URL [URL ...] [--follow REGEX] [--keywords k1,k2]
  python scripts/read_official.py --selftest
"""
import argparse
import hashlib
import html
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

UA = "AFMX risk ledger AFMX.risk@gmail.com"   # the project's public contact, as in scripts/official.py
ALLOWED = {
    # central banks
    "www.federalreserve.gov", "www.rba.gov.au", "rba.gov.au", "www.bankofcanada.ca", "www.bcb.gov.br",
    "www.rbi.org.in", "rbi.org.in", "website.rbi.org.in", "www.bankofengland.co.uk", "www.ecb.europa.eu",
    "data-api.ecb.europa.eu", "www.boj.or.jp", "www.bok.or.kr", "www.bi.go.id", "www.resbank.co.za",
    "www.tcmb.gov.tr", "www.pbc.gov.cn", "www.banque-france.fr",
    # statistics and government
    "ec.europa.eu", "www.bls.gov", "www.bea.gov", "home.treasury.gov", "fiscaldata.treasury.gov",
    "www.congress.gov", "api.congress.gov", "www.whitehouse.gov", "www.cbo.gov", "www.ustr.gov", "ustr.gov",
    "www.bis.gov", "www.federalregister.gov", "www.govinfo.gov", "www.sec.gov", "www.eia.gov", "oag.ca.gov",
    "www.stats.gov.cn", "www.abs.gov.au", "www.statcan.gc.ca", "www.ons.gov.uk", "www.mof.go.jp",
}
KEYWORDS = ["rate", "per cent", "percent", "%", "basis point", "bps", "inflation", "signed", "public law",
            "continuing appropriations", "shutdown", "lapse"]
MAX_PARAS, MAX_CHARS, MAX_FOLLOW = 25, 400, 6
DATE = re.compile(r"\b(\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4}"
                  r"|(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}"
                  r"|\d{4}-\d{2}-\d{2})\b")


def allowed(url):
    p = urllib.parse.urlparse(url)
    return p.scheme == "https" and p.hostname in ALLOWED


class GuardedRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to another allowed https address; anything else is refused, never read."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        if not allowed(newurl):
            raise urllib.error.URLError(f"redirect to {newurl} refused: not an allowed https host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(GuardedRedirect())


def fetch(url):
    """Return (status, final address, body). The final address is checked again after any redirect."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*"})
    with OPENER.open(req, timeout=60) as r:
        final = r.geturl()
        if not allowed(final):
            raise urllib.error.URLError(f"ended at {final}: not an allowed https host")
        return r.status, final, r.read()


def text_of(body):
    """Visible text with one paragraph per line, from HTML bytes."""
    s = body.decode("utf-8", "replace")
    s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header)\b.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</?(p|div|li|tr|h[1-6]|section|article|table|td|th|dd|dt)\b[^>]*>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    lines = [re.sub(r"\s+", " ", x).strip() for x in s.split("\n")]
    return [x for x in lines if x]


def title_of(body):
    m = re.search(rb"(?is)<title[^>]*>(.*?)</title>", body)
    return re.sub(r"\s+", " ", html.unescape(m.group(1).decode("utf-8", "replace"))).strip() if m else ""


def excerpt(lines, keywords):
    kw = [k.lower() for k in keywords]
    out = [x for x in lines if any(k in x.lower() for k in kw) and len(x) > 20]
    return [x if len(x) <= MAX_CHARS else x[:MAX_CHARS] + " [...]" for x in out[:MAX_PARAS]]


def links(body, base, pattern):
    rx = re.compile(pattern)
    seen, out = set(), []
    for href in re.findall(rb'(?i)href\s*=\s*["\']([^"\']+)["\']', body):
        u = urllib.parse.urljoin(base, html.unescape(href.decode("utf-8", "replace"))).split("#")[0]
        if u not in seen and rx.search(u) and allowed(u):
            seen.add(u)
            out.append(u)
    return out[:MAX_FOLLOW]


def report(url, status, body, keywords, final=None):
    lines = text_of(body)
    head = " ".join(lines[:40])
    d = DATE.search(head)
    print(f"=== {url}")
    if final and final != url:
        print(f"redirected to: {final}  (quote this address, not the one above)")
    print(f"status {status}  bytes {len(body)}  sha256 {hashlib.sha256(body).hexdigest()}")
    print(f"title: {title_of(body)}")
    print(f"first date-like text near the top (can be a menu or calendar item, NOT proof of the release date; "
          f"confirm the date in the excerpts): {d.group(1) if d else '(none found)'}")
    for x in excerpt(lines, keywords):
        print(f"  | {x}")
    print()


def read(urls, follow=None, keywords=KEYWORDS):
    bad = 0
    queue = list(urls)
    done = set()
    while queue:
        u = queue.pop(0)
        if u in done:
            continue
        done.add(u)
        if not allowed(u):
            print(f"=== {u}\nskipped: host not in the allowed list\n")
            bad += 1
            continue
        try:
            status, final, body = fetch(u)
        except Exception as e:  # report and go on: one closed site must not hide the others
            print(f"=== {u}\nfailed: {type(e).__name__}: {e}\n")
            bad += 1
            continue
        report(u, status, body, keywords, final)
        if follow and u in urls:
            found = [x for x in links(body, final, follow) if x not in done]
            print(f"follow from {u}: {len(found)} matching links" + "".join(f"\n  -> {x}" for x in found) + "\n")
            queue += found
    return bad


def selftest():
    page = (b"<html><head><title>Statement by the Board: Monetary Policy Decision</title>"
            b"<script>var x='rate 9%';</script></head><body><nav>Home rate</nav>"
            b"<p>Number 2026-31</p><p>Date 8 December 2026</p>"
            b"<p>At its meeting today, the Board decided to leave the cash rate target unchanged at 4.85 per cent.</p>"
            b"<p>The Board will be meeting again in February.</p>"
            b"<a href='/media-releases/2026/mr-26-31.html'>Decision</a><a href='https://evil.example/mr-26-31.html'>x</a>"
            b"<a href='/about/'>About</a></body></html>")
    lines = text_of(page)
    assert "var x" not in " ".join(lines) and "Home rate" not in lines, lines
    assert title_of(page) == "Statement by the Board: Monetary Policy Decision"
    ex = excerpt(lines, KEYWORDS)
    assert ex == ["At its meeting today, the Board decided to leave the cash rate target unchanged at 4.85 per cent."], ex
    assert DATE.search(" ".join(lines)).group(1) == "8 December 2026"
    got = links(page, "https://www.rba.gov.au/media-releases/", r"/media-releases/2026/mr-26-\d+\.html$")
    assert got == ["https://www.rba.gov.au/media-releases/2026/mr-26-31.html"], got
    assert allowed("https://www.bankofcanada.ca/2026/12/x/") and not allowed("http://www.bankofcanada.ca/")
    assert not allowed("https://en.wikipedia.org/wiki/Bank_of_Canada") and not allowed("https://www.rba.gov.au.evil.example/")
    long = excerpt(["rate " + "x" * 600], KEYWORDS)[0]
    assert len(long) == MAX_CHARS + len(" [...]"), len(long)
    # redirects: only to allowed https hosts (no other host, no https -> http downgrade)
    h = GuardedRedirect()
    req = urllib.request.Request("https://www.rba.gov.au/media-releases/", headers={"User-Agent": UA})
    for bad_to in ("https://evil.example/mr.html", "http://www.rba.gov.au/media-releases/", "http://127.0.0.1:8000/"):
        try:
            h.redirect_request(req, None, 302, "Found", {}, bad_to)
            raise AssertionError(f"redirect to {bad_to} was followed")
        except urllib.error.URLError:
            pass
    ok = h.redirect_request(req, None, 302, "Found", {}, "/media-releases/2026/mr-26-33.html")
    assert ok.full_url == "https://www.rba.gov.au/media-releases/2026/mr-26-33.html", ok.full_url
    print("read_official selftest passed")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--follow")
    ap.add_argument("--keywords")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.urls:
        ap.error("give at least one URL")
    kw = [k.strip() for k in a.keywords.split(",") if k.strip()] if a.keywords else KEYWORDS
    bad = read(a.urls, a.follow, kw)
    print(f"{len(a.urls)} pages asked, {bad} not read")
    return 0   # a closed page is reported in the log, not a failed run


if __name__ == "__main__":
    sys.exit(main())
