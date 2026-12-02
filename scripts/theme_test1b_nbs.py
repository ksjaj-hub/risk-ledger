"""Test 1b: China's statistics from NBS English press releases saved in theme/test1/series/nbs/release/.

  iva()               value added of industrial enterprises above designated size, real growth year on year (%),
                      as first published. The January-February value is February's; January has none.
  city70_falling()    of the 70 large and medium-sized cities, how many show a month-on-month fall in the price of
                      newly built commercial residential buildings (index below 100), as first published.
Each value's decision date is its release's date, its doc the release's address on www.stats.gov.cn.
"""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
REL = ROOT / "theme" / "test1" / "series" / "nbs" / "release"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]


def _index():
    return json.loads((ROOT / "theme" / "test1" / "series" / "index.json").read_text())["files"]


def _month_of(title, rel_day):
    t = title.lower()
    if re.search(r"first two months|january to february|january-february", t):
        y = re.search(r"(20\d\d)", t)
        return f"{y.group(1) if y else rel_day[:4]}-02"
    m = re.search(r"in (" + "|".join(MONTHS) + r")(?:,)? (20\d\d)", t)
    if m:
        return f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}"
    return None


def _releases(kind):
    idx = _index()
    out = []
    for p in sorted(REL.glob(f"*{kind}*.txt")):
        rec = idx.get(f"nbs/release/{p.name}", {})
        t = p.read_text(encoding="utf-8", errors="replace")
        day = re.search(r"\n(20\d\d-\d\d-\d\d) \d\d:\d\d\n", t)
        out.append((p, t, (day.group(1) if day else f"{p.name[:4]}-{p.name[4:6]}-{p.name[6:8]}"), rec.get("url")))
    return out


IVA = re.compile(r"(?:total )?value added of (?:the )?industrial enterprises above (?:the )?designated size"
                 r"[^.%]{0,60}?(?:up|grew|increased|growth(?: rate)?|rose|went up|was)(?: by| of)? (-?\d+(?:\.\d+)?) percent", re.I)
IVA_DOWN = re.compile(r"(?:total )?value added of (?:the )?industrial enterprises above (?:the )?designated size"
                      r"[^.%]{0,60}?(?:down|decreased|declined|dropped|fell)(?: by)? (\d+(?:\.\d+)?) percent", re.I)


def iva():
    out = {}
    for p, t, day, url in _releases("industrial-production"):
        title = t.splitlines()[0]
        mo = _month_of(title, day)
        if not mo or mo.endswith("-01"):
            continue
        body = t[t.find(title, len(title)):]
        up, down = IVA.search(body), IVA_DOWN.search(body)
        first = min([x for x in (up, down) if x], key=lambda x: x.start(), default=None)
        if not first:
            continue
        v = float(first.group(1)) * (-1 if first is down else 1)
        if mo not in out or day < out[mo]["decided"]:
            out[mo] = {"month": mo, "value": v, "decided": day, "doc": url}
    return [out[k] for k in sorted(out)]


def city70_falling():
    """The first table of the release: newly built commercial residential buildings, by city, with the month-on-month
    index first after the city name. Count the cities whose month-on-month index is below 100."""
    out = {}
    for p, t, day, url in _releases("70-medium"):
        title = t.splitlines()[0]
        mo = _month_of(title, day) or _month_of(re.sub(r"\.\.\.$", "", title) + " " + day[:4], day)
        if not mo:
            mm = re.search(r"in (" + "|".join(MONTHS) + r")", t[:3000], re.I)
            if not mm:
                continue
            m_i = MONTHS.index(mm.group(1).lower()) + 1
            y = int(day[:4]) - (1 if m_i > int(day[5:7]) else 0)
            mo = f"{y}-{m_i:02d}"
        seen, falling = [], 0
        for i in [m.start() for m in re.finditer(r"\nBeijing\n", t)]:
            head = t[max(0, i - 1200):i].lower()
            if not re.search(r"newly|new commercial", head) or "second-hand" in head[-400:]:
                continue
            toks = [x.strip(" |\t") for x in t[i:i + 6000].splitlines()]
            toks = [x for x in toks if x]
            seen, falling, k = [], 0, 0
            while k + 3 < len(toks) and len(seen) < 70:
                name, nums = toks[k], toks[k + 1:k + 4]
                if re.fullmatch(r"[A-Za-z][A-Za-z .'’-]{1,30}", name) and all(re.fullmatch(r"\d{2,3}\.\d", x) for x in nums):
                    if name in seen:
                        break
                    seen.append(name)
                    falling += float(nums[0]) < 100
                    k += 4
                else:
                    k += 1
            if len(seen) == 70:
                break
        if len(seen) != 70:
            continue
        if mo not in out or day < out[mo]["decided"]:
            out[mo] = {"month": mo, "value": float(falling), "decided": day, "doc": url}
    return [out[k] for k in sorted(out)]


if __name__ == "__main__":
    a, b = iva(), city70_falling()
    print("iva", len(a), a[:2], a[-2:])
    print("city70", len(b), b[:2], b[-2:])
