#!/usr/bin/env python3
"""Reading rules for company events: what an SEC filing says, judged by fixed written patterns, never by a person or a model.

scripts/company_events.py decides which filings to read and what to show; this file only turns the text of one filing into
  - the part that belongs to one 8-K item, or the narrative of a late-filing notice (Form 12b-25),
  - for an exchange notice (item 3.01): a warning and its reason, or something else (a move the company chose, a deal),
  - whether a later filing states that the exchange has closed the matter,
  - for early repayment (item 2.04): a default or demand, or a redemption the company chose,
  - whether an amended report corrects financial statements, and
  - one sentence, quoted as filed.
Where a rule cannot decide, it returns None and the page shows only the official item title and the link.

  python scripts/company_text.py --selftest     # no network
"""
import datetime as dt, html, re, sys

MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"


# ------------------------------------------------------------------ text of one filing
PLAIN = {"\xa0": " ", "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2010": "-", "\u2011": "-", "\u200b": "", "\ufeff": "", "\xad": "", "\u00e2\u20ac\x9d": '"'}


def mend(m):
    """Three characters that are one UTF-8 character read as Windows text, as some filers' software writes them."""
    try:
        return m.group(0).encode("cp1252").decode("utf-8")
    except UnicodeError:
        return m.group(0)


def clean(raw):
    """HTML bytes -> plain text the way a browser shows it: one block per line, table cells apart, inline tags leave no gap."""
    t = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
    t = re.sub(r"(?is)<(script|style|ix:header)\b[^>]*>.*?</\1>|<!--.*?-->", " ", t)
    if re.search(r"(?i)<(?:p|div|br|td)\b", t):
        t = re.sub(r"[\r\n]+", " ", t)          # line breaks in HTML source mean nothing; blocks do
    t = re.sub(r"(?i)</?(?:p|div|tr|li|ul|ol|h[1-6]|table|hr|br|title|center|blockquote|pre)\b[^>]*>", "\n", t)
    t = re.sub(r"(?i)</?t[dh]\b[^>]*>", " ", t)
    t = re.sub("\u00e2\u20ac.|\u00c2[\xa0\xa7\xae]", mend, html.unescape(re.sub(r"(?s)<[^>]+>", "", t)))
    for a, b in PLAIN.items():
        t = t.replace(a, b)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return re.sub(r"\s*\n\s*", "\n", t).strip()


# a heading, not a cross-reference that happens to start a line ("as described under / Item 5.02 of this report")
HEAD = re.compile(r"(?im)^\W*item\s*(\d\.\d\d)\b(?!\W{0,3}(?:of\s+(?:this|the|our|its|form)|above|below|is\b|are\b|and\b|or\b|hereof|herein|hereto|to\s+(?:this|the)|in\s+(?:this|the)|on\s+(?:this|the)|with\s+respect|under\b))")


def section(text, item):
    """The text of one 8-K item, from its heading to the next item heading or the signature; "" when there is none."""
    heads = list(HEAD.finditer(text))
    for i, m in enumerate(heads):
        if m.group(1) != item:
            continue
        s = re.split(r"(?i)\nsignatures?\b", text[m.start():heads[i + 1].start() if i + 1 < len(heads) else len(text)])[0]
        if len(s) > 120:
            return s
    return ""


TITLES = {
    "1.03": r"bankruptcy\s+or\s+receivership", "1.05": r"material\s+cybersecurity\s+incidents?",
    "2.04": r"triggering\s+events?\s+that\s+accelerates?\s+or\s+increases?.{0,40}?direct\s+financial\s+obligations?(?:.{0,40}?off-?[\s¶]*balance\s+sheet\s+arrangements?(?:\s+of\s+(?:a|the)\s+registrant)?)?",
    "2.05": r"costs?\s+associated\s+with\s+exit\s+or\s+disposal\s+activit(?:ies|y)", "2.06": r"material\s+impairments?",
    "3.01": r"notice\s+of\s+delisting.{0,40}?failure\s+to\s+satisfy\s+(?:a\s+)?continued\s+listing\s+(?:rules?|standards?)(?:\s+or\s+(?:rules?|standards?))?(?:\W{0,4}(?:or\s+)?transfer\s+of\s+listing)?",
    "4.01": r"changes?\s+in\s+(?:the\s+)?(?:registrant|company|issuer)(?:'?s'?)?\s+certifying\s+(?:public\s+)?accountants?",
    "4.02": r"non-?\s?reliance\s+on\s+previously\s+issued\s+financial\s+statements?(?:.{0,30}?related\s+audit\s+report.{0,30}?interim\s+reviews?)?",
}


def flat(s):
    """Lines -> one line, with a mark (¶) after a heading, so that a heading is not read as the start of the next sentence. A
    heading is short or in title case; some filings put every printed line in a block of its own."""
    lines, out = [x.strip() for x in s.split("\n") if x.strip()], []
    for i, x in enumerate(lines):
        big = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*", x) if len(w) > 3]
        title = len(x) <= 45 or sum(w[0].isupper() for w in big) >= .8 * len(big)
        # a line in sentence case counts only between two finished sentences ("(a) Dismissal of independent accounting firm")
        title = title or (len(x) < 100 and i + 1 < len(lines) and (not out or re.search(r"(?:[.!?:;]|¶)$", out[-1])) and STARTS.match(lines[i + 1]))
        cut = x.count("(") > x.count(")") or re.search(r"(?i)\b(?:from|of|the|and|or|to|on|in|with|by|an?|for|that|as|at|its|our)$", x)
        head = len(x) < 160 and title and not cut and not re.search(r"[.!?:;,\"')]$", x) and i + 1 < len(lines) and re.match(r"[A-Z(\"]", lines[i + 1])
        out.append(x + (" ¶" if head else ""))
    return re.sub(r"\s+", " ", " ".join(out))


def body(text, item):
    """The item's own words on one line: section() without its heading. When the filing gives the item only by its title under
    a wrong number, the title is used; when the section only points to another item, that item's words follow."""
    s = section(text, item)
    if not s:
        m = re.search(r"(?is)\bitem\s*\d\.\d\d\W{0,6}" + TITLES[item], text)
        s = re.split(r"(?im)^\W*item\s*\d\.\d\d\b|\nsignatures?\b", text[m.end():])[0] if m else ""
    t = re.sub(r"(?is)^\W*(?:item\s*" + re.escape(item) + r"\W*)?(?:\(\w\)\W*)?(?:" + TITLES[item] + r")?[\s.;:)¶\-–—]*", "", flat(s))
    if len(t) < 700:
        for ref in re.findall(r"\b(\d\.\d\d)\b", t):
            if ref != item and re.search(r"(?i)incorporated|see\s+item|set forth|disclos|described", t):
                there, named = flat(section(text, ref)), re.search(r'(?i)\bunder\s+the\s+(?:sub-?)?(?:heading|caption)s?\s+"([^"]{6,120})"', t)
                at = there.find(named.group(1) + " ¶") if named else -1
                t += " ¶ " + re.sub(r"(?i)^\W*item\s*\d\.\d\d\W*", "", there[at + len(named.group(1)) + 2:] if at >= 0 else there)
    return t.strip()


# ------------------------------------------------------------------ sentences
ABBR = re.compile(r"(?:\b(?:Inc|Corp|Co|Cos|Ltd|No|Nos|Mr|Mrs|Ms|Dr|Jr|Sr|St|vs|approx|Bros|Messrs|Prof|Hon|Dept|Mfg|Intl|Assoc|Natl|Art|Sec|Ex|Reg|Esq|Ph\.D|i\.e|e\.g|a\.m|p\.m|[A-Z])|\b(?:[A-Z]\.)+[A-Z])\.[\"')]*$")
STARTS = re.compile(r"[\"'(]?(?:The|On|In|As|This|These|We|Our|Such|It|If|For|At|Additionally|Further|Furthermore|Pursuant|Following|During|Upon|Based|However|Accordingly|To|By|While|Under)\b")


def sentences(t):
    """Split running text into sentences without breaking at company suffixes and initials ('Inc. (the \"Company\")')."""
    t, out, at = re.sub(r"\s+", " ", t), [], 0
    for m in re.finditer(r"\s*¶\s*|(?<=[.!?])[\"')\]]*\s+(?=(?:\((?:[ivx]+|[a-z]|\d)\)\s*)?[\"'(\[]?[A-Z0-9])", t):
        head = t[at:m.start()]
        if "¶" not in m.group(0) and ABBR.search(t[at:m.end()].rstrip()) and not (STARTS.match(t[m.end():]) and not re.search(r"\b[A-Z]\.$", head)):
            continue
        out.append(t[at:m.end()])
        at = m.end()
    out.append(t[at:])
    return [s for s in (x.replace("¶", " ").strip() for x in out) if s]


# ------------------------------------------------------------------ exchange notices (item 3.01)
EXCH = r"(?:nasdaq|nyse|new york stock exchange|the exchange(?! act)|cboe|listing rule|listing standard|listing requirement|minimum bid|listed company manual|company guide)"
CURED = re.compile(
    r"(?i)\b(?:has|have|had)\s+(?:now\s+|since\s+|successfully\s+|officially\s+|formally\s+|therefore\s+|again\s+)?(?:regained|re-gained|achieved|evidenced|demonstrated|returned\s+to)\s+(?:full\s+)?compliance"
    r"|\bregained\s+(?:full\s+)?compliance\b|\breturned\s+to\s+compliance"
    r"|\b(?:is|was|are|were)\s+(?:now|again|back|once\s+again|currently)\s+in\s+(?:full\s+)?compliance"
    r"|\b(?:found|determined|confirmed|confirming|notified|notifying|advised|informed|concluded|stating|stated|indicating|indicated)\b[^.;]{0,160}?\b(?:is|are|was)\s+in\s+(?:full\s+)?compliance"
    r"|\b(?:found|determined|confirmed|confirming|concluded)\b[^.;]{0,120}?\bthe\s+company\s+(?:now\s+)?(?:complies|satisfies|meets)\b"
    r"|\b(?:determined|confirmed)\s+that\s+(?:(?!no\b|not\b|longer\b)[\w&,'-]+\s+){1,4}complies\b"
    r"|\bfound\s+(?:us|it|the\s+company)\s+(?:to\s+(?:be|have\s+been)\s+)?in\s+(?:full\s+)?compliance"
    r"|\bmatter\b(?:\s+(?:of|before|regarding|relating\s+to|concerning|with)\s+[^.;]{0,120}?)?\s+(?:is|was|has\s+been|had\s+been)\s+(?:now\s+|therefore\s+)?closed"
    r"|\b(?:is|was|are|were)\s+in\s+(?:full\s+)?compliance\s+with\s+all\s+(?:applicable\s+)?(?:\w+\s+){0,3}listing")
# words that make the statement a condition, a plan or a hope; dates ("from May 1 to May 14") are taken out first, or the month reads as "may"
COND = re.compile(r"(?i)\b(?:if|once|until|unless|whether|await\w*|pending|on\s+which|in the event|should|provided that|subject\s+to|will|would|must|may|can|could|at which time|not|neither|nor|never|without|ability|able|intends?|expects?|plans?|no assurance|does not|(?:from|on)\s+the\s+date|a\s+determination|in\s+support\s+of)\b")
# these do so only inside the clause of the verb: "upon transfer to the Capital Market, the Company regained compliance" is a fact
SOFT = re.compile(r"(?i)\b(?:when|before|prior\s+to|(?<!based\s)upon|to(?!\s+(?:the|its|our|us|an?|nasdaq|nyse)\b))\b")
CLAUSE = re.compile(r"(?i),\s+(?:the\s+(?:company|staff|panel|exchange)|we|it|nasdaq|(?:the\s+)?nyse)\b")
RANGE = re.compile(r"(?i)\b(?:(?:until|to|through|and|from|between)\s+)?" + MONTH + r"\s+\d{1,2}\b(?:\s*,\s*20\d\d)?")
OTHERS = re.compile(r"(?i)\b(?:all\s+other|every\s+other|other\s+(?:applicable\s+|initial\s+|continued\s+|nasdaq\s+|nyse\s+)*(?:listing|requirements|standards))\b")
PARTIAL = re.compile(r"(?i)\b(?:eligible|with\s+the\s+exception|except)\b")
# a listing rule under its short name, in a sentence that does not name the exchange again
SHORT = EXCH + r"|\bsection\s+(?:80[1-4]\.0|303a|1003)|\bthe\s+(?:staff|panel)\b|\bbid\s+price\s+(?:rule|requirement)|\bmv(?:ls|phs)\b|\bpublicly\s+held\s+shares|\bequity\s+(?:rule|requirement|standard)|\bperiodic\s+(?:filing|reporting)\s+(?:rule|requirement)"


def cured_all(text):
    """Every sentence in which a filing states, as done, that the company is back in compliance with a listing rule. A sentence
    that only says how or when that could happen, or that the *other* rules are met, does not count."""
    out = []
    for s in sentences(text):
        m = CURED.search(s)
        if not m or not re.search(r"\w", s[:m.start()]) or not re.search(r"(?i)" + SHORT, s) or PARTIAL.search(s) or re.search(r"(?i)forward-looking", s):
            continue                                          # no statement, or only a heading ("Regained Compliance with ...")
        rest = OTHERS.search(s[m.start():])
        if rest and reason(s[m.end():m.start() + rest.start()]) == "other":     # only the other rules are met; no rule is named before them
            continue
        verb = m.start() + max(0, len(m.group(0)) - 60)       # the clause right before the finished verb
        pre = RANGE.sub("", s[max(0, verb - 140):verb])[-90:].split(";")[-1]
        own = pre[max([c.start() for c in CLAUSE.finditer(pre)] or [0]):]
        if COND.search(pre) or SOFT.search(own) or re.search(r"(?i)\bnot\s+(?:yet\s+)?$|\b(?:has|had|have)\s+not\b", s[max(0, m.start() - 12):m.end()]):
            continue
        if re.search(r"(?i)\bbelie(?:ves?|ved|fs?)\b|\brisks?\s+that\b", s[:m.start()]):      # the company's own view, not a finding
            continue
        out.append(s)
    return out


NOTOK = (r"not\s+(?:currently\s+|presently\s+|then\s+|yet\s+|be\s+|been\s+)?in\s+(?:full\s+)?compliance|non-?\s?complian|no\s+longer\s+(?:in\s+compliance|compl|satisf|meets?|met|eligible|suitable)"
         r"|fail(?:ed|ure|s|ing)?\s+to\s+(?:comply|satisfy|maintain|timely|meet|hold|regain|file|pay)|deficien|did\s+not\s+(?:meet|satisfy|comply|regain|hold|maintain|timely)"
         r"|not\s+(?:satisf|meet|met|complian|comply|regained|maintained|complied)|does\s+not\s+(?:meet|satisfy|comply)|(?:below|less\s+than|under)\s+(?:the\s+)?(?:minimum|\$\s?\d|compliance|criteri|required|nasdaq|nyse|threshold)"
         r"|determin\w+\s+to\s+(?:delist|commence|suspend|deny|remove)|delisting\s+(?:determination|notice|proceeding)|proceedings?\s+to\s+(?:delist|suspend)|staff\s+(?:delisting\s+)?determination|suspen(?:d|ded|sion)\s+(?:of\s+)?trading|letter\s+of\s+reprimand|violat"
         r"|ceased\s+to\s+be\s+independent|(?:only|fewer\s+than|less\s+than)\s+(?:two|three|\w+)\s+(?:independent\s+)?(?:members|directors)|plan\s+to\s+regain\s+compliance|(?:extension|exception|additional)\b[^.]{0,160}\bto\s+(?:regain|evidence|demonstrate)\s+compliance|granted[^.]{0,160}\bto\s+(?:regain|evidence|demonstrate)\s+compliance|vacanc")
WARN = re.compile(r"(?i)" + NOTOK)
OWN = re.compile(r"(?i)\bvoluntar\w+|\b(?:transfer|move|switch|withdraw)\w*\s+(?:of\s+)?(?:the\s+|its\s+|our\s+)?(?:(?:stock\s+exchange|primary|principal|exchange|common\s+stock)\s+)*(?:listing|stock\s+exchange|common\s+stock|trading)|\bdual[- ]list|\bintention\s+to\s+(?:withdraw|delist|transfer)")
DEAL = re.compile(r"(?i)\bmerger\b|\beffective\s+time\b|business\s+combination|\bredemption\b|\bredeem|\bliquidat|\bdissol|tender\s+offer|plan\s+of\s+(?:conversion|arrangement)|\bexpir\w+\s+of\s+the\s+warrants")
MOVE = re.compile(r"(?i)\b(?:transfer|mov)\w*\s+[^.]{0,260}?\b(?:to|on)\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|texas\s+stock|txse|cboe)|\b(?:begin|commence|approved\s+for)\s+(?:trading|listing)\s+on\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|texas\s+stock|txse|cboe)|\blisted\s+(?:and\s+trad\w+\s+)?on\s+(?:the\s+)?(?:nyse|nasdaq)[^.]{0,60}\b(?:following|after|effective)")
REASONS = (   # tried in this order on the first warning sentence, then on all of them
    ("late", r"(?:timely\s+fil|(?:fail\w*|not|delay\w*|because)\b[^.]{0,60}\bfil(?:e|ed|ing)\b[^.]{0,120}(?:form\s+10-[kq]|periodic|annual\s+report|quarterly\s+report)|not\s+received\s+the\s+company's\s+form|delinquen\w*\s+(?:in\s+)?(?:\w+\s+){0,3}(?:fil|report|form|10-|annual\s+report|quarterly)|5250\s?\(c\)|802\.01\s?e|section\s+1007|periodic\s+(?:filing|reporting)\s+(?:rule|requirement))"),
    ("price", r"(?:bid[\s-]+price|\$\s?1\.00(?!\d|\s*(?:m|b)illion)|\$1(?![\d,.])(?!\s*(?:m|b)illion)|\$\s?0?\.10(?!\d)|average\s+closing\s+price|closing\s+price|5550\s?\(a\)\(2\)|5450\s?\(a\)\(1\)|802\.01\s?c|share\s+price|low\s+(?:selling\s+)?price|1003\s?\(f\)\(v\))"),
    ("size", r"(?:holders?'?s?'?\s+(?:equity|deficit)|market\s+(?:value|capitali[sz]ation)|mvls|mvphs|5550\s?\(b\)|5450\s?\(b\)|802\.01\s?[ab]\b|publicly\s+held|net\s+income\s+from\s+continuing|total\s+assets|round\s+lot|public\s+(?:share)?holders|public\s+float|1003\s?\(a\)|minimum\s+number\s+of|total\s+holders|\d+\s+holders|54\d\d\s?\(a\)\(2\)|\bequity\s+(?:rule|requirement|standard))"),
    ("board", r"(?:audit\s+committee|independent\s+directors?|to\s+be\s+independent|compensation\s+committee|nominating|56(?:05|15|20|35|40)|303a|annual\s+(?:meeting|stockholders|shareholders)|(?:share|stock)holder\s+approval)"),
)


def reason(*parts):
    """The first reason found, reading the narrowest part first."""
    for part in parts:
        for k, p in REASONS:
            if re.search(r"(?i)" + p, part):
                return k
    return "other"


DELIST = re.compile(r"(?i)\bdetermined\s+to\s+(?:delist|suspend|remove|commence\s+proceedings\s+to\s+(?:delist|suspend))|\bdetermination\b[^.]{0,90}?\bto\s+(?:delist|suspend|commence)|\bdetermined\s+that\b[^.]{0,160}?\b(?:will|should|shall|to)\s+be\s+(?:delisted|suspended|removed|scheduled\s+for\s+(?:delisting|suspension))|(?:\b(?:will|would)\s+(?:be\s+)?)?\bcommenc\w+\s+(?:delisting\s+)?proceedings\s+to\s+(?:delist|suspend)|\b(?:issued|received|provided)\b[^.]{0,120}\b(?:staff|delist\w*)\s+determination|\bsuspended\s+trading|\btrading\b[^.]{0,120}\b(?:was|were|has\s+been|had\s+been)\s+suspended")


def decided(x):
    """Does the sentence say that the exchange has decided to remove or suspend the shares, not only that it could?"""
    m = DELIST.search(x)
    return bool(m and not re.search(r"(?i)\b(?:if|would|will|may|could|previously)\b", RANGE.sub(" ", x[:m.start()])[-120:]))


DATE = re.compile(r"(?i)\b(" + MONTH + r")\s+(\d{1,2})\s*,\s*(20\d\d)")
MONTHS = {m: i + 1 for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"))}


def dates(t):
    out = []
    for m, d, y in DATE.findall(t):
        try:
            out.append(dt.date(int(y), MONTHS[m.lower()], int(d)).isoformat())
        except ValueError:
            pass
    return out


DAY = MONTH + r"\s+\d{1,2}\s*,\s*20\d\d"
SPAN = re.compile(r"(?i)\b(?:from|between)\s+" + DAY + r"\s*,?\s+(?:to|through|and|until)\s+" + DAY + r"|\b(?:ended|ending|subsequent\s+to|since|after|before|prior\s+to|until|through|by)\s+" + DAY)


def told_on(t):
    """The dates in a text that can be the day of what it tells: not the ends of a period, nor "after" or "until" a day."""
    return dates(SPAN.sub(" ", t))


MONTHLY = r"\b(?:in|during)\s+(" + MONTH + r")\s*,?\s+(20\d\d)"
OBJECT = re.compile(r"(?i);|,\s+(?:which|and\s+that|subject|but|provided|however|although|as|because|on\s+" + MONTH + r")\b|\b(?:but|because|after|following|based\s+(?:up)?on|since|subject\s+to|not|fail\w*|delist\w*)\b"
                    r"|\band\s+(?:separately|that|notified|informed|advised|determined|granted|stated|indicated|has|had|is|was|this|we|it|its|our|nasdaq|nyse|the\s+(?:matter|panel|staff|company|common|exchange))\b")


def told_day(x, m):
    """The day a back-in-compliance sentence gives for what it says, "2026-08" when it gives only the month, None when neither:
    the latest date before the verb ("on May 4 we did a reverse split and on May 29 we received notice"), a month at the very
    start, a date right after the verb, any other month."""
    pre, post = x[:m.end()], re.split(r",\s+On\s+(?=[A-Z])", x[m.end():])[0]
    if told_on(pre):
        return max(told_on(pre))
    months = lambda t: [f"{y}-{MONTHS[mo.lower()]:02d}" for mo, y in re.findall("(?i)" + MONTHLY, t)]
    if re.match(r"(?i)\W*" + MONTHLY[2:], x):
        return months(pre)[0]
    late = re.search(r"(?i)^(?:[^.;$]|\.(?=\d)){0,160}?(?:\b(?:on|as\s+of|effective)\s+" + DAY + "|" + MONTHLY + ")", post)
    if late:
        return (dates(late.group(0)) or months(late.group(0)))[0]
    return (months(pre) or [None])[0]


def rules_met(x, m, before):
    """The rules a back-in-compliance sentence is about: those named right after the verb (there can be two), else the first one
    named in the rest of the sentence, in the whole sentence or in the two sentences before it, else "any"."""
    after = x[m.start():]
    end = OBJECT.search(x, m.end())
    named = [k for k, p in REASONS if re.search(r"(?i)" + p, x[m.start():end.start() if end else len(x)])]
    if named:
        return named
    if reason(after, x) == "other" and re.search(r"(?i)\bfil(?:ing|ed)\b[^.]{0,80}\b10-[kq]\b", x):
        return ["late"]         # "based on the filing of the Form 10-Q, Nasdaq has determined that the Company complies"
    k = reason(after, x, *before[::-1])
    return ["any" if k == "other" else k]


def cures(text):
    """[(day, reason or "any", sentence)] for every finished back-in-compliance statement, once per rule it names. The day is
    the one the sentence gives, else the latest date in the two sentences before it, else None; a statement that only looks back
    ("previously") and gives no day is left out."""
    sen, out = sentences(text), []
    for i, x in enumerate(sen):
        if not cured_all(x):
            continue
        m, before = CURED.search(x), sen[max(0, i - 2):i]
        day = told_day(x, m)
        if not day and re.search(r"(?i)\bpreviously\b", x[:m.start()]):
            continue
        near = [d for y in before for d in told_on(y)]
        out += [(day or max(near, default=None), k, x) for k in rules_met(x, m, before)]
    return out


def cures_in(text):
    """cures() for a long report: only the parts of the text around a possible statement are split into sentences."""
    if len(text) < 60000:
        return cures(flat(text))
    out, end = [], -1
    for m in CURED.finditer(text):
        if m.start() < end:
            continue
        a, end = max(0, m.start() - 1500), m.end() + 600
        for c in cures(flat(text[a:end])):
            if c not in out:
                out.append(c)
    return out


PAPER = re.compile(r"(?i)\b(?:warrants?|notes|debentures|preferred\s+(?:stock|shares|securities)|rights|units)\b")
STOCK = re.compile(r"(?i)\bcommon\s+(?:stock|shares|units)|\bordinary\s+shares?|\bclass\s+[a-c]\b|\badss?\b|\b(?:its|company's|our|the)\s+(?:listed\s+)?(?:shares|stock|securities)\b")
BUYS = re.compile(r"(?i)\b(?:each|every)\s+(?:whole\s+)?warrant\b[^.;]{0,120}?\bshares?\b|\bexercis\w+\s+(?:for|to\s+purchase|into)\b[^.;]{0,80}?\bshares?\b(?:\s+of\s+(?:class\s+\w\s+)?common\s+stock)?")


def aside(told):
    """Is the notice only about warrants, notes, preferred shares, rights or units, not about the company's shares? The first
    sentence that reports it names such a paper and no share, once the share that a warrant buys is left out."""
    first = BUYS.sub(" ", told[0]) if told else ""
    return bool(PAPER.search(first) and not STOCK.search(first))


def listing(s):
    """What an item 3.01 section reports: {"warn": reason or None, "delist": the exchange has decided to remove or suspend the
    shares (an appeal may be running), "cured": [reasons], "leave": the company itself gives up its listing}. An exchange
    switch, a deal, a routine step or a notice that is only about warrants, notes or preferred shares gives nothing. One
    filing can close one matter and leave another open."""
    s = s[:7000]
    sen = sentences(s)
    s = re.sub(r"\s*¶\s*", " ", s)
    none = {"warn": None, "delist": False, "cured": [], "leave": False}
    warns = [x for x in sen if WARN.search(x) and not re.search(r"(?i)^\W*(?:if|there can be no assurance|although there)\b", x)]
    say = re.compile(r"(?i)\b(?:received|notified|notif(?:y|ying|ication)|notice|letter|determin\w+|informed|advised|provided|granted|accepted|remains\s+subject)\b")
    told = [x for x in warns if say.search(x)]
    chose = [x for x in sen[:4] if re.search(r"(?i)\bvoluntar\w+\s+(?:de-?\s?list|withdraw|remov|transfer)|\bvoluntary\s+(?:de-?\s?listing|withdrawal|transfer)|intention\s+to\s+(?:withdraw|de-?\s?list|transfer)", x)]
    if chose and (not told or sen.index(chose[0]) <= sen.index(told[0])):
        stock = re.search(r"(?i)common\s+(?:stock|shares|units)|class\s+a|ordinary\s+shares|\bits\s+(?:shares|stock|securities)", " ".join(chose))
        partly = re.search(r"(?i)\bsolely\b|\bonly\s+(?:the|its)\b", " ".join(chose))
        return {**none, "leave": bool(stock and not partly and not MOVE.search(s))}
    told_before = re.compile(r"(?i)^\W*(?:previously|as\s+disclosed)\b|\bas\s+previously\b|\bpreviously\b.{0,40}$")
    cured = [(d, k, x) for d, k, x in cures(s) if not told_before.search(x[:CURED.search(x).start()])]
    news = [(k, x) for _, k, x in cured]
    first = (told or warns or [""])[0]
    warn = reason(first, " ".join(told), " ".join(warns), " ".join(sen[:6])) if warns else None
    if news and warn:
        rest, day = s[s.find(news[0][1]) + len(news[0][1]):], cured[0][0] or ""
        # a notice told after the statement counts as a new one, unless it is the older letter that the statement answers
        new = re.compile(r"(?i)\breceived\s+(?:a|an|another)\b[^.]{0,200}?(?:notice|letter|notification)[^.]{0,400}?(?:" + NOTOK + r")|remains\s+subject\s+to\s+(?:a\s+)?grace\s+period")
        was = re.compile(r"(?i)\bprior\s+to\b|\bpreviously\b|\bhad\s+(?:previously\s+)?received\b|\bearlier\b")
        fresh = next((m for m in new.finditer(rest) if (lambda y: not was.search(y) and (dates(y) or ["9"])[0] >= day)(next((y for y in sentences(rest) if m.group(0)[:60] in y), m.group(0)))), None)
        # still open: a matter that no statement names, or a notice dated after a statement that opens with its own date
        older = lambda y, x: (dates(y[:60]) or ["9"])[0] < (dates(x) or [""])[0]
        left = [x for x in told if reason(x) != "other" and all(k not in ("any", reason(x)) or older(y, x) for k, y in news)]
        warn = reason(fresh.group(0) + rest[fresh.end():fresh.end() + 300], " ".join(told)) if fresh else reason(left[0], " ".join(left)) if left else None
    if warn and (aside(told) or not told and (DEAL.search(" ".join(sen[:3])) or any(OWN.search(x) for x in sen[:4]))):
        warn = None
    return {**none, "warn": warn, "delist": bool(warn and any(decided(x) for x in told)), "cured": [k for k, _ in news]}


# ------------------------------------------------------------------ late-filing notices (Form 12b-25)
def narrative(text):
    """Part III of a late-filing notice: the company's own words on why the report is late."""
    m = re.search(r"(?is)part\s*iii\W{0,12}\s*narrative", text)
    if not m:
        return ""
    t = re.split(r"(?i)\n\W*part\s*iv\b", text[m.end():])[0]
    t = flat(t)
    t = re.sub(r"(?is)^.{0,40}?state\s+below\s+in\s+reasonable\s+detail.{0,420}?(?:prescribed\s+(?:time\s+)?period|time\s+period)\W*", "", t)
    return re.sub(r"(?i)\(?\s*attach\s+(?:extra|additional)\s+sheets?[^.)]{0,30}[.)]*\W*", "", t, count=1).lstrip(" .:;-–—\u2610\u2612").rstrip(" \u2610\u2612")


# ------------------------------------------------------------------ debt (item 2.04) and amended reports
DEFAULT = re.compile(r"(?i)event\s+of\s+default|events\s+of\s+default|\bdefault(?:ed|s)?\b|accelerat(?!\w*\s+(?:purchase|filer|vest))|declar\w+\s+[^.]{0,80}due\s+and\s+payable|immediately\s+due\s+and\s+payable|demand\w*\s+(?:for\s+)?(?:re)?payment|fail\w*\s+to\s+(?:pay|make|repay)|breach|forbear|foreclos|non-?payment|cross-default|margin\s+call|amortization\s+event|trigger\s+event|early\s+amortization|notice\s+of\s+acceleration")
REDEEM = re.compile(r"(?i)\bredemption\b|\bredeem|\bprepay|\brepaid\s+in\s+full|\bvoluntar\w+\s+(?:re)?pa|\bpayoff|\bconversion\s+(?:right|rate|period)|\bconvertible\b[^.]{0,120}\bconver(?:t|sion)|\bterminat\w+\s+[^.]{0,60}credit\s+(?:agreement|facility)")


def debt(s):
    """Item 2.04: "default" for a default, a demand or an acceleration by the lender; "own" for a redemption, prepayment or
    conversion that the company or the bond terms brought about, and when the text names neither."""
    sen = sentences(re.sub(r"(?i)" + TITLES["2.04"], " ", s))
    could = re.compile(r"(?i)\b(?:if|upon|unless|may|could|would|customary|certain\s+events|other\s+events)\b[^.]{0,120}(?:default|accelerat)|\b(?:provides?|contains?|includes?)\s+(?:for\s+)?(?:certain\s+|customary\s+)?events?\s+of\s+default")
    done = re.compile(r"(?i)constitut|occurr|receiv|notice|notif|\bfail|declared|accelerated|demanded|forbear|alleg|assert|trigger|did\s+not\s+(?:make|pay)|non-?payment")
    bad = [i for i, x in enumerate(sen) if DEFAULT.search(x) and done.search(x) and not could.search(x)]
    own = [i for i, x in enumerate(sen) if REDEEM.search(x) and not re.search(r"(?i)\bdid\s+not\b|\bfail|\bdefault|\bunable\b", x)]
    return "default" if bad and not (own and own[0] < bad[0] and re.search(r"(?i)redemption|redeem", sen[own[0]])) else "own"


def restates(text):
    """Does an amended report (10-K/A, 10-Q/A) carry corrected financial statements? False for one that only adds Part III,
    exhibits, a signature or fixes typing errors."""
    if not re.search(r"(?i)\brestat", text):
        return False
    m = re.search(r"(?i)explanatory\s+note", text)
    note = text[m.start():m.start() + 6000] if m else text[:9000]
    if re.search(r"(?i)\bno\s+financial\s+statements\s+(?:have\s+been|are|were)\s+included|(?:does|do)\s+not\s+(?:contain|include)\s+(?:any\s+)?financial\s+statements", note):
        return False
    if re.search(r"(?i)\brestat(?:e|ed|ing|ement|ements)\b", re.sub(r"(?i)amend\w*\s+and\s+restat\w+", " ", note)):
        return True
    return not re.search(r"(?is)\b(?:sole|only|solely)\s+(?:purpose|to)\b.{0,500}?(?:part\s+iii|exhibit|signature|typographical|consent|certification|xbrl)", note)


# ------------------------------------------------------------------ one sentence, as filed
SKIP = re.compile(r"(?i)forward-looking|subject\s+to\s+change|risks\s+and\s+uncertainties|incorporated\s+(?:herein\s+|by\s+|into)|safe\s+harbor|private\s+securities\s+litigation|copy\s+of\s+(?:the|such|this|which)|furnished\s+(?:as|here)|attached\s+(?:hereto\s+)?as\s+exhibit|qualified\s+in\s+its\s+entirety|exhibit\s+(?:no\.?\s*)?\d+\.\d|shall\s+not\s+be\s+deemed|capitalized\s+terms|check\s+mark|https?:|\badditional\s+information|\b(?:may|can)\s+be\s+(?:found|obtained)|\bavailable\s+(?:at|free|on)\b")
CAUSE = r"\b(?:because|due\s+(?:primarily\s+|mainly\s+|in\s+part\s+)?to|as\s+a\s+result\s+of|result\s+of|attributable\s+to|in\s+light\s+of|owing\s+to|resulting\s+from|caused\s+by)\b(?!\s+(?:unreasonable|the\s+(?:foregoing|above)))"
# not a sentence that only says what would happen, or what the rule says
NOIF = r"^(?!\W*(?:if|to\s+the\s+extent|unless|notwithstanding)\b)(?!.*\b(?:states?|provides?)\s+that,?\s+(?:if|to\s+the\s+extent)\b)(?!.*\b(?:may|would|will|can)\s+(?:not\s+|also\s+)?(?:appeal|be\s+(?:required|permitted|eligible)|request)\b)"
PICK = {   # tried in order; the first sentence that matches is quoted
    "late": (r"^(?=.*\b(?:additional\s+time|more\s+time|delay\w*|unable|(?:not|n't)\s+(?:\w+\s+)?(?:be\s+|been\s+)?(?:able|complete\w*|file\w*|finali[sz]ed?)|could\s+not)\b).*?" + CAUSE,
             CAUSE,
             r"\b(?:additional\s+time|more\s+time|requires?|needs?|complet\w+|finaliz\w+|process\s+of|review|audit|restat\w+)\b(?!.*without\s+unreasonable)",
             r"\b(?:unable|not\s+(?:been\s+)?able|delay|could\s+not|has\s+not|complet|not\s+be\s+filed)"),
    "nonreliance": (r"(?:\berrors?\b|misstat|misclassif|incorrect|overstat|understat|should\s+have\s+been|improper|irregularit)(?=.*(?:relat|due|result|because|identif|\bin\b|\bof\b))", r"(?:no\s+longer|not)\s+be\s+relied", r"restat"),
    "auditor": (r"^(?=.*(?:\d{4}|effective|company|registrant)).*?\b(?:dismiss|resign|declin\w+\s+to\s+stand|terminat|ceased|will\s+not\s+stand)", r"\b(?:engag|appoint|select|approved)(?=.*(?:\d{4}|company|registrant))"),
    "listing": (NOIF + r"(?!.*\b(?:such|this|its|the\s+resulting)\s+non-?\s?compliance)(?=.*\b(?:receiv|notif|determin|inform|advis|grant|den(?:y|ied))\w*\b)(?=.*(?:nasdaq|nyse|new\s+york\s+stock|exchange|staff|panel)).*?(?:" + NOTOK + r")",
                NOIF + r".*?(?:" + NOTOK + r")(?=.*(?:nasdaq|nyse|new\s+york\s+stock|rule|standard|require|section))", NOTOK),
    "leave": (r"voluntar\w+\s+(?:de-?\s?list|withdraw|remov|transfer)|voluntary\s+(?:de-?\s?listing|withdrawal)|intention\s+to\s+(?:withdraw|de-?\s?list)",),
    "default": (DEFAULT.pattern[4:],),
    "bankruptcy": (r"(?:chapter\s+(?:7|11|15)|bankruptcy\s+code|petition|receiver|assignment\s+for\s+the\s+benefit|insolvency|confirm\w+\s+(?:the\s+)?plan|effective\s+date\s+of\s+the\s+plan)",),
    "cyber": (r"(?:unauthori[sz]ed|cyber|ransomware|intrusion|threat\s+actor|security\s+incident)",),
    "restructuring": (r"(?:approv|commit|announc|adopt|initiat|implement|determin|began|commenc)\w*\b(?=.*(?:restructur|workforce|reduc|clos|exit|plan|layoff|cease|wind|consolidat|dispos|discontinu))", r"(?:restructur|workforce|clos|exit|cease|wind)"),
    "impairment": (r"impairment(?=.*(?:\$|million|billion|conclu|determin|expect|record))", r"impair|write-?\s?(?:down|off)"),
}
EFFECT = re.compile(r"(?i)\b(?:no|not\s+(?:expected\s+to\s+)?have\s+an?y?|not)\s+(?:\w+\s+){0,2}(?:impact|effect|change)\b|\bhas\s+the\s+effect\s+of\b|\b(?:revenues?|net\s+(?:loss|income)|expenses)\s+(?:\w+\s+){0,4}(?:increased|decreased)\b")   # talk of results, not of the delay
AGREED = re.compile(r"(?i)\bneither\b|\bdisagreements?\b|\bconsult|\badverse\s+opinion|\bnot\s+advised\b")   # the routine paragraphs around an auditor change
SOOTHE = re.compile(r"(?i)\b(?:does|did|do|has|have|will|is|are|was|were)\s+not\b|\bno\s+(?:material\s+)?(?:impact|effect|change)|\bremains?\s+(?:committed|confident)")
LIMIT = 420


def quote(kind, words, first=()):
    """One sentence of the filing that names the event, unchanged except that spaces are joined and a long one is cut at a word
    with an ellipsis. None when no sentence fits. first: tests that a sentence should also pass, tried in order before going
    without (an exchange notice about two rules is quoted where it names the rule shown)."""
    sen = [x for x in sentences(words) if len(x) >= 40 and re.search(r"[a-z]{2,}\s", x)]
    for i, pat, also in [(0, PICK[kind][0], f) for f in first] + [(i, p, lambda x: True) for i, p in enumerate(PICK[kind])]:
        for x in sen[:40]:
            if not also(x):
                continue
            if SKIP.search(x) or not re.search(r"(?i)" + pat, x):
                continue
            if (kind == "late" and i < 2 and EFFECT.search(x)) or (kind == "auditor" and AGREED.search(x)):
                continue
            if i == 0 and kind in ("nonreliance", "default", "cyber", "restructuring", "impairment") and SOOTHE.search(x):
                continue      # a sentence that plays the event down is not the one that reports it
            x = re.sub(r"^\W+(?=[A-Z\"(])", "", x)
            return x if len(x) <= LIMIT else x[:LIMIT].rsplit(" ", 1)[0].rstrip(" ,;:(") + " …"
    return None


RETOLD = re.compile(r"(?i)\bpreviously\b|\bas\s+(?:disclosed|reported|announced)\b")
STEPS = re.compile(r"(?i)\bpress\s+release\b|\bappealed\b|\bintends?\s+to\s+(?:cure|regain)|\bsubmitted\b|\bdescribed\s+(?:above|below)")


def notice(words, warn, delist):
    """The sentence quoted for an exchange notice: one that names the reason shown and, for a delisting, the decision. If that
    sentence retells an earlier notice, the one with the latest day is taken instead, unless it names another reason."""
    same = lambda x: reason(x) == warn
    q = quote("listing", words, (lambda x: decided(x) and same(x), decided, same) if delist else (same,))
    day = lambda x: (told_on(x[:90]) or [""])[0]
    bare = lambda x: reason(re.sub(r'\([^()]*"[^()]*\)', " ", x))        # without the short names a sentence defines
    fits = lambda x: (re.search(r"(?i)" + PICK["listing"][0], x) and bare(x) in (warn, "other") and (decided(x) or not delist)
                      and not cured_all(x) and not STEPS.search(x))
    last = max((day(x) for x in sentences(words)[:40] if fits(x)), default="")
    old = q and (day(q) and last and dt.date.fromisoformat(last) - dt.date.fromisoformat(day(q)) > dt.timedelta(7) or last and RETOLD.search(q[:120]))
    return quote("listing", words, (lambda x: day(x) == last and fits(x),)) if old else q


# ------------------------------------------------------------------ self-test: short passages from real filings, each one a trap met while the rules were written
def selftest():
    w = lambda s: (lambda f: (f["warn"], f["delist"], f["cured"], f["leave"]))(listing(flat(s)))
    price = "On July 21, 2026, GoPro, Inc. (the \"Company\") received a notice from The Nasdaq Stock Market (\"Nasdaq\") that the Company is not in compliance with Nasdaq's Listing Rule 5450(a)(1), as the minimum bid price of the Company's Class A Common Stock has been below $1.00 per share for thirty (30) consecutive business days."
    assert w(price) == ("price", False, [], False)
    assert w("On April 15, 2026, the Company received a notice from The Nasdaq Stock Market LLC (\"Nasdaq\") notifying the Company that, as a result of the Company's delay in filing its FY2025 Form 10-K, the Company is not currently in compliance with Nasdaq Listing Rule 5250(c)(1), which requires companies to timely file all required periodic reports with the SEC.")[0] == "late"
    assert w("On August 24, 2026, Socket Mobile, Inc. received a letter from Nasdaq notifying the Company that it no longer complies with Nasdaq Listing Rule 5550(b)(1), which requires companies to maintain stockholders' equity of at least $2.5 million.")[0] == "size"
    assert w("On March 24, 2026, The Trade Desk, Inc. notified The Nasdaq Stock Market LLC (\"Nasdaq\") that due to Kathryn E. Falberg's resignation from the Company's board of directors, the Company was not in compliance with Nasdaq Listing Rules 5605(c)(2)(A) and 5605(d)(2)(A).")[0] == "board"
    # a move the company chose is no warning; giving up the listing is a fact of its own
    assert w("On October 26, 2026, the Board of Directors of General Motors Company authorized the Company to voluntarily withdraw the listing of its common stock from the New York Stock Exchange (\"NYSE\") and transfer the listing of the Common Stock to the Nasdaq Global Select Market.") == (None, False, [], False)
    assert w("On October 27, 2026, Socket Mobile, Inc. delivered written notice to Nasdaq of the Company's intention to voluntarily withdraw its common stock from listing on The Nasdaq Capital Market. As previously disclosed, the Company received a notification from Nasdaq on August 24, 2026, indicating that the Company no longer satisfied the minimum stockholders' equity requirement.")[3]
    # the exchange has decided, not merely warned; a hypothetical delisting is not a decision
    assert w("On February 12, 2026, the Staff notified the Company that, based upon the Company's continued non-compliance with the Equity Rule, the Staff had determined to delist the Company's securities from Nasdaq unless the Company timely requests a hearing.")[1]
    assert not w(price + " If the Company does not regain compliance, Nasdaq will provide notice that its securities will be subject to delisting.")[1]
    assert w("On May 6, 2026, Allied Gaming (the \"Company\") received a notice from the staff of Nasdaq notifying the Company that the Staff has determined that the Company's Common Stock will be scheduled for delisting from The Nasdaq Global Market because the bid price has not met the minimum of $1.00.")[1]
    assert w("On December 1, 2026, the NYSE notified AMZE Inc. that, because the average closing price was below $1.00, it would be commencing proceedings to delist the common stock.")[1]
    assert w("On January 5, 2026, TruGolf Holdings, Inc. (the \"Company\") received a delinquency notification letter from Nasdaq due to the Company's non-compliance with Nasdaq Listing Rule 5620(a) as a result of the Company's failure to hold an annual meeting of shareholders.")[0] == "board"
    # only warrants or notes, not the shares
    assert w("On October 21, 2026, the NYSE notified Eve Holding, Inc. (the \"Company\") that the NYSE has determined to (a) commence proceedings to delist the Company's public warrants (the \"Warrants\"), and (b) immediately suspend trading in the Warrants due to \"abnormally low selling price\" levels. Trading in the Company's common stock will be unaffected.") == (None, False, [], False)
    assert w("On August 7, 2026, the NYSE notified BlackSky (the \"Company\") that it has determined to commence proceedings to delist the Company's warrants, exercisable for shares of Class A common stock at an exercise price of $92.00 per share.")[0] is None
    assert w("On January 20, 2026, 60 Degrees Pharmaceuticals, Inc. (the \"Company\") received a written notice from Nasdaq indicating that Nasdaq staff has determined to delist the Company's common stock and warrants because of the minimum bid price rule.")[:2] == ("price", True)
    # one matter closed, another left open
    assert w("On June 1, 2026, the Company received notice from Nasdaq that it has regained compliance with the stockholders' equity requirement in Nasdaq Listing Rule 5550(b)(1). On June 1, 2026, the Company received a letter from Nasdaq granting the Company an additional 180-day period to regain compliance with Nasdaq's minimum $1.00 bid price requirement.") == ("price", False, ["size"], False)

    # an older matter closed, a newer notice for the next report
    assert w("On June 1, 2026, the Company received a notice from Nasdaq that, as a result of the Company's delay in filing its 1Q2026 10-Q, the Company is not currently in compliance with Nasdaq Listing Rule 5250(c)(1). On May 29, 2026, Nasdaq delivered a notice indicating that as a result of the filing of the 2025 10-K on May 19, 2026, the Company returned to compliance with the Rule.")[0] == "late"
    assert w("On August 26, 2026, Profusa, Inc. received a letter (the \"Determination Letter\") from Nasdaq that the Company had fewer than the 500,000 publicly held shares required under Nasdaq Listing Rule 5550(a)(4). The Determination Letter further stated that, based on correspondence on August 21, 2026, Nasdaq determined that the Company complies with the Publicly Held Shares Requirement.") == (None, False, ["size"], False)

    assert w("On March 16, 2026, Incannex Healthcare Inc. (the \"Company\") received a letter from Nasdaq notifying the Company that the bid price deficiency under Nasdaq Listing Rule 5550(a)(2), which the Company previously reported on in its Current Report on Form 8-K filed on April 23, 2025, has been cured, and that the Company is now in compliance with the Minimum Bid Price Rule.") == (None, False, ["price"], False)
    # the older letter that a statement answers is told after it: closed, not a new warning
    assert w("On October 23, 2026, Medicus Pharma Ltd. (the \"Company\") received written notice from Nasdaq notifying the Company that it had regained compliance with the $1.00 minimum bid price requirement, and that the matter was now closed. On October 20, 2026, the Company received a delisting determination letter from Nasdaq indicating that the Company had not regained compliance with the Minimum Bid Price Requirement and that Nasdaq had determined to delist the Company's common shares.") == (None, False, ["price"], False)
    assert w("On October 19, 2026, the Company received written notice from Nasdaq. Accordingly, the Company has regained compliance with the Minimum Bid Price Requirement of Nasdaq. Prior to receiving the Compliance Notice, the Company received a determination letter from the Staff notifying the Company that it had not regained compliance with the Minimum Bid Price.") == (None, False, ["price"], False)

    c = lambda s: [(d, k) for d, k, _ in cures(flat(s))]
    assert c("On May 14, 2026, Nasdaq notified the Company that, because the closing bid price was at least $1.00 from May 1, 2026 to May 14, 2026, the Company has regained compliance with Listing Rule 5550(a)(2) and the matter is now closed.") == [("2026-05-14", "price")]
    assert c("On April 21, 2026, the Company was formally notified that the Nasdaq Hearings Panel determined that the Company has regained compliance with the stockholders' equity requirement.") == [("2026-04-21", "size")]
    assert c("On June 12, 2026, the Company received a letter of compliance from Nasdaq stating that, having filed its Form 10-Q, the Staff has determined that Laser Photonics complies with the periodic filing requirement under Listing Rule 5250(c)(1) and that the matter of non-compliance addressed in its notice was now closed.") == [("2026-06-12", "late")]
    assert c("The Staff Determination relates solely to the Bid Price Requirement; on October 20, 2026, the Staff of Nasdaq notified the Company that it had regained compliance with the minimum stockholders' equity requirement.") == [("2026-10-20", "size")]
    two = ("On September 16, 2026, the Company received a notice from Nasdaq that, based on the September 14, 2026, filing of the June 30 Form 10-Q, Nasdaq has determined that the Company complies with the Nasdaq Listing Rule, and the matter is closed. "
           "On September 16, 2026, the Company received a notice from Nasdaq that it is no longer in compliance with the minimum stockholders' equity requirement of Nasdaq Listing Rule 5550(b)(1).")
    assert c(two) == [("2026-09-16", "late")] and w(two) == ("size", False, ["late"], False)
    for no in ("On April 20, 2026, Nasdaq has determined that the Company no longer complies with the filing requirement in Nasdaq Listing Rule 5250(c)(1).",
               "The Company believes that as a result of the appointment of Mr. DeLucchi to the Audit Committee, the Company has regained compliance with Nasdaq Listing Rule 5605.",
               "If the closing bid price is at least $1.00, Nasdaq will provide written confirmation that the Company has regained compliance with the rule.",
               "The Company is in compliance with all other Nasdaq listing standards.", "The Company has not regained compliance with Nasdaq Listing Rule 5550(a)(2).",
               "The Company awaits Nasdaq's confirmation that it has regained compliance.", "Nasdaq may require ten consecutive business days before determining that the Company has regained compliance."):
        assert not c(no), no
    # other ways to say that a matter is over: the rule's short name, "found us in compliance", "the matter before the Panel has been closed"
    assert c("On May 21, 2026, we received a written notice from the Staff stating that, from May 7, 2026 to May 20, 2026, the market value of our listed securities was $50,000,000 or greater, and accordingly, we have regained compliance with the MVLS Requirement and the matter was closed.") == [("2026-05-21", "size")]
    assert c("Following the hearing, on October 26, 2026, we received a letter from Nasdaq notifying us that, based on the $6.0 million we raised, the Panel found us in compliance with the stockholders' equity requirement in Nasdaq Listing Rule 5550(b)(1).") == [("2026-10-26", "size")]
    assert c("The securities resume trading on March 11, 2026, and the previously disclosed listing matter before the Nasdaq Hearings Panel (the \"Panel\") has been closed.") == [("2026-03-11", "any")]
    assert c("On August 31, 2026, the Company received a letter from the Staff stating that, based on the Form 10-Q for the quarter ended June 30, 2026, and the Company's submissions to the Staff, the Staff determined that the Company complies with the minimum stockholders' equity requirement under Nasdaq Listing Rule 5550(b)(1).") == [("2026-08-31", "size")]
    assert c("On April 21, 2026, the Panel determined that the Company has regained compliance with the stockholders' equity requirement in Nasdaq Listing Rule 5550(b)(2) and has otherwise evidenced compliance with all other applicable criteria for continued listing.") == [("2026-04-21", "size")]
    # two rules in one sentence, but not the rule that the same letter still holds against the company
    assert c("On September 11, 2026, Nasdaq confirmed that Celularity has regained compliance with the minimum bid price requirement under Listing Rule 5550(a)(2) and the minimum market value of listed securities requirement under Listing Rule 5550(b)(2).") == [("2026-09-11", "price"), ("2026-09-11", "size")]
    assert c("On August 27, 2026, Nasdaq confirmed that the Company had regained compliance with the Minimum Bid Price Requirement and separately notified the Company of the Staff's determination to delist its common stock for failure to satisfy the MVLS Requirement.") == [("2026-08-27", "price")]
    # the day of the statement, not the ends of a period, an older notice or the next sentence run on
    assert c("On April 24, 2026, the Company received a letter from Nasdaq. For 10 consecutive business days, from April 10, 2026, to April 23, 2026, the Company's MVPHS has been $15,000,000 or greater, and, as a result, the Company has regained compliance with the Rule.") == [("2026-04-24", "size")]
    assert c("We previously received a notice relating to Nasdaq's minimum bid price requirement in March 2025 and regained compliance in September 2025.") == [("2025-09", "price")]
    assert c("On May 4, 2026, we effected the Reverse Stock Split and on May 29, 2026, we received notice from Nasdaq that we have regained compliance with the Bid Price Rule.") == [("2026-05-29", "price")]
    assert c("Subsequent to March 31, 2026, we regained compliance with the MVPHS Requirement.") == [(None, "size")]
    assert c("On October 14, 2025, a hearing was held. Nasdaq subsequently confirmed that the Company had regained compliance with its deficiencies, On February 18, 2026, the Company received a notice that its MVLS had closed below the minimum.")[0][0] == "2025-10-14"
    assert not c("Although we previously regained compliance with the Nasdaq minimum bid price requirement, there is no guarantee that we will remain in compliance.")
    for no in ("As of June 17, 2026, the Company had neither regained compliance with the Bid Price Rule nor met the condition for an extension.",
               "The compliance period expired on July 27, 2026 without the Company having regained compliance with the Bid Price Rule.",
               "The Company submits this report to the Panel in support of a determination that the Company has regained compliance with the Stockholders' Equity Requirement.",
               "The Company will be subject to a Mandatory Panel Monitor for one year from the date the Nasdaq staff confirms the Company has regained compliance with the Bid Price Rule.",
               "There is a risk that the Panel disagrees with our belief that we have regained compliance with the equity rule.", "Regained Compliance with the Stockholders' Equity Requirement",
               "The Board determined that the Company meets the definition of a \"shell company\" under Rule 12b-2 of the Exchange Act."):
        assert not c(no), no
    # one million dollars of publicly held shares is not the one-dollar price rule
    assert w("On December 11, 2026, the Company received a notice from Nasdaq indicating that the Company no longer meets the requirement under Nasdaq Listing Rule 5550(a)(5) to maintain a minimum MVPHS of $1,000,000.")[0] == "size"

    long = "x y. " * 20000 + "On May 14, 2026, Nasdaq confirmed that the Company has regained compliance with the minimum bid price requirement. " + "x y. " * 20000
    assert [(d, k) for d, k, _ in cures_in(long)] == [("2026-05-14", "price")]

    # text as a browser shows it: letters split over inline tags, cells apart, broken encodings mended
    assert clean(b"<p><font>V</font><font>eritone, Inc.</font></p><table><tr><td>Item 3.01</td><td>Notice</td></tr></table><p>Form 8&acirc;&#128;&#145;K, &acirc;&#128;&#156;as is&acirc;&#128;&#157;, Form 10\xe2\x80\x91Q</p>") == 'Veritone, Inc.\nItem 3.01 Notice\nForm 8-K, "as is", Form 10-Q'
    # the item's own words: headings, cross-references, wrong numbers, HTML line breaks
    doc = clean(b"<p>Item 3.01 Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard; Transfer of Listing.</p><p>The words\nof the first item, as described under</p><p>Item 5.02 of this report, go on for a while so that the section is long enough to count.</p><p>Item 9.01 Exhibits</p><p>none</p>")
    assert body(doc, "3.01").startswith("The words of the first item") and "long enough" in body(doc, "3.01") and "none" not in body(doc, "3.01") and body(doc, "4.01") == ""
    assert sentences('Acme, Inc. (the "Company") met Mr. J. Smith on May 1. The next day it left. U.S. sales rose.') == ['Acme, Inc. (the "Company") met Mr. J. Smith on May 1.', "The next day it left.", "U.S. sales rose."]

    # early repayment: a default or a demand, not a redemption the company chose or a contract's boilerplate
    assert debt("On March 2, 2026, the Company received a notice of default from the lender declaring all amounts immediately due and payable.") == "default"
    assert debt("The Company did not make the interest payment due on May 1, 2026. The failure constitutes an event of default under the Indenture.") == "default"
    assert debt("On March 2, 2026, the Company issued a notice of redemption for all of its 5.375% Senior Notes due 2027.") == "own"
    assert debt("The New Credit Agreement provides for events of default, which include, among others, nonpayment of principal or interest when due.") == "own"

    # amended reports: corrected figures, or only Part III, an exhibit or a typing error
    assert restates("Explanatory Note. This Amendment No. 1 on Form 10-K/A restates our consolidated financial statements for the year ended December 31, 2025.")
    assert not restates("Explanatory Note. The purpose of this Amendment is solely to disclose the information required in Part III. The amended and restated bylaws are unchanged.")
    assert not restates("Explanatory Note. This Amendment is filed to include Part III and contains no restatement. No financial statements have been included in this Amendment.")

    # one sentence, as filed
    nt = clean(b"<p>PART III - NARRATIVE</p><p>State below in reasonable detail why Forms 10-K, 10-Q or the transition report could not be filed within the prescribed time period.</p><p>The Company is unable to file its Form 10-Q within the prescribed time period without unreasonable effort or expense. The delay is due to the time needed to complete the restatement of prior periods.</p><p>PART IV - OTHER INFORMATION</p>")
    assert quote("late", narrative(nt)) == "The delay is due to the time needed to complete the restatement of prior periods."
    assert quote("nonreliance", 'On May 1, 2026, the Audit Committee concluded that the financial statements should no longer be relied upon. The errors relate to the misclassification of cash and the timing of revenue.').startswith("The errors relate")
    assert quote("impairment", "The Company does not expect the impairment to result in future cash expenditures. The Company concluded that a non-cash impairment charge of $12 million was required.").startswith("The Company concluded")
    assert quote("listing", 'The Low Priced Stock Rule states that if a stock trades below $1.00, the issuer is not in compliance with Nasdaq rules. ' + price).startswith("On July 21, 2026, GoPro")
    assert body("Item 3.01 Notice of Delisting or Failure to Satisfy Continued Listing Rules or Standards; Transfer of Listing.\n" + price, "3.01").startswith("On July 21")
    both = "On June 17, 2026, the Panel granted the Company an exception to regain compliance with the minimum bid price requirement of Nasdaq. On September 2, 2026, the Staff notified the Company that it no longer meets the 500,000 publicly held shares required by Nasdaq."
    assert quote("listing", both).startswith("On June 17") and quote("listing", both, (lambda x: reason(x) == "size",)).startswith("On September 2") and quote("listing", both, (lambda x: False,)).startswith("On June 17")
    # the new notice, not the earlier one that the same filing retells
    again = "As previously reported, on July 1, 2025, the Company received a letter from Nasdaq notifying the Company that its bid price was below $1.00 and that it was not in compliance with Rule 5550(a)(2). On December 30, 2025, the Company received written notification from Nasdaq granting a 180-day extension to regain compliance with the Bid Price Rule."
    assert notice(again, "price", False).startswith("On December 30, 2025") and notice(price, "price", False).startswith("On July 21, 2026, GoPro")
    cut = quote("listing", price.replace("for thirty (30) consecutive business days.", "for thirty (30) consecutive business days, " + "and so on, " * 40 + "."))
    assert cut.endswith(" …") and len(cut) <= LIMIT + 2 and quote("cyber", "Nothing here.") is None
    print("company text selftest passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        sys.exit(__doc__)
