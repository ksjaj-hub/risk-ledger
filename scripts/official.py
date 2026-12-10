#!/usr/bin/env python3
"""Readers for official US schedules and figures, used by official_calendar.py and settle_questions.py.

Only primary sources run by the US government (public domain, 17 U.S.C. 105):
  BLS release calendar   https://www.bls.gov/schedule/news_release/bls.ics
  BLS public data API    https://api.bls.gov/publicAPI/v1/timeseries/data/   (version 1: no key, 25 requests a day)
  FOMC meeting calendar  https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
  FOMC statements        https://www.federalreserve.gov/newsevents/pressreleases/monetaryYYYYMMDDa.htm
BLS refuses automated clients without contact details (403 with a name and repository URL only, checked
2026-12-01), so requests carry the project's public contact address, the same one its SEC requests use.
The cloud container that writes the cards cannot reach these hosts; GitHub Actions can (checked 2026-12-01).
Standard library only.
"""
import datetime as dt
import html
import json
import re
import urllib.request

UA = "AFMX risk ledger AFMX.risk@gmail.com"
BLS_ICS = "https://www.bls.gov/schedule/news_release/bls.ics"
BLS_API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
FOMC_CAL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED = "https://www.federalreserve.gov"
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"], 1)}


def fetch(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA} | ({"Content-Type": "application/json"} if data else {}))
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8-sig")


def bls_releases(ics):
    """[(date, release name)] from the BLS calendar. Lines folded at 75 characters are joined first (RFC 5545)."""
    text = re.sub(r"\r?\n[ \t]", "", ics)
    out = []
    for ev in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        start, name = re.search(r"^DTSTART[^:\r\n]*:(\d{8})", ev, re.M), re.search(r"^SUMMARY:(.*?)\r?$", ev, re.M)
        if start and name:
            out.append((dt.date(int(start[1][:4]), int(start[1][4:6]), int(start[1][6:])), name[1].strip().replace("\\,", ",")))
    return out


def fomc_meetings(page):
    """[(last day of meeting, statement URL or None)] for every scheduled meeting on the Fed's calendar page."""
    out = []
    for year, panel in re.findall(r">(\d{4}) FOMC Meetings</a>(.*?)(?=>\d{4} FOMC Meetings</a>|\Z)", page, re.S):
        rows = re.split(r'(?=<div class="(?:fomc-meeting--shaded )?row fomc-meeting")', panel)[1:]
        for row in rows:
            m = re.search(r"fomc-meeting__month[^>]*>\s*<strong>([^<]+)</strong>", row)
            d = re.search(r"fomc-meeting__date[^>]*>([^<]+)<", row)
            if not (m and d):
                continue
            days = re.findall(r"\d{1,2}", d[1])
            month = MONTHS.get(m[1].split("/")[-1].strip())  # "Oct/Nov": the meeting ends in the second month
            if not days or not month or "unscheduled" in (d[1] + row).lower():
                continue
            link = re.search(r'href="(/newsevents/pressreleases/monetary\d{8}a\.htm)"', row)
            out.append((dt.date(int(year), month, int(days[-1])), FED + link[1] if link else None))
    return sorted(out)


def _num(s):
    """'3-3/4' -> 3.75, '4' -> 4.0"""
    s = s.strip()
    whole, _, frac = s.partition("-")
    if "/" in whole:
        whole, frac = "0", whole
    v = float(whole)
    if frac:
        a, b = frac.split("/")
        v += int(a) / int(b)
    return v


def fomc_decision(page):
    """(action, lower, upper) from an FOMC statement: action is raise, lower or maintain."""
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    m = re.search(r"The Committee decided to (raise|lower|maintain) the target range for the federal funds rate "
                  r"(?:by [\d/-]+ percentage points? )?(?:to|at) "
                  r"([\d/-]+) to ([\d/-]+) percent", text)
    if not m:
        raise ValueError("no decision sentence found in the statement")
    return m[1], _num(m[2]), _num(m[3])


def bls_series(ids, year):
    """{series id: {"YYYY-Mnn": (value, latest)}} from the BLS public API, version 1."""
    body = json.dumps({"seriesid": ids, "startyear": str(year - 1), "endyear": str(year)}).encode()
    return parse_bls_api(fetch(BLS_API, body))


def parse_bls_api(text):
    j = json.loads(text)
    if j.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS API: {j.get('status')} {j.get('message')}")
    # a month BLS could not collect is printed as "-" (October 2025, during the shutdown): left out, never read as zero
    return {s["seriesID"]: {f"{d['year']}-{d['period']}": (float(d["value"]), d.get("latest") == "true") for d in s["data"]
                            if re.fullmatch(r"-?\d+(\.\d+)?", d["value"].strip())}
            for s in j["Results"]["series"]}
