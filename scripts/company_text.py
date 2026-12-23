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
import datetime as dt, html, json, re, sys
from pathlib import Path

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
HEAD = re.compile(r"(?im)^\W*item[\s.:]*(\d\.\d\d)\b(?!\W{0,3}(?:of\s+(?:this|the|our|its|form)|above|below|is\b|are\b|and\b|or\b|hereof|herein|hereto|to\s+(?:this|the)|in\s+(?:this|the)|on\s+(?:this|the)|with\s+respect|under\b))")


def section(text, item):
    """The text of one 8-K item, from its heading to the next item heading or the signature; "" when there is none. A heading with
    no words of its own (one in a list of contents) is passed over; when headings stand one under the other ("Item 3.01 ... / Item
    8.01 Other Events"), they share the text after the last of them."""
    heads = list(HEAD.finditer(text))
    ends = [m.start() for m in heads[1:]] + [len(text)]
    part = lambda i, n: re.split(r"(?i)\nsignatures?\b", text[heads[i].start():ends[n]])[0]
    mine = [i for i, m in enumerate(heads) if m.group(1) == item]
    own = [(len(bare(part(i, i), item)), i) for i in mine]
    for least in (60, 3):
        for n, i in own:
            if n >= least:
                return part(i, i)
    for i in mine[-1:]:
        for n in range(i + 1, len(heads)):
            if len(part(n, n)) > 120:
                return part(i, n)
    return ""


TITLES = {
    "1.03": r"bankruptcy\s+or\s+receivership", "1.05": r"material\s+cybersecurity\s+incidents?",
    "2.04": r"triggering\s+events?\s+that\s+accelerates?\s+or\s+increases?.{0,40}?direct\s+financial\s+obligations?(?:.{0,40}?off-?[\s¶]*balance\s+sheet\s+arrangements?(?:\s+of\s+(?:a|the)\s+registrant)?)?",
    "2.05": r"costs?\s+associated\s+with\s+exit\s+or\s+disposal\s+activit(?:ies|y)", "2.06": r"material\s+impairments?",
    "3.01": r"notice\s+of\s+delisting.{0,40}?failure\s+to\s+satisfy\s+(?:a\s+)?(?:continu\w+|conditional)\s+listing\s+(?:rules?|standards?)(?:\s+or\s+(?:rules?|standards?))?(?:\W{0,4}(?:or\s+)?transfer\s+of\s+listing)?",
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


def bare(s, item):
    """A section on one line without its heading: the item's number, a letter, its official title."""
    return re.sub(r"(?is)^\W*(?:item[\s.:]*" + re.escape(item) + r"\W*)?(?:\(\w\)\W*)?(?:" + TITLES.get(item, r"[A-Z][^.¶]{3,140}[.¶]") + r")?[\s.;:)¶\-–—]*", "", flat(s))


def body(text, item):
    """The item's own words on one line: section() without its heading. When the filing gives the item only by its title, under a
    wrong number or without the word Item, the title is used; when the section only points to another item, that item's words follow."""
    s = section(text, item)
    if not s:
        m = re.search(r"(?is)(?:\bitem\W{0,3}|\bsection\s+|\n\W*)\d\.\d\d\W{0,6}" + TITLES[item], text)
        s = re.split(r"(?im)^\W*item\s*\d\.\d\d\b|\nsignatures?\b", text[m.end():])[0] if m else ""
    t = re.sub(r"(?i)^(?:item[\s.:]*\d\.\d\d[^¶]{0,140}¶\s*)+", "", bare(s, item))
    if len(t) < 700:
        for ref in re.findall(r"\b(\d\.\d\d)\b", t):
            if ref != item and re.search(r"(?i)incorporated|see\s+item|set forth|disclos|described", t):
                there, named = flat(section(text, ref)), re.search(r'(?i)\bunder\s+the\s+(?:sub-?)?(?:heading|caption)s?\s+"([^"]{6,120})"', t)
                at = there.find(named.group(1) + " ¶") if named else -1
                t += " ¶ " + re.sub(r"(?i)^\W*item\s*\d\.\d\d\W*", "", there[at + len(named.group(1)) + 2:] if at >= 0 else there)
    return t.strip()


# ------------------------------------------------------------------ sentences
ABBR = re.compile(r"(?:\b(?:Inc|Corp|Co|Cos|Ltd|No|Nos|Mr|Mrs|Ms|Dr|Jr|Sr|St|vs|approx|Bros|Messrs|Prof|Hon|Dept|Mfg|Intl|Assoc|Natl|Art|Sec|Ex|Reg|Esq|Ph\.D|i\.e|e\.g|a\.m|p\.m|(?<!\d-)[A-Z])|\b(?:[A-Z]\.)+[A-Z])\.[\"')]*$")
STARTS = re.compile(r"[\"'(]?(?:The|On|In|As|This|These|We|Our|Such|It|If|For|At|Additionally|Further|Furthermore|Pursuant|Following|During|Upon|Based|However|Accordingly|To|By|While|Under)\b")


def sentences(t):
    """Split running text into sentences without breaking at company suffixes and initials ('Inc. (the \"Company\")')."""
    t, out, at = re.sub(r"\s+", " ", t), [], 0
    for m in re.finditer(r"\s*¶\s*|(?<=[.?])[\"')\]]*\s+(?=(?:\((?:[ivx]+|[a-z]|\d)\)\s*)?[\"'(\[]?[A-Z0-9])", t):
        head = t[at:m.start()]
        if "¶" in m.group(0) and (re.search(r"\((?:the\s+)?[\"']?\s*$", head) or re.match(r"[\"']?\s*\)|\((?:the\s+)?\"[^\"()]{1,60}\"\)", t[m.end():])):
            continue                                       # a line break inside a short name's bracket: (the "Notice")
        if "¶" not in m.group(0) and ABBR.search(t[at:m.end()].rstrip()) and not (STARTS.match(t[m.end():]) and not re.search(r"(?<!\d-)\b[A-Z]\.$", head)) and not re.match(r"During\s+(?:the|our|its)\b", t[m.end():]):
            continue
        if "¶" not in m.group(0) and re.match(r"(?:Inc|Corp|Ltd|LLC|Co)\b\.?,?\s*(?:\(|[a-z])", t[m.end():]):
            continue                                       # a stray period inside a company's name: "RYVYL. Inc. (the "Company") received"
        out.append(t[at:m.end()])
        at = m.end()
    out.append(t[at:])
    return [s for s in (x.replace("¶", " ").strip() for x in out) if s]


FLS = re.compile(r"(?i)^\W*(?:(?:cautionary|special|safe\s+harbor)\b[^.]{0,60})?\bforward-?\s?looking\s+(?:statements?|information)\W*$|\b(?:contains?|includes?|constitutes?|are)\b[^.]{0,80}\bforward-?\s?looking\s+(?:statements?|information)")


def facts(sen):
    """The sentences before the part on forward-looking statements, which tells what could happen, not what did."""
    end = next((i for i, x in enumerate(sen) if i and FLS.search(x)), None)
    return sen[:end]


def heading(x):
    """Is this "sentence" a heading that was not marked as one ("Trigger Event & Change of Managing Member of ...")?"""
    big = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*", x) if len(w) > 3]
    return (not re.search(r"[.!?:;][\"')\]]*$", x) or len(x) <= 90 and not re.search(r"\d|\b(?:the|was|were|has|have|had|is|are)\b", x)) and sum(w[0].isupper() for w in big) >= .7 * len(big)


PIECE = re.compile(r"^\[\d+\]|;$|[:;]\s*(?:and\s+|or\s+)?\(?\w{1,2}[.)\]]$")      # an item of a list, cut at the next one's number


# ------------------------------------------------------------------ exchange notices (item 3.01)
EXCH = r"(?:nasdaq|nyse|new york stock exchange|the exchange(?! act)|cboe|listing rule|listing standard|listing requirement|minimum bid|listed company manual|company guide)"
REPRIMAND = r"\b(?:issu(?:ed|ing|ance\s+of)|received|with)\s+(?:this\s+|the\s+|an?\s+)?(?:public\s+)?(?:letter\s+of\s+reprimand|reprimand\s+letter)\b"      # with it the exchange ends the matter
CURED = re.compile(
    r"(?i)\b(?:has|have|had)\s+(?:now\s+|since\s+|successfully\s+|officially\s+|formally\s+|therefore\s+|again\s+)?(?:regained|re-gained|achieved|evidenced|demonstrated|returned\s+to)\s+(?:(?:full|such)\s+)?compliance"
    r"|\bregained\s+(?:(?:full|such)\s+)?compliance\b|\breturned\s+to\s+compliance"
    r"|\b(?:is|was|are|were)\s+(?:now|again|back|once\s+again|currently)\s+in\s+(?:full\s+)?compliance"
    r"|\b(?:found|determined|confirmed|confirms|confirming|notified|notifying|advised|informed|concluded|stating|stated|indicating|indicated|(?:notice|notification|letter|confirmation)\b[^.;]{0,60}?\bthat)\b[^.;]{0,160}?\b(?:is|are|was|were)\s+in\s+(?:full\s+)?compliance"
    r"|\breceived\s+(?:an?\s+|the\s+)?(?:written\s+|formal\s+)*(?:notice|notification|letter|confirmation)\s+of\s+compliance\b|\bconfirm(?:ed|ing|s)\s+(?:the\s+company's|our|its)\s+compliance\s+with\b"
    r"|\b(?:as\s+a\s+result|accordingly|therefore|thus|consequently)\b[^.;]{0,80}?\b(?:is|are|was)\s+in\s+(?:full\s+)?compliance\s+with\b|\bcompliance\s+(?:with\s+(?:[^.;]|\.(?=\d)){1,200}?\s+)?(?:was|has\s+been|had\s+been)\s+(?:re-?gained|achieved|restored|re-?established)\b"
    r"|\b(?:as\s+a\s+result|accordingly|therefore|thus|consequently)\b[^.;]{0,80}?\b(?:the\s+company|it|we)\s+(?:now\s+|again\s+)?(?:compl(?:ies|y)\s+with|meets?|satisf(?:ies|y))\s+(?:the|all|its|nasdaq|nyse|listing)\b(?:(?!\bfor\s+an?\b)[^.;]){0,120}?\b(?:rules?|requirements?|standards?)\b"
    r"|\b(?:is|are|was|were)\s+in\s+(?:full\s+)?compliance\s+with\s+(?:[^.;,]|\.(?=\d)){1,120}?\bas\s+of\s+(?:the\s+(?:date|filing)\b|" + MONTH + r"\s+\d{1,2}(?:\s*,\s*20\d\d)?)"
    # the bid price in the exchange's letter: "met or exceeded $1.00 for at least 10 consecutive business days"
    r"|\b(?:notif\w+|inform(?:ed|ing)|advis(?:ed|ing)|confirm(?:ed|ing|s)|stating|stated|indicat(?:ed|ing))\b(?:[^.;]|\.(?=\d)){0,120}?\b(?:closing|bid)\s+(?:bid\s+)?price\b(?:[^.;]|\.(?=\d)){0,120}?\bmet\s+or\s+exceeded\s+\$\s?1(?:\.00)?\b[^.;]{0,60}?\b(?:10|ten)\b"
    r"|\b(?:found|determined|confirmed|confirming|concluded)\b[^.;]{0,120}?\b(?:the\s+company|we)\s+(?:now\s+)?(?:compl(?:ies|y)|satisf(?:ies|y)|meets?)\b"
    r"|\b(?:found|determined|confirmed|confirming|concluded)\b[^.;]{0,120}?\b(?:the\s+company|we)\s+(?:has\s+|had\s+)?met\s+(?:all\s+|the\s+|applicable\s+)*(?:requirements|criteria|standards)\b[^.;]{0,60}?\bcontinued\s+listing\b"
    r"|\b(?:company|we|it)\s+remains?\s+in\s+(?:full\s+)?compliance\s+with\s+all\b"
    r"|\b(?:determined|confirmed)\s+that\s+(?:(?!no\b|not\b|longer\b)[\w&,'-]+\s+){1,4}complies\b"
    r"|\bfound\s+(?:us|it|the\s+company)\s+(?:to\s+(?:be|have\s+been)\s+)?in\s+(?:full\s+)?compliance|\b(?:company|partnership|trust|it)\s+(?:now|currently)\s+(?:demonstrates|evidences)\s+(?:full\s+)?compliance"
    r"|\bmatters?\b(?:\s+(?:of|before|regarding|(?:relating|pertaining|related)\s+to|concerning|with)\s+[^.;]{0,120}?)?\s+(?:is|are|was|were|ha(?:s|ve)\s+been|had\s+been)\s+(?:(?:now|therefore|considered|deemed)\s+)*(?:closed|resolved)\b"
    r"|\b(?:is|was|are|were)\s+in\s+(?:full\s+)?compliance\s+with\s+all\s+(?:applicable\s+)?(?:\w+\s+){0,3}listing"
    # the exchange takes its notice back, closes the matter or calls the shortfall over
    r"|\b(?:staff|nasdaq|nyse(?:\s+(?:american|mkt|regulation|arca))?|exchange|panel|department|it|llc)[\"')\s]*\s(?:(?:has|have|had|is|was)\s+)?(?:(?:also|now|therefore|since|formally)\s+)?(?:withdrew|withdrawn|withdrawing|rescinded|rescinding)\s+(?:the|its|that|this|such)\s+(?:(?!requests?\b|appeals?\b|hearings?\b)[\w.'\"-]+\s+){0,7}?(?:notice|notification|letter|determination|deficiency)\b"
    r"|\b(?:notice|notification|letter|determination)\b[^.;]{0,60}?\b(?:is|was|has\s+been|had\s+been)\s+(?:formally\s+|now\s+|therefore\s+)?(?:withdrawn|rescinded)\b"
    r"|\bclos(?:ed|ing)\s+(?:the|this)\s+(?:[\w-]+\s+){0,3}matter\b"
    r"|\b(?:(?:(?:has|have|had)\s+(?:(?:now|since|subsequently)\s+)?|(?:subsequently|since|then|timely)\s+)(?:resolved|cured|remedied|remediated)|cures|(?<!\bnot\s)resolves)\s+(?:\(\w{1,3}\)\s*)?(?:the|its|this|that|both|these)\s+[^.;]{0,90}?\b(?:deficienc(?:y|ies)|non-?\s?compliance)\b"
    r"|\b(?:has|have)\s+(?:since|now|subsequently)\s+satisfied\s+(?:this|the|its|that)\s+(?:\w+\s+){0,3}?(?:obligation|requirement|rule)\b"
    r"|\b(?:the|its|our|this)\s+(?:(?!the\b|its\b|our\b)[\w'$.,-]+\s+){0,7}?(?:deficiency|non-?\s?compliance)\b[^.;]{0,260}?\b(?:has|had)\s+(?:now\s+|since\s+)?been\s+(?:resolved|cured|remedied|remediated)\b"
    r"|\b(?:the|its|our|this|these|both)\s+(?:(?!the\b|its\b|our\b)[\w'$.,-]+\s+){0,7}?(?:deficienc(?:y|ies)|non-?\s?compliance)\s+(?:was|were)\s+(?:subsequently\s+|then\s+|since\s+)?(?:resolved|cured|remedied|remediated)\b"
    r"|\b(?:deficiency|non-?\s?compliance)\s+(?:which\s+|that\s+)?(?:we|it|the\s+company)\s+(?:(?:has|have|had|subsequently|since)\s+)*(?:cured|resolved|remedied|remediated)\b"
    r"|\b(?:deficiency|non-?\s?compliance)\b[^.;]{0,60}?\b(?:is|was|has\s+been)\s+(?:now\s+|therefore\s+)?(?:rendered\s+)?moot\b"
    r"|\bconsiders?\s+(?:the|this)\s+matter\s+(?:to\s+be\s+)?(?:now\s+)?closed\b|\b(?:demonstrated|evidenced|achieved)\s+(?:full\s+)?compliance\b"
    r"|\bremoved\s+from\s+(?:the|its)\s+[^.;]{0,50}?\b(?:late\s+filers?\W{0,3}s?\s+list|list\s+of\s+late\s+filers)\b"
    r"|" + REPRIMAND)
DONE = re.compile(r"(?i)\b(?:has|have|had)\s+(?:now\s+|since\s+|successfully\s+|officially\s+|formally\s+|therefore\s+|again\s+)?(?:regained|re-gained)\s+(?:(?:full|such)\s+)?compliance\b")
# words that make the statement a condition, a plan or a hope; dates ("from May 1 to May 14") are taken out first, or the month reads as "may"
COND = re.compile(r"(?i)\b(?:if|once|until|unless|whether|await\w*|pending|on\s+which|in the event|should|(?<!letter\s)(?<!notice\s)(?<!staff\s)(?<!nasdaq\s)provided that|subject\s+to|will|would|shall|must|may|can|could|at which time|not|neither|nor|never|without|ability|able|intends?|expects?|plans?|no assurance|does not|(?:from|on)\s+the\s+date|a\s+determination|in\s+support\s+of|condition\s+that)\b")
# these do so only inside the clause of the verb: "upon transfer to the Capital Market, the Company regained compliance" is a fact
SOFT = re.compile(r"(?i)\b(?:when|before|prior\s+to|(?<!based\s)upon|to(?!\s+(?:the|its|our|us|an?|nasdaq|nyse)\b))\b")
CLAUSE = re.compile(r"(?i)(?:,|\band\s+(?:that|on\b\s*,?))\s+(?:the\s+(?:company|staff|panel|exchange)|we|it|nasdaq|(?:the\s+)?nyse)\b")
RANGE = re.compile(r"(?i)\b(?:(?:until|to|through|and|from|between)\s+)?" + MONTH + r"\s+\d{1,2}\b(?:\s*,\s*20\d\d)?")
OTHERS = re.compile(r"(?i)\b(?:all\s+other|every\s+other|other\s+(?:applicable\s+|initial\s+|continued\s+|nasdaq\s+|nyse\s+)*(?:listing|requirements|standards))\b")
PARTIAL = re.compile(r"(?i)\b(?:eligible|with\s+the\s+exception|except)\b")
# a listing rule under its short name, in a sentence that does not name the exchange again
SHORT = EXCH + r"|\bsection\s+(?:80[1-4]\.0|303a|1003)|\bthe\s+(?:staff|panel)\b|\bbid\s+price\s+(?:rule|requirement)|\bmv(?:ls|phs)\b|\bpublicly[\s-]+held\s+shares|\bequity\s+(?:rule|requirement|standard)|\bperiodic\s+(?:filing|reporting)\s+(?:rule|requirement|obligation)"


def cure_at(s):
    """Where a sentence says that the company meets the rule again: at the finished verb when it has one ("confirming that the
    Company had regained compliance with the Equity Rule and is in compliance with all other requirements")."""
    m = CURED.search(s)
    return m and (DONE.search(s, m.start(), m.end()) or m)


VERB = re.compile(r"(?i)\b(?:is|are|was|were|has|have|had)\b")
SOSO = re.compile(r"(?i)\W*(?:as\s+a\s+result|accordingly|therefore|thus|consequently|compliance\s+(?:was|has|had))\b")


def cured_all(text, here=False):
    """Every sentence in which a filing states, as done, that the company is back in compliance with a listing rule. A sentence
    that only says how or when that could happen, or that the *other* rules are met, does not count. here: the text is the
    exchange notice of an 8-K, where "the Rule" is always a listing rule; elsewhere the sentence has to name the exchange."""
    out = []
    for s in sentences(text):
        m = cure_at(s)
        if not m or not re.search(r"\w", s[:m.start()]) and not SOSO.match(s) and not VERB.search(m.group(0)) or not here and not re.search(r"(?i)" + SHORT, s) or PARTIAL.search(s) or re.search(r"(?i)forward-looking|\bmaterial\s+weakness|\binternal\s+control", s):
            continue                                          # no statement, or only a heading ("Regained Compliance with ...")
        rest = OTHERS.search(s[m.start():])
        if rest and reason(s[m.end():m.start() + rest.start()]) == "other":     # only the other rules are met; no rule is named before them
            continue
        verb = m.start() + max(0, len(m.group(0)) - 60)       # the clause right before the finished verb
        pre = RANGE.sub("", s[max(0, verb - 140):verb])[-90:].split(";")[-1]
        own = pre[max([c.start() for c in CLAUSE.finditer(pre)] or [0]):]
        own = re.sub(r"(?i)\b(?:considered|deemed|found|determined)\s+to\s+$", "", own)
        if COND.search(pre) or SOFT.search(own) and not re.search(r"(?i)\band\s+(?:has\s+|have\s+|had\s+)?$", own) or re.search(r"(?i)\bnot\s+(?:yet\s+)?$|\b(?:has|had|have)\s+not\b|\bno\s+longer\s+(?:is|are|was|were)\b", s[max(0, m.start() - 12):m.end()]):
            continue
        if re.search(r"(?i)\bbelie(?:ves?|ved|fs?)\b|\brisks?\s+that\b|\b(?:claim|contend|assert|argu)\w*\b[^.;]{0,60}$|\bonly\s+recently\s*$|\bexpects?\s+to\s+receive\b[^;]{0,300}$|\b(?:upon|until|on|at)\s+the\s+(?:earlier|earliest|later|latest)\s+(?:of|to\s+occur)\b|\b(?:so|as)\s+long\s+as\b|\bunless\b[^.;]{0,200}$", s[:m.start()]) or re.search(r"(?i)\bbelie(?:ves?|ved|fs?)\b", m.group(0)):      # the company's own view, not a finding
            continue
        out.append(s)
    return out


LACKS = (r"not\s+(?:currently\s+|presently\s+|then\s+|yet\s+|be\s+|been\s+|being\s+)?in\s+(?:full\s+)?compliance|\bviolat(?:ed|es|ion\s+of)\s+(?:the\s+)?(?:nasdaq|nyse|listing|exchange)\b|\bdelinquen|\b(?:has|have|had)\s+not\s+(?:yet\s+)?filed\b(?!\s+(?:an?\s+|the\s+|its\s+)?form\s+25)|\bout\s+of\s+compliance|non-?\s?complian|no\s+longer\s+(?:(?:be|is|are|was|were)\s+)?(?:in\s+(?:full\s+)?compliance|compl|satisf|meets?|met|eligible|suitable|warranted|appropriate|compris|(?:ha[sd]|have)\s+(?:a\s+majority|two|three|at\s+least|the\s+(?:minimum|required)))"
         r"|fail(?:ed|ure|s|ing)?\s+to\s+(?:comply|satisfy|maintain|timely|meet|hold|regain|file|pay|solicit|demonstrate|evidence)|deficien|did\s+not\s+(?:meet|satisfy|comply|regain|return\s+to\s+compliance|hold|maintain|timely)"
         r"|not\s+(?:satisf|meet|met|complian|comply|regained|maintained|complied|timely\s+fil)|do(?:es)?\s+not\s+(?:currently\s+|presently\s+|now\s+|yet\s+)?(?:meet|satisfy|comply)|below\s+certain\s+of\s+the|not\s+(?:yet\s+)?paid|basis\s+for\s+(?:the\s+)?delisting|public\s+shell|(?:below|less\s+than|under)\s+(?:the\s+)?(?:continued\s+listing|minimum|\$\s?\d|compliance|criteri|required|nasdaq|nyse|threshold)"
         r"|determin\w+\s+to\s+(?:delist|commence|initiate|suspend|deny|remove)|delist\w*\s+(?:determination|notice|proceeding)|(?:proceedings?|procedures?|process)\s+to\s+(?:delist|suspend)|staff\s+(?:delist\w*\s+)?determination|letter\s+of\s+reprimand|violat"
         r"|ceased\s+to\s+be\s+independent|(?:only|fewer\s+than|less\s+than)\s+(?:two|three|\w+)\s+(?:independent\s+)?(?:members|directors)|plan\s+to\s+regain\s+compliance|(?:extension|exception|additional)\b[^.]{0,160}\b(?:to|must)\s+(?:regain|evidence|demonstrate)\s+compliance|granted[^.]{0,160}\bto\s+(?:regain|evidence|demonstrate)\s+compliance|vacanc"
         r"|\binability\s+to\s+(?:meet|satisfy|comply)\b|\bhas\s+not\s+(?:yet\s+)?held\s+(?:an?|its|the)\s+(?:\d{4}\s+)?annual\s+(?:general\s+)?meeting\b"
         r"|\bsubject\s+to\s+the\s+procedures\b[^.;]{0,100}?\b802\.01\s?e\b|\bdue\s+to\s+(?:a|the|its|our)\s+(?:\w+\s+)?delay\s+in\s+(?:timely\s+)?filing\b")
HALT = re.compile(r"(?i)\bsuspen(?:d|ded|sion)\s+(?:of\s+)?trading|\btrading\b[^.]{0,160}\b(?:was|were|has\s+been|had\s+been|will\s+be|would\s+be)\s+suspended")     # by itself it proves nothing: a merger or a fund's end brings it too
NOTOK = LACKS + r"|suspen(?:d|ded|sion)\s+(?:of\s+)?trading"
OWN = re.compile(r"(?i)\bvoluntar\w+|\b(?:transfer|move|moving|switch|withdraw)\w*\s+(?:of\s+)?(?:the\s+|its\s+|our\s+)?(?:(?:stock\s+exchange|primary|principal|exchange|common\s+stock)\s+)*(?:listing|stock\s+exchange|common\s+stock|trading)|\bdual[- ]list|\bintention\s+to\s+(?:withdraw|delist|transfer)")
DEAL = re.compile(r"(?i)\bmerger\b(?!\s+(?:corp|co\b|company\b|holdings))|\beffective\s+time\b|business\s+combination|\bredemption\b|\bredeem|\bliquidat|\bdissol|tender\s+offer|plan\s+of\s+(?:conversion|arrangement)|\bexpir\w+\s+of\s+the\s+warrants")
MOVE = re.compile(r"(?i)\b(?:transfer|mov)\w*\s+[^.]{0,260}?\b(?:to|on)\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|texas\s+stock|txse|cboe)|\b(?:begin|commence|approved\s+for)\s+(?:trading|listing)\s+on\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|texas\s+stock|txse|cboe)|\blisted\s+(?:and\s+trad\w+\s+)?on\s+(?:the\s+)?(?:nyse|nasdaq)[^.]{0,60}\b(?:following|after|effective)|\b(?:continue\s+(?:its|their|our)\s+listing\s+(?:with|on)|in\s+connection\s+with\s+(?:the\s+|its\s+|our\s+)?listing\s+on)\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock)")
HELD = r"(?:5550\s?\(a\)\([345]\)|5450\s?\(a\)\(2\)|5450\s?\(b\)\s?\(\d(?:\s?(?:&|and|or)\s?\d)*\)\s?\([bc]\)|802\.01\s?(?:a|~b)\b|1003\s?\(b\))"      # listing rules on shares and holders in public hands
WORTH = r"(?<!book\sor\s)market\s+(?:value|capitali[sz]ation)(?!\s+(?:of|for)\s+(?:(?:the|its|our|a)\s+)?(?:company's\s+)?(?:common\s+stock\s+)?(?:publicly|held\s+by))"
REASONS = (   # tried in this order on the first warning sentence, then on all of them
    ("late", r"(?:\blate\s+filers?\b|timely\s+fil(?!\w*\s+(?:an?\s+|its\s+)?(?:\w+\s+){0,2}(?:request|appeal))|(?:fail\w*|not|delay\w*|because)\b[^.]{0,60}\bfil(?:e|ed|ing)\b[^.]{0,120}(?:form\s+10-[kq]|periodic|annual\s+report|quarterly\s+report)|(?:\b10-[kq]|annual\s+report|quarterly\s+report)\b[^.]{0,120}\bnot\s+(?:been\s+)?(?:timely\s+)?filed|\bfilings?\s+requirements?\b|(?-i:\bFilings?\s+Rule\b)|not\s+received\s+the\s+company's\s+form|delinquen\w*\s+(?:in\s+)?(?:\w+\s+){0,3}(?:fil|report|form|10-|annual\s+report|quarterly)|filing\s+delinquenc|5250\s?\(c\)|802\.01\s?e|section\s+1007|periodic\s+(?:filing|reporting)\s+(?:rule|requirement|obligation))"),
    ("price", r"(?:bid[\s-]+price|(?-i:\bPrice\s+(?:Rule|Requirement|Standard)s?\b)|minimum\s+bid\b|(?:minimum|stock|share|closing|trading)\s+(?:(?:stock|share|closing|trading)\s+)?price\s+(?:(?:continued\s+)?listing\s+)?(?:criteri|requirement|rule|standard)|\$\s?1\.00(?!\d|\s*(?:m|b)illion)|\$1(?![\d,.])(?!\s*(?:m|b)illion)|\$\s?0?\.10(?!\d)|average\s+closing\s+price|closing\s+price|5550\s?\(a\)\(2\)|5450\s?\(a\)(?:\(1\)|~\(2\))|802\.01\s?c|share\s+price|low\s+(?:selling\s+)?price|1003\s?\(f\)\(v\))"),
    ("float", r"(?:publicly[\s-]+held|mvphs|round\s+lot|public\s+(?:share)?holders|public\s+float|minimum\s+number\s+of|total\s+holders?\b|\d+\s+holders|" + HELD + ")"),
    ("size", r"(?:holders?'?s?'?\s+(?:equity|deficit)|" + WORTH + r"|mvls|(?!" + HELD + r")(?:5550|5450)\s?\(b\)|802\.01\s?b\b|net\s+income\s+from\s+continuing|total\s+assets|1003\s?\(a\)|\bequity\s+(?:rule|requirement|standard))"),
    ("board", r"(?:audit\s+committee|independent\s+directors?|to\s+be\s+independent|compensation\s+committee|nominating|56(?:05|15|20|35)|303a|annual\s+(?:meeting|stockholders|shareholders)|(?:share|stock)holder\s+approval|corporate\s+governance\s+(?:requirement|rule|standard|listing|deficienc))"),
)


RULE = {   # a rule named beyond doubt, by its number or its usual name
    "late": r"(?i)5250\s?\(c\)|(?-i:\b(?:Filings?|Reporting)\s+(?:Rule|Requirement)s?\b)|802\.01\s?e|section\s+1007|134\s+and\s+1101|(?:\bfail\w*\s+to\s+(?:timely\s+)?file|\bdelay\w*\s+in\s+(?:the\s+)?filing|\bnot\s+(?:yet\s+)?(?:timely\s+)?filed)\b.{0,140}?(?:\b10-[kq]\b|annual\s+report|quarterly\s+report|periodic)|(?:\b10-[kq]|annual\s+report|quarterly\s+report)\b[^.]{0,120}\bnot\s+(?:been\s+)?(?:timely\s+)?filed",
    "price": r"(?i)\bbid\s+price\s+(?:rule|requirement)|(?-i:\bPrice\s+(?:Rule|Requirement|Standard)s?\b)|\bbid\s+price\b[^.]{0,80}\$\s?(?:1(?![\d,])(?!\.[1-9])|0?\.10\b)|\$\s?1\.00[^.]{0,60}\bbid\s+price|5550\s?\(a\)\(2\)|5450\s?\(a\)(?:\(1\)|~\(2\))|802\.01\s?c|1003\s?\(f\)\(v\)",
    "size": r"(?i)(?!" + HELD + r")(?:5550|5450)\s?\(b\)|holders'?\s+equity\s+(?:rule|requirement|standard)|\bmvls\b|802\.01\s?b|1003\s?\(a\)|market\s+value\s+of\s+(?:the\s+company's\s+|our\s+)?listed\s+securities|minimum\s+(?:\$?[\d.,]+\s+(?:million\s+)?(?:in\s+)?)?(?:stock|share)holders'?\s+equity",
    "float": r"(?i)" + HELD + r"|\bmvphs\b|(?:market\s+value|capitali~?[sz]ation)\s+(?:of|attributable\s+to)\s+(?:the\s+company's\s+|its\s+|our\s+)?publicly[\s-]+held|publicly[\s-]+held\s+shares\s+(?:rule|requirement)|round\s+lot|(?:public|total)\s+holders?\s+(?:rule|requirement)|(?:minimum\s+of|(?:fewer|less)\s+than|at\s+least)\s+\d+\s+(?:\w+\s+){0,2}(?:share|stock)?holders|\b\d[\d,]{4,}\s+publicly[\s-]+held\s+shares",
    "board": r"(?i)56(?:05|15|20|35)\b|303a|\bsections?\s+(?:\d+\s+(?:and|or)\s+)?71[1-3]\b|independent\s+director\w*\s+(?:rule|requirement)|annual\s+meeting\s+(?:rule|requirement)|\bh[eo]ld\s+(?:an|its|the)\s+(?:\d{4}\s+)?annual\s+(?:general\s+)?meeting",
    "other": r"(?i)5250\s?\(f\)|1003\s?\(f\)\(iv\)|\bfees?\s+(?:delinquen|deficien)|\bpaid\s+(?:\w+\s+){1,3}listing\s+fees?\b|\b5640\b|\bvoting\s+rights\s+(?:rule|requirement|policy)",      # unpaid listing fees, voting rights
}


IN_WORDS = {   # what a sentence is about when only its words are read, not the numbers of the rules
    "price": r"(?i)\bbid\s+price\b|\bclosing\s+(?:share\s+|stock\s+)?price\b", "float": r"(?i)\bpublicly\b|\bround\s+lot|\bpublic\s+float\b|\bmvphs\b|\b(?:total|public|beneficial|record|\d+)\s+(?:\w+\s+)?(?:share|stock)?holders\b(?!'?\s+(?:equity|deficit))",
    "size": r"(?i)holders?'?s?'?\s+(?:equity|deficit)|\bmvls\b|listed\s+securities|total\s+(?:assets|market)|net\s+income|capitali[sz]ation|\bequity\s+(?:rule|requirement|standard)",
}
NUMBER = re.compile(r"\b5[45]50\s?\([ab]\)(?:\s?\(\d\))?(?:\s?\([A-C]\))?|\b802\.01\s?~?[A-E]\b")
LOOSE = re.compile(r"\b5450\s?\(b\)\s?\(\d\)(?!\s?\(A\))")


BYRULE = re.compile(r"(?i)\b(?:under|in|by|of|to)\s+(?:(?:the|nasdaq|nyse|listing|marketplace|continued|listed\s+company\s+manual)\s+)*(?:rules?|sections?|standards?)\s*$")


TWOFOLD = re.compile(r"(?i)(\b802\.01\s?)(B\b)")
INHAND = re.compile(r"(?i)\bpublicly[\s-]+held\b|\bpublic\s+(?:stock|share|security\s*)?holders\b|\b(?:300|400)\s+(?:\w+\s+){0,2}(?:stock|share)?holders\b")


HOLDERS = re.compile(r"(?i)\bpublicly[\s-]+held\b|\bpublic\s+(?:float\b|(?:share|stock|unit|security\s)?holders?\b)|\bround\s+lot|\bholders\s+of\s+record\b|\bholders?\s+(?:rule|requirement)\b|\bnumber\s+of\s+(?:\w+\s+){0,3}(?:share|stock|unit)?holders\b"
                     r"|\b(?:total|beneficial|record|minimum|\d+)\s+(?:\w+\s+){0,3}(?:share|stock|unit)?holders?\b(?!'?s?'?\s+(?:equity|deficit))")
BIDSLIP = re.compile(r"\b(5450\s?\(a\)\s?)(\(2\))")


def twofold(text, notice):
    """NYSE's rule 802.01B asks an operating company for value and equity, a blank-check company for the value of its shares in public
    hands and for public holders. The number is marked ("802.01~B") in a filing whose notice tells of the latter only, so
    that it counts as a rule on shares in public hands, and so is "capitalization". Nasdaq's rule 5450(a)(2) asks for 400 holders, but
    a notice without a word about holders means the bid price, whose rule has the same last letters on the other market, 5550(a)(2): it is
    marked, too. unmark() takes the marks off what was read."""
    text = text if HOLDERS.search(notice) else BIDSLIP.sub(r"\1~\2", text)
    return re.sub(r"(?i)\b(capitali)([sz]ation)", r"\1~\2", TWOFOLD.sub(r"\1~\2", text)) if INHAND.search(notice) and not re.search(r"(?i)holders?'?s?'?\s+(?:equity|deficit)", notice) else text


def unmark(x):
    """What was read of a filing, without the mark of twofold()."""
    if isinstance(x, dict):
        return {k: unmark(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(unmark(v) for v in x)
    return re.sub(r"(?i)(?<=capitali)~|(?<=802\.01)~|(?<=802\.01\s)~|(?<=5450\(a\))~|(?<=5450\s\(a\))~|(?<=5450\(a\)\s)~", "", x) if isinstance(x, str) else x


FULLSUM = re.compile(r"(?i)\$\s?(?:35|50|75)(?:,000,000|(?:\.0)?\s+million)\b")      # limits for the value of the whole company, never for that of its shares in public hands


def slips(x):
    """The sentence without the rule numbers that contradict the words just before them: "the minimum 1,100,000 publicly held
    shares under Listing Rule 5450(b)(2)(A)" gives the number of the rule on market value."""
    out, end = [], 0
    for m in NUMBER.finditer(x):
        before = re.split(r"(?i)[,;]\s|\b(?:and|or)\b", x[end:m.start()])[-1]
        told = [k for k, p in IN_WORDS.items() if re.search(p, before) and re.search(RULE[k], before)] if BYRULE.search(before) else []
        out.append(x[end:m.start()] + (m.group(0) if len(told) != 1 or re.search(RULE[told[0]], m.group(0)) else ""))
        end = m.end()
    return "".join(out) + x[end:]


def named(x):
    """The listing rules a sentence names beyond doubt, in the order it names them. When its words tell of one rule and its only
    rule number belongs to another, the number is a slip, unless the amount fits the number; "5450(b)(2)" without its last letter
    is read by the words, too."""
    x = slips(x) if len(set(NUMBER.findall(x))) > 1 else x
    at = {k: re.search(p, x) for k, p in RULE.items()}
    told = [k for k, p in IN_WORDS.items() if at[k] and re.search(p, x)]
    told = ["size"] if told == ["float"] and at["size"] and FULLSUM.search(x) else told
    if told and len(set(NUMBER.findall(x))) == 1:
        at = {k: m for k, m in at.items() if k not in IN_WORDS or k in told}
    elif "float" in told and at["size"] and "size" not in told and LOOSE.match(x, at["size"].start()):
        at = {**at, "size": None}
    return sorted([k for k in at if at[k]], key=lambda k: at[k].start())


def nearest(x):
    """The listing rule that a text names last."""
    at = {k: m.start() for p in REASONS + tuple(RULE.items()) for k in [p[0]] for m in re.finditer("(?i)" + p[1].replace("(?i)", ""), x)}
    return [max(at, key=at.get)] if at else []


def reason(*parts):
    """The first reason found, reading the narrowest part first; a rule named beyond doubt goes before a hint."""
    for part in parts:
        for k in named(part):
            return k
        for k, p in REASONS:
            if re.search(r"(?i)" + p, part) and not (k == "board" and SHELL.search(part)):      # an empty company whose directors left is a "public shell"
                return k
    return "other"


STEP = r"(?:the\s+)?(?:delisting\s+(?:proceedings?|procedures|process|action)|(?:\w+\s+)?(?:proceedings|procedures|process)\s+(?:to\s+(?:delist|suspend|remove)|of\s+delisting|for\s+(?:the\s+)?delisting))"
WHO = r"(?:nasdaq|nyse(?:\s+(?:mkt|american|regulation))?|new\s+york\s+stock\s+exchange|cboe|exchange|staff|panel|council|it)"
MOREOVER = r"\s+(?:an?(?:other)?\s+)?(?:(?:additional|separate|further|and)\s+)*bas[ie]s\s+(?:(?:for|of)\s+(?:the\s+|a\s+)?(?:delisting|removal)|to\s+delist)\b"
BASIS = (r"(?:\b(?:(?:(?:will|would)\s+(?:also\s+|now\s+)?)?serv(?:e|es|ed|ing)(?:\s+as)?|included\s+as|constitut(?:es|ed)|(?:is|was|(?:ha[sd]|have)\s+become|becomes|became|would\s+be)(?:\s+(?:also|now))?)" + MOREOVER
         + r"|\b(?:(?:will|would|to|is|was)\s+)?(?:be\s+)?(?:consider|includ|treat|view)(?:e|ed|es|s)?\b[^.;]{0,220}?\bas" + MOREOVER.replace(")*", ")+", 1)
         + r"|\bnotice\s+of" + MOREOVER.replace(")*", ")+", 1) + r"|\b(?:additional|separate|further)\s+bas[ie]s\s+(?:also\s+)?exists?\s+(?:to\s+delist|for\s+(?:the\s+)?delisting)\b)")      # one more ground for a delisting that is under way
DELIST = re.compile(   # "has determined to delist", "that the shares will be delisted", "will delist", "intends to strike"
    r"(?i)\bdetermin(?:ed|ing|es)\s+to\s+(?:delist|suspend|remove|strike|(?:commence|initiate)\s+" + STEP + r")|\bdetermination\b[^.]{0,90}?\bto\s+(?:\(?\w{1,3}\)\s*)?(?:delist|suspend|commence|initiate)"
    r"|\b(?:determined|concluded|decided)\s+that\b[^.]{0,420}?\b(?:(?:will|would|should|shall|to)\s+be|is|are|was|were)\s+(?:delisted|suspended|removed|subject\s+to\s+(?:\w+\s+){0,2}(?:suspension|delisting)|scheduled\s+for\s+(?:delisting|suspension))"
    r"|(?:\b(?:will|would)\s+(?:be\s+)?)?\b(?:commenc|initiat)\w+\s+" + STEP + r"|\b(?:issued|received|provided)\b[^.]{0,120}\b(?:staff|delist\w*)\s+determination|\breceived\s+a\s+(?:staff\s+)?determination\s+letter\b[^.]{0,260}?\bnot\s+(?:yet\s+)?(?:regained|in\s+compliance|met)"
    r"|\bsuspended\s+trading|\btrading\b[^.]{0,160}\b(?:was|were|has\s+been|had\s+been|will\s+be|would\s+be)\s+suspended|\bordered\s+that\b[^.]{0,120}?\bbe\s+(?:suspended|delisted)"
    r"|\bunless\b[^.]{0,200}?\b(?:appeal|hearing)\b[^.]{0,260}?\b(?:will|would)\s+be\s+(?:delisted|suspended|removed|scheduled\s+for|subject\s+to\s+(?:suspension\s+and\s+)?delisting)|\b(?:would\s+(?:\w+\s+)?be\s+scheduled\s+for\s+(?:delisting|suspension)|(?:would|will)\s+(?:\w+\s+)?be\s+(?:delisted|suspended|subject\s+to\s+(?:suspension\s+and\s+)?delisting)\b[^.]{0,80}?\bat\s+the\s+open)"
    r"|^\W*(?:as\s+a\s+result|accordingly|therefore|consequently)\b[^.;]{0,120}?\b(?:stock|shares|securities|units|adss?)\b[^.;]{0,60}?\bwill\s+be\s+(?:delisted|suspended|removed)\b"
    r"|\b" + WHO + r"(?:\W{1,4}|,\s+(?:pursuant|under|in\s+accordance)\b[^;]{0,110}?,\s+)(?:will|would|intend(?:s|ed)?\s+to|has\s+decided\s+to|plans\s+to)\s+(?:\(\w+\)\s+)?(?:(?:also|promptly|immediately|seek\s+to)\s+)*(?:(?:delist|strike|suspend)\b|(?:commence|initiate)\s+" + STEP + r"|(?:apply|(?:file|submit)\s+an\s+application)\b[^.]{0,120}?\bto\s+(?:delist|remove|strike))"
    r"|\b(?:is|was|are|were)\s+being\s+(?:delisted|removed\s+from\s+listing)|\bsuspension\s+of\s+trading\b[^.]{0,90}?\bwill\s+be\s+effective|\b(?:panel|staff|nasdaq|nyse|exchange|council)(?:'s)?\s+(?:\w+\s+){0,2}decision\s+to\s+(?:delist|suspend|remove|commence)"
    r"|\b(?:notified|notif\w+|notice|letter|informed|advised)\b[^.]{0,260}?\b(?:stock|shares|securities|units|adss?)\b[^.]{0,90}?\b(?:will|would)\s+be\s+(?:delisted|suspended|removed)\b"
    r"|\b(?:nasdaq|nyse(?:\s+(?:mkt|american))?|exchange)\b[\"')\s]*(?:'s\s+inten\w+|(?:has\s+)?(?:notified|informed|advised)\b[^.]{0,120}?\bits\s+inten\w+)\s+to\s+(?:delist|remove|strike)|\bfrom\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|exchange)\b[^.]{0,80}?\bof\s+its\s+inten\w+\s+to\s+(?:delist|remove|strike)"
    r"|\bwill\s+be\s+(?:delisted|suspended|removed)\b[^.;]{0,200}?\bunless\b[^.;]{0,160}?\b(?:hearing|appeal)|\bannounced\s+that\s+(?:it|we|(?:its|our)\s+(?:\w+\s+){0,4}(?:stock|shares|securities))\s+(?:will|would)\s+be\s+delisted\s+from\b"
    r"|\bthat\s+(?:it|we|the\s+company)\s+(?:will|would)\s+be\s+(?:suspended|delisted|removed)\s+from\b|\btrading\b[^.;]{0,160}?\b(?:was|were|has\s+been)\s+halted\b[^.;]{0,160}?\b(?:inability|failure)\b"
    r"|\brepresents\s+(?:nasdaq|the\s+exchange)'s\s+final\s+action\b|\b(?:nasdaq|nyse|exchange)\s+will\s+follow\s+the\s+procedures\b[^.;]{0,160}?\bto\s+remove\b"
    r"|\bsubject\s+to\s+(?:suspension\s+and\s+(?:then\s+)?|immediate\s+)?delisting\b[^.]{0,200}?\b(?:unless|pending)\b[^.]{0,160}?\b(?:hearing|appeal|review)|\bno\s+longer\s+(?:suitable|warranted|appropriate)|\bha[sd]\s+scheduled\s+(?:the\s+company's|its|our|the)\b[^.;]{0,60}?\bfor\s+(?:delisting|suspension)"
    r"|\b(?:(?:will|would)\s+)?not\s+(?:be\s+able\s+to\s+)?(?:complete|consummate)d?\s+(?:its|an?|the)\s+(?:initial\s+)?business\s+combination\b[^.]{0,260}?\bwill\s+be\s+(?:suspended|delisted)\b"
    r"|\b(?:not\s+(?:yet\s+)?regain\w*|fail\w*\s+to\s+regain)\b[^.;]{0,260}?\b(?:is|are|was|were)\s+(?:now\s+)?subject\s+to\s+(?:suspension\s+and\s+)?delisting\b" + "|" + BASIS)
WARN = re.compile(DELIST.pattern + "|" + NOTOK)
MIGHT = re.compile(r"(?i)\b(?:if|in\s+the\s+event|(?-i:may)|could|might)\b")
NOAPPEAL = re.compile(r"(?i)\bif\s*,?\s+(?:however,\s+)?(?:the\s+company|we|it)\s+(?:do(?:es)?\s+not|fails?\s+to|(?:elects?|chooses?|decides?)\s+not\s+to)\s+(?:timely\s+)?(?:request|appeal|submit\s+a\s+request)")


RELEASED = re.compile(r"(?i)\W*as\s+(?:announced|disclosed|reported)\s+in\s+(?:the|our|its|a)\s+press\s+release\b")
BACK = re.compile(r"(?i)^\W*(?:(?:also|and|further),?\s+)?as\s+(?:was\s+|we\s+|the\s+company\s+)?(?:has\s+|have\s+)?(?:previously\s+)?(?:disclosed|reported|announced)\b|^\W*as\s+previously\s+(?:described|discussed)\b|^\W*previously\b|\bas\s+previously\s+(?:disclosed|reported|announced)\b|\bin\s+addition\s+to\s+(?:our|its|the(?:\s+company's)?)\s+(?:prior|previous|earlier)")


NAME = (r"(?-i:(?!(?:Nasdaq|NASDAQ|NYSE|Staff|Panel|Exchange|Council|Notice|Letter|Rules?|Section|Department|Board|The|An?|Our|Its|Their|Such|This|That|These|Those|Any|Each|All|No|If|Unless|Once|When|While|Upon|After|Following|Pending|On|In|By|To|For|As|At)\b)[A-Z][\w&.-]*[A-Za-z])"
        r"(?!\s+(?:request|file|submit|appeal)\b)")                # a company called by its name: "Eiger requested", not "The request"
APPEALS = re.compile(r"(?i)\b(?:company|partnership|trust|we|it|" + NAME + r")(?:'s(?=\s+plans\s+to\b))?\s+(?:(?:has|have|had|also|currently|now|therefore|timely|already)\s+)*(?:(?:intends?|plans?|expects?)\s+(?:to\s+)?|will\s+)?(?:(?:timely|promptly|formally)\s+)?"
                     r"(?:(?:appeal(?:ed)?|(?:is|are)\s+appealing)\s+(?!any\b|if\b|to\b|of\b)|(?:will\s+be|is|are)\s+(?:timely\s+)?(?:requesting|filing|submitting)\s+an?\s+(?:\w+\s+){0,3}?(?:hearing|appeal)\b|request(?:ed)?\s+(?:an?\s+|such\s+|the\s+)?(?:(?!any\b)\w+\s+){0,2}(?:hearing|appeal)\b|request(?:ed)?\s+(?:an?\s+)?review\s+of\s+(?!any\b)[^.;]{0,60}?\b(?:determination|decision)\b|(?:file|submit)(?:ted|d)?\s+(?:(?:with|to)\s+(?:the\s+)?(?:nasdaq|nyse|exchange|panel)\s+)?(?:an?\s+|its\s+)?(?:\w+\s+)?(?:request\s+for\s+(?:an?\s+)?(?:\w+\s+)?(?:hearing|appeal)|hearing\s+request|appeal)\b"
                     r"|(?:(?:elected|decided|determined|chosen)\s+not\s+to|do(?:es)?\s+not\s+(?:intend|plan|expect)\s+to)\s+(?:appeal\s+(?:the|this|these|such|that|nasdaq's|nyse's)\b[^.;]{0,80}?\b(?:determinations?|decisions?|delisting)|request\s+(?:a|such)\s+(?:hearing|review))\b)")
FORM25 = re.compile(r"(?i)\b(?:nasdaq|nyse|new\s+york\s+stock\s+exchange|exchange)\b(?:\s*(?:stock\s+market|capital\s+market|global\s+(?:select\s+)?market|llc|inc\.?|regulation|american|arca|mkt|,|\([^)]*\)))*\s+(?:[^.;]{0,60}?\b(?:announc\w+|notice|stat(?:ed|ing)|indicat(?:ed|ing))\s+(?:that\s+)?(?:it|they|nasdaq|the\s+nyse)\s+|(?:also|then|has|had|subsequently|thereafter)\s+)*"
                    r"(?:filed|files|(?:will|would)\s+(?:\w+\s+){0,2}(?:file|submit)|submitted|intends?\s+to\s+file)\b[^.]{0,120}?\bform\s+25")
one = lambda x: x[:-1].replace(".", "\u00b7") + x[-1:]      # a point inside a sentence belongs to a number or an abbreviation


def decided(x):
    """Does the sentence report that the exchange has decided to remove or suspend the shares? Not one that only says it could,
    nor one that retells an earlier filing."""
    return says(DELIST, x)


def appeals(x):
    """Does the sentence report that the company appeals such a decision, or asks for a hearing about it?"""
    return says(APPEALS, x)


SELF = re.compile(r"(?i)\bboard(?:\s+of\s+(?:directors|trustees|managers))?\b(?!\s+of\s+(?:directors\s+of\s+)?(?:the\s+)?(?:nyse|nasdaq|new\s+york|exchange))[^.;]{0,140}$|\b(?:company|registrant|partnership|trust|we|management)\s+(?:(?:has|have|had|also|therefore|\([^)]*\))\s+)*$")


def gives_up(x):
    """Does the sentence report that the company itself gives up its listing?"""
    x = one(x)
    own = re.finditer(r"(?i)\b(?:determined|decided|elected|determination|decision)\s+(?:that\s+it\s+(?:is|was|would\s+be)\s+[^.;]{0,60}?\bto\s+|to\s+)(?:voluntarily\s+)?(?:de-?\s?list|withdraw|remove)\b", x)
    return bool(TELLS.search(x)) or bool(CHOSE.search(x) or any(SELF.search(x[:m.start()]) for m in own)) and not decided(x)


def says(pattern, x):
    """Is the pattern in the sentence as a fact of this filing, not as a possibility, a right or an earlier filing retold?"""
    x = one(x)
    for m in pattern.finditer(x):
        before = re.sub(r"(?i)\b(?:would|will)\s+be\s*(?:$|(?=delisted|suspended|removed|scheduled))", " ", NOAPPEAL.sub(" ", RANGE.sub(" ", x[:m.start()])))
        begun = m.group(0)[:12] if re.search(r"(?i),\s+(?:the\s+)?$", before) else ""      # ", the Company | elected not to appeal"
        own = before[max([c.start() for c in CLAUSE.finditer(before + begun)] or [0]):]      # "as it would not meet the rule, the Panel determined to ..."
        if re.match(r"(?i)determin|decid|conclud", m.group(0)) and SELF.search(own):       # the company's board or the company itself decides
            continue
        last = re.split(r"(?i)\band\s+that\b", own[-120:])[-1]                          # "that trading would cease on January 2, and that Nasdaq determined to ..."
        if not re.search(r"(?i)\b(?:if|in\s+the\s+event)\b|\bmust\b[^.;]*\bor\b[^.;]*$", before) and not re.search(r"(?i)\b(?:would|will|(?-i:may)|could)\b", last) \
                and not re.search(r"(?i)\b(?:(?:rights?|authority|discretion)(?=\s[^.;]{0,70}?\bto\s*$)|anticipates?|expects?|likely|previously(?!\s+(?:disclosed|reported|announced)\s+(?:non|fail|defic)))\b", own[-120:]) \
                and not BACK.search(before) and not MIGHT.search(NOAPPEAL.sub(" ", RANGE.sub(" ", m.group(0)))):
            return True
    return False


GRANT = re.compile(r"(?i)\b(?:panel|council)\b[^.;]{0,200}?\b(?:grant(?:ed|ing|s)|approv(?:ed|ing)|extend(?:ed|ing|s)|gave|(?:has|had|have)\s+given|giving|(?:determin(?:ed|ing|ation)|decided|agreed)\s+to\s+(?:grant|continue|allow|permit|extend|give))\b[^.;]{0,160}?\b(?:continued?\s+(?:the\s+)?(?:company's\s+|its\s+|our\s+)?listing|listing\s+of|remain\s+listed|exception|extension|additional|until|through|transfer|grace\s+period|deadline|time|(?:date|period)\s+(?:for|to|by|within))\b"
                   r"|\bgranted\b[^.;]{0,120}?\b(?:exception|extension|continued\s+listing)\b[^.;]{0,60}?\bby\s+the\s+(?:\w+\s+){0,3}panel"
                   r"|\bpanel\b[^.;]{0,200}?\b(?:(?:extension|exception)\b[^.;]{0,90}?\b(?:was|has\s+been|had\s+been)\s+granted|appeal\s+(?:was|has\s+been|had\s+been)\s+(?:accepted|granted|approved))\b"
                   r"|\bnasdaq\b[^.;]{0,40}?\bgranted\s+(?:the\s+company's|our|its)\s+request\s+(?:to\s+continue\s+(?:its|our)\s+listing|for\s+(?:the\s+)?continued\s+listing)\b")


HEARD = re.compile(r"(?i)\bhearing\b[^.;]{0,60}?\b(?:(?:has|have|had)\s+been|was|is)\s+(?:\w+\s+)?(?:granted|scheduled|set)\b|\bgrant\w*\s+(?:\w+\s+){0,4}hearing\b")


VIEWS = re.compile(r"(?i)\bto\s+(?:respond\b|(?:present|submit|provide|make|state)\s+(?:\w+(?:'s)?\s+){0,3}?(?:views?|submissions?|responses?|arguments?)\b)")


def stayed(x):
    """Does the sentence report that a hearings panel has let the company stay listed for now? Not one that only gives it time
    to present its views."""
    x = one(x)
    m = GRANT.search(x) if not VIEWS.search(x) else None
    rest = x[m.start():] if m else ""
    while_heard = re.search(r"(?i)\bstay\b|\brequest\s+for\s+(?:a\s+|an\s+)?(?:\w+\s+)?hearing", m.group(0)) if m else None      # only until the hearing; a stay up to a given day is the panel's word
    if while_heard and re.search(r"(?i)\bstay\b(?![^.;]{0,200}\b(?:pending|hearing)\b)[^.;]{0,120}?\buntil\s+(?:" + MONTH + r")\b", rest):
        while_heard = None
    asked = m and re.search(r"(?i)\b(?:request|ask)\w*\s+(?:that\s+)?(?:the\s+)?(?:hearings?\s+)?$", x[:m.start()])
    return bool(m and not BACK.search(x[:m.start() + 1]) and not while_heard and not asked and not HEARD.search(x[:m.end()])
                and not re.search(r"(?i)\b(?:if|in\s+the\s+event|possibility|not\s+grant|whether|(?-i:may)|could|would|should|assurance|authority|discretion|reserves?|pending|expects?|hopes?|believes?|routinely|generally|typically|usually|often)\b", RANGE.sub(" ", x[max(0, m.start() - 90):m.end()])))


ATTENDED = re.compile(r"(?i)\bappeared\s+before\b|\bhearing\b[^.;]{0,40}?\b(?:was\s+held|took\s+place|occurred)\b|\b(?:attended|had|held)\s+(?:an?|its|the)\s+(?:\w+\s+){0,2}hearing\b|\bfollowing\s+(?:the|its)\s+hearing\b")
EXTENDS = re.compile(r"(?i)\b(?:nasdaq|nyse|exchange)\b[^.;]{0,160}?\bgrant(?:ed|ing)\b(?![^.;]{0,60}\bhearing\b)[^.;]{0,160}?\b(?:extension|extended|exception|additional\s+time)\b")


def panel(sen):
    """The sentences that report that a hearings panel has let the company stay listed for now. Once a hearing was held, many
    companies name only the exchange: "Nasdaq has granted the Company an extension"."""
    held = next((i for i, x in enumerate(sen) if ATTENDED.search(x) and not MIGHT.search(x)), len(sen))
    return [x for i, x in enumerate(sen) if stayed(x) or i >= held and EXTENDS.search(one(x)) and not BACK.search(x) and not re.search(MIGHT.pattern + r"|\b(?:would|consider\w*)\b", x)]


TERMS = re.compile(r"(?i)\bcondition(?:s|ed)?\b|\bsubject\s+to\b|\b(?:shall|will|must|required\s+to)\b[^.;]{0,80}?\b(?:regain|demonstrate|evidence|comply|in\s+compliance)")


PLEADS = re.compile(r"(?i)\bpresent(?:ed|ing|s)?\b[^.;]{0,60}?\bplans?\b[^.;]{0,60}?\bcompl(?:iance|y)\b")
ALSO = re.compile(r"(?i)\bgranted\s+(?:the\s+company|us|our|the\s+company's)\b[^.;]{0,60}?\b(?:exception|extension)\b")


def covers(sen, let):
    """The listing rules that a panel's word is about: those it names itself and those in its conditions, told right after it. A word
    without any is about the rules for which the company has just presented its plans."""
    near = sen[sen.index(let[-1]) + 1:][:4] if let else []
    told = [x for x in let + [x for x in near if TERMS.search(x) and not BACK.search(x)] if not NEWS_NOT.search(x) and not cured_all(x, True)]
    told += [x[m.start():] for x in near for m in [ALSO.search(x)] if m and not BACK.search(x) and not NEWS_NOT.search(x)]
    names = lambda told: list(dict.fromkeys(k for x in told for k in about(x) + [k for k, p in IN_WORDS.items() if re.search(p, MET.sub(" ", x))]))
    at = sen.index(let[0]) if let else 0
    return names(told) or names([x for x in sen[max(0, at - 2):at] if PLEADS.search(x)])


DATE = re.compile(r"(?i)\b(" + MONTH + r")\s*(\d{1,2})(?:st|nd|rd|th)?\s*,?\s*(20\d\d)")      # also "July18, 2023" and "March 28th, 2023"
MONTHS = {m: i + 1 for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"))}


def dates(t):
    out = []
    for m, d, y in DATE.findall(t):
        try:
            out.append(dt.date(int(y), MONTHS[m.lower()], int(d)).isoformat())
        except ValueError:
            pass
    return out


DAY = MONTH + r"\s*\d{1,2}(?:st|nd|rd|th)?\s*,?\s*20\d\d"
SPAN = re.compile(r"(?i)\b(?:from|between)\s+" + DAY + r"\s*,?\s+(?:to|through|and|until)\s+" + DAY + r"|\b(?:ended|ending|subsequent\s+to|since|after|before|prior\s+to|until|through|by)\s+" + DAY)


def told_on(t):
    """The dates in a text that can be the day of what it tells: not the ends of a period, nor "after" or "until" a day."""
    return dates(SPAN.sub(" ", t))


MONTHLY = r"\b(?:in|during|of)\s+(?:early\s+|late\s+|mid-?\s?)?(" + MONTH + r")\s*,?\s+(20\d\d)"
OBJECT = re.compile(r"(?i);|,\s+(?:no\s+assurance|there)\b|,\s+(?:the\s+company|we|it)\s+(?:is|are|was|were|has|have|had|must|will|remains?|continues?|does|do)\b|,\s+(?:which|and\s+that|subject|but|provided|however|although|as|because|on\s+" + MONTH + r")\b|\b(?:but|because|after|following|based\s+(?:up)?on|since|subject\s+to|not|fail\w*|delist\w*)\b"
                    r"|\band\s+(?:separately|that|notified|informed|advised|determined|granted|stated|indicated|has|had|is|was|this|we|it|its|our|nasdaq(?!'s)|nyse(?!'s)|the\s+(?:matter|panel|staff|company|common|exchange))\b")


EARLIER = re.compile(r"(?i),\s+which\s+(?:arose|the\s+company|we|was\s+(?:\w+\s+)?(?:reported|disclosed|received|announced))\b[^,.;]{0,80}?" + DAY + r"|\bpreviously\s+received\s+[^,.;]{0,80}?" + DAY)      # when the shortfall was told


ANNOUNCED = re.compile(r"(?i)^\W*on\s+" + DAY + r"[^;]{0,200}?\b(?:press\s+release|announced|reported|disclosed)\b|\bform\s+8-k\b[^.;]{0,120}?\bon\s+" + DAY)


PARENS = re.compile(r"(?i)\((?:each\s+)?(?:as\s+)?(?:previously\s+)?(?:disclosed|reported|announced)\b[^()]*\)")        # "(as disclosed in the Form 8-K filed on January 10, 2025)"


SOLVES = re.compile(r"(?i)(?:\w+\s+){0,3}?(?:resolve|cure|remedie|remediate)[ds]\b")        # "resolves the October 28, 2022 noncompliance": the day of the old notice


def told_day(x, m):
    """The day a back-in-compliance sentence gives for what it says, "2026-08" when it gives only the month, None when neither:
    the latest date before the verb ("on May 4 we did a reverse split and on May 29 we received notice"), but not the day on which
    that was announced if there is another one; a month at the very start, a date right after the verb, any other month."""
    x = PARENS.sub(lambda r: " " * len(r.group(0)), x)
    pre, post = EARLIER.sub(" ", x[:m.start()] + re.sub("(?i)" + DAY, lambda r: " " * len(r.group(0)), m.group(0)) if SOLVES.match(m.group(0)) else x[:m.end()]), re.split(r",\s+On\s+(?=[A-Z])|\b(?:regarding|concerning|(?:referenced|described|identified|cited)\s+in)\s+(?:the|its|that)\s", x[m.end():])[0]
    if told_on(pre):
        return max(told_on(ANNOUNCED.sub(" ", pre)) or told_on(pre))
    months = lambda t: [f"{y}-{MONTHS[mo.lower()]:02d}" for mo, y in re.findall("(?i)" + MONTHLY, t)]
    if re.match(r"(?i)\W*" + MONTHLY[2:], x):       # "In March we received a notice ..., which deficiency we cured in September 2025"
        return (months((re.match(r"(?i)\s*" + MONTHLY, post) or [""])[0]) or months(pre))[0]
    late = re.search(r"(?i)^(?:[^.;$]|\.(?=\d)){0,160}?(?:\b(?:on|as\s+of|effective|confirmed\s+(?:by|in)\b[^.;]{0,80}?\bdated)\s+" + DAY + "|" + MONTHLY + ")", post)
    if late:
        return (dates(late.group(0)) or months(late.group(0)))[-1]
    return (months(pre) or [None])[0]


ALLMET = re.compile(r"(?i)\b(?:is|was|are|were)\s+(?:now\s+|otherwise\s+|also\s+|currently\s+)?in\s+(?:full\s+)?compliance\s+with\s+(?:all|every)\b|\b(?:has|have|had)\s+(?:also\s+|otherwise\s+)?(?:evidenced|demonstrated|met|satisfied)\s+(?:full\s+)?(?:compliance\s+with\s+)?all\b|\b(?:meets|satisfies|complies\s+with)\s+all\b")


# "in compliance with all Nasdaq listing standards", "is therefore in compliance with the exchange's continued listing requirements"
WHOLE = re.compile(r"(?i)\bcompli(?:ance|es|ant)\s+with\s+(?:all|every|each)\b(?!\s+other\b)"
                   r"|\b(?:is|are|was|were)\s+(?:now\s+|therefore\s+|thus\s+|currently\s+)?in\s+(?:full\s+)?compliance\s+with\s+(?:(?:the|its|applicable|nasdaq|nyse|american|stock|exchange|capital|global|select|market|llc|continued)(?:\W{0,3}s)?\s+)*listing\s+(?:requirements|standards|rules|criteria)\b(?!\s+(?:\d|section|rule|set\s+forth|under|in\s))")
THESE = re.compile(r"(?i)\b(?:these|both|those|the\s+(?:foregoing|above|aforementioned))\s+(?:\w+\s+){0,3}?(?:requirements|rules|deficiencies|matters|standards)\b")


RULE_TOO = re.compile(r"(?i),?\s+(?:and|as\s+well\s+as)\s+(?=(?:with\s+)?(?:the\s+)?(?:(?:nasdaq|nyse)(?:'s)?\s+)?(?:(?:continued\s+)?listing\s+)?(?:rules?|sections?)\s+\d)")     # "with Rule 5250(c)(1), which requires ..., and Rule 5450(a)(1), which ..."


def rules_met(x, m, before):
    """The rules a back-in-compliance sentence is about: those named right after the verb (there can be two, or a list "with (i)
    ..., which ..., and (ii) ..."), else the first one named in the rest of the sentence, in the whole sentence or in the two
    sentences before it, else "any"."""
    after = x[m.start():]
    upto = lambda t, k=0: t[:end.start()] if (end := OBJECT.search(t, k)) else t
    parts = [upto(after, m.end() - m.start())] + ([upto(y) for y in re.split(r"\((?:i{1,3}|iv|[a-d]|[1-4])\)\s+", x[m.end():])[1:]] if re.match(r"(?:\s*\w+){0,3}:?\s*\((?:i|a|1)\)\s", x[m.end():]) else [])
    parts += [upto(y) for y in RULE_TOO.split(x[m.end():])[1:]]
    told = [k for k, p in REASONS if any(re.search(r"(?i)" + p, y) for y in parts)]
    if told:
        return told
    inside = named(m.group(0))                  # "all matters pertaining to Nasdaq's MVLS and MVPHS deficiencies are now closed"
    if inside:
        return inside
    if WHOLE.search(after):
        return ["any"]
    if reason(after, x) == "other" and re.search(r"(?i)\bfil(?:ing|ed)\b[^.]{0,80}\b10-[kq]\b", x):
        return ["late"]         # "based on the filing of the Form 10-Q, Nasdaq has determined that the Company complies"
    if THESE.search(after) and before and len(named(before[-1])) > 1:
        return named(before[-1])
    k = reason(after, x, *before[::-1])
    return ["any" if k == "other" and k not in named(x) else k]


YES = r"(?:approv(?:ed|al)|granted|accepted)"
TIER = r"(?:[^.;]|\.(?=\d)){0,300}?\bto\s+(?:the\s+)?(?:nasdaq\W{0,3}s?\s+)?(?:stock\s+market\W{0,3}s?\s+)?capital\s+market\b"
MOVED = re.compile(r"(?i)\b" + YES + r"\b(?:[^.;]|\.(?=\d)){0,260}?\btransfer\w*\b" + TIER + r"|\btransfer\w*\b" + TIER + r"(?:[^.;]|\.(?=\d)){0,200}?\b(?:was|has\s+been|had\s+been|were)\s+(?:\w+\s+)?" + YES + r"\b"
                   r"|\b" + YES + r"\b[^.;]{0,120}?\b(?:application|request)\s+(?:to\s+list|for\s+(?:the\s+)?listing)\b[^.;]{0,200}?\bon\s+(?:the\s+)?(?:nasdaq\W{0,3}s?\s+)?(?:stock\s+market\W{0,3}s?\s+)?capital\s+market\b")
MOVING = re.compile(r"(?i)\b(?:if|(?-i:may)|could|might|unless|whether|assuming|pending|intends?|plans?\s+to|conditioned|contingent|no\s+assurance)\b|\bsubject\s+to\s+(?:[\w']+\s+){0,3}(?:appl|submi|transferr|nasdaq|approval|condition)|\bmust\b|\bupon\s+approval"
                    r"|\babilit(?:y|ies)\s+to\b|\bboard(?:\s+of\s+directors)?\b[^.;]{0,120}?\b" + YES + r"|\bfrom\s+(?:the\s+)?(?:nyse|new\s+york\s+stock)|\bnot\s+(?:yet\s+)?(?:been\s+)?" + YES + r"|\bpursuant\s+to\s+an?\s+(?:\w+\s+)?exception\b|\bto\s+(?:evidence|demonstrate|regain)\s+compliance\s+with\s+all\b")


def moved(x):
    """Nasdaq has let the company move from its Global to its Capital Market: the higher market's rules on equity, value and float
    no longer count. (Its share-price rule is the same in both.)"""
    m = MOVED.search(x)
    return m if m and not MOVING.search(x) and not NEWS_NOT.search(x) else None


MORETIME = re.compile(r"(?i)\b(?:extension|exception|additional\s+time|until|no\s+later\s+than|on\s+or\s+before)\b")


def running(sen, day):
    """The listing rules for which a letter of that day or later gives the company more time: "in full compliance with all listing
    standards" is not about them."""
    return {k for x in sen if day and letter_day(x) >= day and MORETIME.search(x) and max(dates(x)) > letter_day(x) and not cured_all(x, True) for k in about(x) or [reason(x)]} - {"other"}


CALLED = re.compile(r"\b[Tt]he\s+((?:[A-Z][\w-]*\s+|\d{1,2}\s+){0,3}(?:Letter|Notice|Notification|Decision))\b")
INIT = re.compile(r"(?i)\bin\s+(?:the|this|that)\s+(?:same\s+)?(?:\w+\s+)?(?:letter|notice|notification)\b|\b(?:the|this|that)\s+(?:same\s+)?(?:\w+\s+)?(?:letter|notice|notification)\s+(?:(?:also|further|had)\s+)*(?:stat|confirm|indicat|provid|noti|inform|advis)")


def came(y):
    """The day on which the letter came that a sentence tells of, "" when it gives none."""
    m = CAME.search(y)
    return letter_day(y) or (dates(m.group(0)) or [""])[0] if m else letter_day(y)


UNDER = re.compile(r"(?i)\bunder\s+(?:the\s+)?nasdaq(?:'s)?\s+(?:stock\s+market\s+)?(?:listing\s+|marketplace\s+)?rules?\b")
TAKEN = re.compile(r"(?i)\b(?:withdr[ae]w\w*|rescind\w*)\s+(?:the\s+|its\s+)?(?:\w+\s+){0,2}(?:determination|decision|notice)\b|\b(?:determination|decision|notice)\s+(?:has\s+been|had\s+been|was|is)\s+(?:withdrawn|rescinded)\b")
FINDS = re.compile(r"(?i)\bqualif(?:y|ies|ied)\b|\bor\s+(?:above|higher|more|greater)\b|\b(?:at|above|greater\s+than|more\s+than)\s+(?:least\s+)?\$")


WROTE = re.compile(r"(?i)\b(?:receiv|notif|inform|advis|letter|notice|determin|confirm|grant|decision|decided|issued|stated|panel|staff|regain|withdr[ae]w|rescind)")      # else the day is that of the company's own step ("On August 28, 2025, the Company amended the agreement")


def near(x, at, earlier):
    """The day of a statement (from `at` in the sentence x) that gives none itself: that of the letter it names, wherever the text
    introduced it, if that letter says it or tells no failing; else, from the two sentences before it, the day of a letter that
    tells no failing, or of a transfer; else their latest date with a "+" ("2025-07-17+": then or later), since it may be the old
    notice; None without any."""
    head, good = x[:at], lambda y: came(y) and WROTE.search(y) and (not FAILS.search(y) or cured_all(y, True) or TAKEN.search(y) or FINDS.search(y) and not FAILS.search(UNDER.sub(" ", y)))
    for name in CALLED.findall(head)[::-1]:
        own = re.match("(?i)" + MONTH + r"\s+\d{1,2}\b", name)      # "in the November 6 Notice"
        own = own and next((d for y in earlier[::-1] for m in DATE.finditer(y) if re.sub(r"\s+", " ", own.group(0)).lower() == f"{m[1]} {m[2]}".lower() for d in dates(m.group(0))), None)
        if own:
            return own
        says = re.search(re.escape(name) + r"\W+(?:(?:also|further|then|had|has)\s+)*(?:stat|confirm|indicat|provid|noti|inform|advis)", x)
        y = next((y for y in earlier[::-1] if f'"{name}"' in y and (came(y) if says else good(y))), None)
        if y:
            return came(y)
    last = earlier[-2:]
    days = [came(y) for y in last if came(y)]
    if days and INIT.search(head):              # "On April 8 we received a letter that ... However, in the letter, Nasdaq further informed ..."
        return days[-1]
    told = max((d for y in last for d in told_on(y)), default=None)
    sure = [came(y) for y in last if good(y)] + [d for y in last[-1:] if re.search(r"(?i)\btransferred\b", y) for d in told_on(y)]
    return told if not told or told in sure else told + "+"


LATER = re.compile(r"(?i)\b(?:subsequently|thereafter|since\s+then|later)\b")     # after the day told before it, not on it
YEARS = re.compile(r"\b20\d\d\b")            # "at various times from October 2019 through September 2020 ...": history


def since(k, earlier):
    """For a statement about rule k with no day near it: the day of the last notice about that rule in the text, with a "+"."""
    y = next((y for y in earlier[::-1] if FAILS.search(y) and k in named(y) and told_on(y)), None)
    return y and max(told_on(y)) + "+"


HONORED = re.compile(r"(?i)\b(?:satisfied|met|fulfilled|complied\s+with)\s+(?:all\s+)?(?:of\s+)?the\s+(?:terms|conditions|requirements)\s+(?:of|in|under)\s+(?:the\s+)?(?:nasdaq\s+)?(?:hearings?\s+)?panel\b")


def cures(text, cut=False, here=False, news=False):
    """[(day, reason or "any" or "panel", sentence)] for every finished back-in-compliance statement, once per rule it names; "panel" when
    the conditions of a hearings panel are met, which ends all that was before it. The day is
    the one the sentence gives, else see near() and since(); a statement that only looks back
    ("previously") and gives no day is left out. An approved move to a lower market ends the warnings about size and float, but for
    a rule that the same sentence still holds against the company. A text cut out of a longer one may begin in the middle of a
    sentence, after its "if": that part says nothing."""
    sen, out, press = sentences(text), [], set()
    for i, x in enumerate(sen):
        if cut and i == 0:
            continue
        if not cured_all(x, here):
            m = moved(x)
            if m and (told_day(x, m) or not re.search(r"(?i)\bpreviously\b", x)):
                out += [(told_day(x, m), k, x) for k in ("size", "float") if k not in about(x)]
            continue
        m, before = cure_at(x), sen[max(0, i - 2):i]
        day = told_day(x, m)
        if not day and re.search(r"(?i)\bpreviously\b", x[:m.start()]):
            continue
        if not day:
            day = near(x, m.start(), sen[:i])
            day = day + "+" if day and "+" not in day and LATER.search(x[:m.end()]) else day
        met = rules_met(x, m, before)
        if met == ["any"] and not ALLMET.search(x) and re.search(r"(?i)\b(?:matters?|deficienc\w+|non-?\s?compliance)\b", x):     # "Nasdaq has closed the matter", said of the rule named just before
            met = [out[-1][1] if out else next((k for y in sen[:i][::-1] if FAILS.search(y) for k in named(y)), "any")]
        if met == ["any"] and re.search("(?i)" + REPRIMAND, x):      # the rule is named after the letter, or it is one of those that such letters are for
            met = [k if (k := reason(*sen[i + 1:i + 4])) != "other" else "board"]
        if "any" not in met and (ALLMET.search(x, m.end()) or WHOLE.search(x, m.start())):      # "... and is in compliance with all other applicable requirements"
            met = met + ["any"]
        met = met + ["panel"] if HONORED.search(x) else met
        still = running(sen, day or "") if "any" in met else set()
        if still:
            met = [k for k in RULE if k not in still] + ["panel"] * ("panel" in met)
        out += [(day or (None if here or news or YEARS.search(x) else since(k, sen[:i])), k, x) for k in met]
        press |= {(day, k) for k in met if day and told_on(x[:m.end()]) and not told_on(ANNOUNCED.sub(" ", x[:m.end()]))}
    days = lambda c: [d for d, k, _ in out if d and "+" not in d and d < c[0] and k in (c[1], "any") and (dt.date.fromisoformat(c[0]) - dt.date.fromisoformat(d)).days <= 14]
    return [c for c in out if c[:2] not in press or "+" in c[0] or len(c[0]) < 10 or not days(c)]        # the letter's day, not that of the press release about it


STOP = re.compile(r"\.\s|\n")
BEFORE = 4000       # characters of a long report read before a statement


def cures_in(text, news=False):
    """cures() for a long report: only the parts of the text around a possible statement are split into sentences. news: the
    text is an 8-K, where a statement without a day is news of the filing's own day."""
    if len(text) < 60000:
        return cures(flat(text), news=news)
    out, end = [], -1
    for m in CURED.finditer(text):
        if m.start() < end:
            continue
        stop = STOP.search(text, m.end() + 600)
        a, end = max(0, m.start() - BEFORE), stop.end() if stop else len(text)
        for c in cures(flat(text[a:end]), cut=a > 0, news=news):
            if c not in out:
                out.append(c)
    return out


PAPER = re.compile(r"(?i)\b(?:warrants?|notes|debentures|preferred\s+(?:stock|shares|securities)|(?<!voting\s)rights|units)\b")
STOCK = re.compile(r"(?i)\bcommon\s+(?:stock|shares|units)|\bunits\s+(?:of\s+beneficial|representing|of\s+the\s+(?:trust|partnership))|\b(?:trust|partnership)(?:'s)?\s+units|\bordinary\s+shares?|\bclass\s+[a-c]\b|\badss?\b|\b(?:its|company's|our|the)\s+(?:listed\s+)?(?:shares|stock|securities(?!\s+(?:and|&|act|exchange)\b))\b")
BUYS = re.compile(r"(?i)\([^)]*\b(?:compris|consist)\w*[^)]*\)|(?<=\bwarrants)\s+to\s+(?:purchase|buy|acquire)\s+(?:the\s+company's\s+|its\s+|our\s+)?(?:class\s+\w\s+)?(?:common\s+(?:stock|shares)|ordinary\s+shares?)\b|(?:\b(?:each|every)\s+(?:whole\s+)?warrant\b[^.;]{0,120}?|\bexercis\w+\s+(?:for|to\s+purchase|into)\b[^.;]{0,80}?|(?<=\bwarrants)\s+to\s+(?:purchase|buy|acquire)\b[^.;]{0,60}?)\bshares?\b(?:\s+of\s+(?:(?:[\w.&-]+\s+){0,4}?[\w.&-]+'s\s+|its\s+|our\s+)?(?:class\s+\w\s+)?(?:common\s+(?:stock|shares)|ordinary\s+shares?)(?:,\s+par\s+value\s+\$[\d.]+\s+per\s+share)?(?:\s*\([^)]*\))?)?")


FINE = re.compile(r"(?i)\b(?:met|meets|satisf(?:ied|ies))\s+the\s+common\s+(?:stock|shares?)\b|\bcommon\s+(?:stock|shares)\s+(?:(?:has|have)\s+)?(?:met|meets?|satisf(?:ied|ies|y)|compl(?:ied|ies|y))\b|\bcommon\s+(?:stock|shares)\s+will\s+continue\s+to\s+(?:be\s+listed|trade|list)\b")
ONLY = re.compile(r"(?i)\b(?:the|its|our|company's|public)\s+(?:public\s+)?(?:warrants|preferred\s+(?:stock|shares))\b")


DEFS = re.compile(r"""\s*\([^()"]{0,60}"[^()]*"[^()"]{0,40}\)""")      # (the "Class A Common Stock")


def aside(told):
    """Is the notice only about warrants, notes, preferred shares, rights or units, not about the company's shares? The first
    sentence that reports it names such a paper and no share, once the share that a warrant buys is left out; a rule about the
    company itself (its board, its shareholders' votes, its reports) is never such a paper's."""
    first = BUYS.sub(" ", DEFS.sub(" ", told[0])) if told else ""
    return bool(PAPER.search(first) and not STOCK.search(first) and not {"board", "other", "late"} & set(named(first)))


# the company's own decision to give up its listing, in its words to the exchange or otherwise, and its request to the exchange
TELLS = re.compile(r"(?i)\b(?:notif\w+|notice\s+to|informed|advised)\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|exchange)[^.;]{0,120}?\b(?:that\s+(?:it|we|the\s+(?:company|registrant|trust|partnership))\s+(?:intends?\s+to|plans?\s+to|has\s+(?:determined|decided|elected)\s+to|would|will)|of\s+(?:its|our)\s+(?:intent(?:ion)?|decision|election)\s+to)\s+(?:voluntar\w+\s+)?(?:de-?\s?list|withdraw|remove)")
CHOSE = re.compile(r"(?i)\bvoluntar\w+\s+(?:de-?\s?list|withdraw|remov|transfer|terminat)|\bvoluntary\s+(?:de-?\s?listing|withdrawal|transfer|removal)|\bintent(?:ion)?\s+to\s+(?:voluntar\w+\s+)?(?:withdraw|de-?\s?list|transfer|remove)\b"
                   r"|\b(?:board(?:\s+of\s+(?:directors|trustees|managers))?|directors|trustees)\b(?:\s+of\s+[^.;]{0,90}?|\s*\([^)]{0,30}\))*\s+(?:has\s+|have\s+|had\s+|unanimously\s+|also\s+)*(?:determined|made\s+a\s+determination|approved|authorized|decided|elected|resolved|voted|adopted)\b[^.;]{0,160}?\b(?:delist|withdraw\w*\s+(?:of\s+)?(?:the\s+listing|(?:its|our|the)\s+(?:company's\s+)?(?:common|class|shares|stock|securities)))"
                   r"|\b(?:company|we|registrant|partnership|trust)\s+(?:has\s+|have\s+)?(?:determined|decided|elected|intends?|plans?)\s+to\s+(?:voluntar\w+\s+)?(?:de-?\s?list|withdraw)\b|\bpurpose\s+of\s+the\s+form\s+25\b[^.]{0,60}\bdelist"
                   r"|\bto\s+cause\s+the\s+listing\b[^.;]{0,160}?\bto\s+(?:terminate|cease|end)\b|\b(?:company|we|it|registrant|partnership|trust)\s+(?:intends?|plans?)\s+to\s+file\s+(?:an?\s+|the\s+)?form\s+25\b"
                   r"|" + TELLS.pattern[4:])
# a fund, a trust or a blank-check company that ends itself, and its listing with it
CLOSES = re.compile(r"(?i)\b(?:decision|determin(?:ed|ation)|decided|elected|authorized|approved|notif\w+|announc\w+)\b[^.;]{0,170}?\b(?:to|of|and|(?:will|would)\s+(?:be\s+)?)\s+(?:\(?\w{1,3}\)\s*)?(?:voluntarily\s+)?(?:close|dissol\w+|liquidat\w+|(?:prospective\s+)?terminat\w+\s+(?:of\s+)?the\s+(?:funds?|trust))\b"
                    r"|\b(?:funds?|trust)\s+will\s+(?:liquidate|terminate)\b|\bliquidations?\s+of\s+the\s+[^.;]{0,160}?\bfunds?\b")
ASKS = re.compile(r"(?i)\brequest\w*\s+(?:that\s+)?(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|exchange|trading)|\b(?:its|their|our)\s+(?:intent(?:ion)?|decision|election)\s+to\b[^.]{0,60}\b(?:delist|withdraw|remove|transfer)")
MERGED = re.compile(r"(?i)\bmerger\b(?!\s+(?:corp|co\b|company\b|holdings))|\beffective\s+time\b|(?<!initial\s)\bbusiness\s+combination\b|\btender\s+offer\b|\bacquisition\s+(?:of|by)\b|\bholding\s+company\s+(?:reorgani|structure|merger)|\breclassif|\bscheme\s+of\s+arrangement\b|\bexchange\s+agreement\b|\b13e-3\b")
FAILS = re.compile("(?i)" + NOTOK)
LACK = re.compile("(?i)" + LACKS)
BROKE = re.compile(r"(?i)\bchapter\s+(?:7|11|15)\b|\bbankruptcy\b|\b5110\s?\(b\)|\bIM-?\s?5101|\binitial\s+business\s+combination\b")
SHELL = re.compile(r"(?i)\bpublic\s+shell\b|\bpublic\s+interest\b|\b5101\b")


HOPE = re.compile(r"(?i)\b(?:if|(?-i:may)|could|can|intends?|plans?|expects?)\b")
SAME = re.compile(r"(?i)\bnot\s+(?:yet\s+)?regained\b|\beligible|\binitial\s+(?:listing|inclusion)")     # more about a letter told before
UNMET = re.compile(r"(?i)\b(?:not\s+(?:yet\s+)?(?:regained|complied|evidenced|demonstrated)|fail\w*\s+to\s+(?:regain|comply)|did\s+not\s+(?:regain|return\s+to\s+compliance|meet\s+the\s+terms|comply)|continued\s+non-?\s?compliance)")
MORE = re.compile(r"(?i)^\W*(?:additionally|in\s+addition|also|separately|furthermore|moreover)\b|\b(?:additional|separate|further)\s+(?:and\s+separate\s+)?bas[ie]s\b")
SAY = re.compile(r"(?i)\b(?:received|notified|notif(?:y|ying|ication)|notice|letter|determin\w+|informed|advised|provided|granted|accepted|remains\s+subject|staff\s+believes|staff\W?s\s+(?:belief|view|position))\b")


def told_first(x):
    """The day a sentence opens with, "" when it gives none in its first words."""
    return (told_on(x[:90]) or [""])[0]


MET = re.compile(r"(?i)\b(?:meet(?:s|ing)?|met|satisf(?:y|ies|ied|ying)|compl(?:y|ies|ied|ying)\s+with)\b[^.;]{0,260}?\b(?:with\s+the\s+exception\s+of|except|other\s+than)\b")     # "meets all of them, except ..."


def newly(told, retold=False):
    """Listing rules that a filing reports as newly not met, in the order told. Left out: what it retells from an earlier filing
    ("as previously disclosed", or a day more than 30 days before the latest one told) and what it only plans or hopes. A
    sentence without a day goes with the one before it. retold: the rules of the older letters instead."""
    last, out, old = max((told_first(x) for x in told), default=""), [], False
    for x in told:
        d, bad = told_first(x), FAILS.search(one(x))
        old = bool(BACK.search(x)) or (dt.date.fromisoformat(last) - dt.date.fromisoformat(d) > dt.timedelta(30) if d else old)
        if old == retold and bad and not SAME.search(x) and not HOPE.search(RANGE.sub(" ", x[:bad.start()])) and not cured_all(x, True):
            out += [k for k in (about(x) if retold else named(MET.sub(" ", x))) if k not in out]
    return out


def about(x):
    """The listing rules a sentence is about, without the one that only rules out a second grace period."""
    x = re.split(r"(?i)\b(?:in|not\s+)?eligible\b|\binitial\s+(?:listing|inclusion)|\bto\s+qualify\b|\b(?:required|needs?|ha(?:s|ve))\s+to\s+meet\b|\bmust\s+meet\b", MET.sub(" ", x))[0]
    return named(x) or [k for k in [reason(x)] if k != "other"]


NEWS_NOT = re.compile(r"(?i)^\W*(?:if|in\s+the\s+event|there can be no assurance|although there)\b|\bforward-looking\b|\binclud\w*,?\s+but\s+(?:is\s+|are\s+)?not\s+limited|\bfactors\b[^.]{0,80}\b(?:include|could|may)\b|\brisks\b[^.]{0,60}\binclud(?:e|es|ing)\b"
                      r"|\bin\s+the\s+case\s+of\s+a\s+(?-i:C|c)ompany\s+whose\b|\b(?:in|of)\s+an?y?\s+listed\s+(?:security|company|issuer)\b[^.]{0,200}\bif\b|\bif\s+(?:its|their)\s+(?:average\s+)?closing\s+(?:bid\s+)?price\s+(?:is|falls|drops)\b"
                      r"|\bin\s+the\s+event\s+(?:that\s+)?(?:the\s+company|we|it)\s+(?:again\s+)?fails?\s+to\s+(?:maintain|remain)\b")      # what could happen, or what the exchange does in general


SOON = re.compile(r"(?i)\b(?:is|are)\s+(?:currently\s+)?appealing\b|\b(?:intends?|plans?|expects?|will|has|have)\b")
TIMEUP = re.compile(r"(?i)\b(?:until|by|through|before|prior\s+to|no\s+later\s+than|expir\w+\s+on|end(?:s|ing)\s+on)\s+(" + DAY + ")")


def counts(text, filed):
    """The listing rules for which a filing still counts time on the day it was made ("we have until February 24, 2026 to regain
    compliance with the MVLS Requirement"), however well the company may meet all the others."""
    out, last = [], dt.date.fromisoformat(filed).toordinal() + 400 if filed else 0
    for m in TIMEUP.finditer(text) if filed else ():
        day = dates(m.group(1))
        if not day or not filed < day[0] or dt.date.fromisoformat(day[0]).toordinal() > last:
            continue
        sen = sentences(flat(text[max(0, m.start() - 1500):m.end() + 400]))
        i = next((i for i in range(len(sen) - 1, -1, -1) if re.sub(r"\s+", " ", m.group(1)) in sen[i]), None)
        if i is None or not re.search(r"(?i)\bcomplian|\bdelist", sen[i]) or not re.search("(?i)" + SHORT, " ".join(sen[max(0, i - 3):i + 1])):
            continue
        out += next((k for y in [sen[i]] + sen[max(0, i - 3):i][::-1] if (k := about(y))), [])
    return sorted(set(out))


LETTER = re.compile(r"(?i)^\W*(?:\w\)\s*)?on\s+(" + DAY + r")|\b(?:received|notified|notice|notification|letter|informed|advised)\b[^.;]{0,90}?\b(?:on|dated)\s+(" + DAY + ")")


def letter_day(x):
    """The day on which a sentence says that a letter came, "" when it gives none."""
    m = LETTER.search(x)
    return dates(m.group(0))[0] if m and dates(m.group(0)) else ""


CAME = re.compile(r"(?i)\b(?:on|dated)\s+" + DAY + r"[^.;]{0,200}?\b(?:received|notified|informed|advised)\b")


THIS = re.compile(r"(?i)\bthis\s+(?:matter|deficiency|failure|non-?\s?compliance)\b")
GROUNDS = re.compile(r"(?i)\b(?:determination|decision)\s+(?:was|is)\s+based\s+(?:up)?on\b|\bconcerns?\b[^.;]{0,90}?\b(?:ability\s+to\s+(?:sustain|maintain)\s+compliance|non-?\s?compliance)\b|\b(?:staff|nasdaq|nyse|letter|notice)\s+also\s+(?:cited|referenced)\b")
ONEMORE = re.compile(r"(?i)^\W*(?:(?:however|accordingly|pursuant|as\s+a\s+result|therefore)\b[^.;]{0,90}?,\s+)?(?:this|these|such)\b[^.;]{0,80}?" + BASIS)


def grounds(sen):
    """{listing rule: the sentence} for the rules that a delisting letter names as further grounds, next to a bankruptcy, an empty
    company or another rule."""
    out = {}
    for x, y in zip(sen, sen[1:] + [""]):
        if not NEWS_NOT.search(x) and (GROUNDS.search(x) or decided(x) and not BACK.search(x) or ONEMORE.search(y)):
            out = {**{k: x for k in named(x) if k != "other"}, **out}
    return out


SENT = re.compile(r"(?i)^\W*(?:this|the)\s+(?:\w+\s+)?(?:letter|notice|notification|determination|decision)\s+(?:was|is)\s+(?:sent|issued|based|made|given|pursuant)\b")      # "This Letter was sent pursuant to an earlier notification letter warning the Company that ..."


def matters(told, warns, sen, files):
    """The listing rules a filing says are not met, the news first: ([(reason, has the exchange decided to remove or suspend the
    shares because of it?)], has a hearings panel let the company stay for now?, the day of its word when a newer notice follows it). files: sentences in which the exchange files
    the form that ends the listing"""
    when, let = [], panel(sen)                  # the day of each sentence; one without a day goes with the one before it
    for x in told:
        when.append(told_first(x) or max(told_on(x), default=when[-1] if when else ""))
    stay = max([(when[i], i) for i, x in enumerate(told) if x in let], default=None)
    marks = lambda x: next((y for y in sen[:sen.index(x)][::-1] if BACK.search(y) or told_first(y)), "")       # an undated "the Company appealed" belongs to the last sentence with a day
    ends = [i for i, x in enumerate(told) if decided(x) or x in files or appeals(x) and (told_on(x) or SOON.search(APPEALS.search(one(x)).group(0)) or not BACK.search(marks(x)))]
    ground = [re.search("(?i)" + BASIS, x) for x in told]      # "the equity deficiency serves as an additional basis for delisting"
    again = lambda x: not SAY.search(x) and sen.index(x) > 0 and BACK.search(sen[sen.index(x) - 1])
    ends = [i for i in ends if not (ground[i] and again(told[i]))]        # retold with the older letter just before it
    ends = [i for i in ends if not stay or (when[i], i) > stay]      # a decision before the panel's word is lifted by it
    for x in [told[i] for i in ends[:1]]:       # removed for its bankruptcy or as a shell: older letters count only when the decision cites them
        at = sen.index(x)
        rule = at and UNMET.search(sen[at - 1]) and about(sen[at - 1])       # "has not regained compliance with Rule 5550(b)(2). Accordingly, ..."
        empty = [y for y in told[:told.index(x)] if SHELL.search(y) and not BACK.search(y)]
        if empty and reason(x) == "other" and re.match(r"(?i)\W*(?:accordingly|as\s+a\s+result|therefore|consequently)\b", x):      # called a shell, with more shortfalls told before "Accordingly, ..."
            return [("other", True)] + [(k, True) for k in dict.fromkeys(k for y in told[told.index(empty[0]):told.index(x)] if not BACK.search(y) for k in about(y))], False, ""
        if BROKE.search(x) or reason(x) == "other" and not rule and (SHELL.search(x) or BROKE.search(" ".join(sen[max(0, at - 1):at + 2]))):
            also = grounds(sen)
            return [("other", True)] + [(k, k in also) for k in dict.fromkeys([*also, *newly(told)]) if k != "other"], False, ""
    before = lambda x: next((about(y) for y in sen[max(0, sen.index(x) - 2):sen.index(x)][::-1] if y in warns and about(y)), [])      # "this deficiency"
    what = []                                   # the rules each sentence is about: those it names, for "the Rule" those named before it, else those of the sentences up to the next one told
    for x, g, after in zip(told, ground, [sen.index(x) for x in told[1:]] + [len(sen)]):
        well = rules_met(x, cure_at(x), []) if cured_all(x, True) else []
        what.append([k for k in (nearest(x[:g.start()]) if g else []) or about(x) if k not in well] or (before(x) if THIS.search(x) else []) or (what[-1] if what and re.search(r"(?i)\b(?:the|this|such)\s+(?:\w+\s+)?(?:rule|requirement)\b", x) else [])
                    or next((named(y) for y in sen[sen.index(x) + 1:after] if not any(what) and y in warns and named(y) and not BACK.search(y)), []))
    over = []                                   # the rules the decision is about: those it names, else those a sentence before it calls still not met, else those told after it
    calls = [i for i in ends if decided(told[i]) and told[i] not in files]
    newer = lambda i: any(UNMET.search(told[j]) and what[j] for j in range(max([j for j in calls if j < i], default=i) + 1, i))      # one more rule was judged since that decision
    for i in [i for i in ends if i in calls or told[i] not in files and (not any(j < i for j in calls) or newer(i))] or ends:      # an appeal is about the decision told before it
        up, down = [[j for j in part if what[j] and (j == i or told[j] not in let and not (j > i and ground[j]))] for part in (range(i, -1, -1), range(i + 1, len(told)))]
        if any(re.search(r"(?i)\badditional\s+(?:and\s+separate\s+)?basis\b", y) for y in told[:i]):       # it names two reasons
            over += [k for j in up for k in what[j] if UNMET.search(told[j])]
        known = lambda ks: ks if decided(told[i]) else [k for k in ks if not any(k in what[j] and when[j] > when[i] for j in range(len(told))) or any(k in what[j] and when[j] <= when[i] for j in range(len(told)) if j != i)]      # an appeal reaches no shortfall that the exchange told only later
        over += known(what[next(iter([j for j in up[:1] if j == i] + [j for j in up if ground[i] and not BACK.search(told[j])] + [j for j in up if UNMET.search(told[j])] + [j for j in up if not MORE.search(told[j])] + up
                               + [j for j in down if SENT.search(told[j])] + [j for j in down if DELIST.search(one(told[j]))] + [j for j in down if UNMET.search(told[j])] + down), i)])
    first = (told or warns)[0]
    later = [x for x in warns if sen.index(x) >= sen.index(first)]
    base = next((k for x in [y for y in later if not BACK.search(y)] + later + warns for k in about(x)), None) or reason(" ".join(sen[:6]))
    still = max([x for x in told if told_first(x) and UNMET.search(x) and not BACK.search(x) and not cured_all(x, True)], key=told_first, default="")      # the news is that an older shortfall goes on
    news = newly(told) or (about(still) if BACK.search(first) else [])
    main = (over + news + about(first) + [base] if BACK.search(first) else about(first) + over + [base])[0]
    rules = list(dict.fromkeys([main] + over + news))
    if main != "other" and GROUND.search(first) and FAILS.search(one(first)) and not BACK.search(first) and not about(first):      # past its 36 months, and short of a listing standard as well
        rules, over = ["other"] + rules, over + ["other"]
    fresh = stay and any(LACK.search(x) and about(x) and not BACK.search(x) and any(dates(m.group(0))[0] > stay[0] for m in CAME.finditer(one(x))) or
                         BACK.search(x) and when[i] > stay[0] and DELIST.search(one(x)) for i, x in enumerate(told))
    # a notice after the panel's word, or one more "basis for delisting", is a new matter: the panel's word still lifts the decisions before its day
    return [(k, bool(ends) and (k in over or not over and k == main)) for k in rules], bool(stay and not ends and not fresh), stay[0] if stay and (fresh if not ends else all(ground[i] for i in ends)) else ""


MENDED = re.compile(r"(?i)\b(audit|compensation|nominating)\s+committee\s+(?:deficiency|non-?\s?compliance|matter)\s+(?:has|had|was|is)\b")
SEATS = {"audit": r"audit\s+committee|5605\s?\(c\)", "compensation": r"compensation\s+committee|5605\s?\(d\)", "nominating": r"nominat|5605\s?\(e\)", "majority": r"majority|5605\s?\(b\)"}


def half(y, x):
    """Does y say that one committee's shortfall is mended while x names another rule about the board as well?"""
    m = MENDED.search(y)
    return bool(m) and any(re.search("(?i)" + p, x) for k, p in SEATS.items() if k != m.group(1).lower())


TERM = re.compile(r"(?i)\b(?:30|thirty)\s*(?:\(30\)\s*)?-?(?:consecutive|trading|business)\b")
AGAIN = re.compile(r"(?i)\b(?:additional|second|further|another|remaining|extension|extended)\b[^.;]{0,80}?\b(?:180|six)\b|\b(?:180|six)\b[^.;]{0,60}?\b(?:extension|additional)\b")
PLAN45 = re.compile(r"(?i)\b(?:45|forty[\s-]five)\s*(?:\(45\)\s*)?(?:calendar\s+)?days?\b[^.;]{0,120}?\bplan\b")


ACCEPTS = re.compile(r"(?i)\baccept(?:ed|s|ing|ance)\b[^.;]{0,120}?\bplans?\b|\bplans?\b[^.;]{0,90}?\baccepted\b")


GIVEN = re.compile(r"(?i)\b(?:180|one\s+hundred\s+(?:and\s+)?eighty)\b[^.;]{0,30}?\bday")
LONGER = re.compile(r"(?i)\bgrant\w*\b|\bexten(?:sion|ded)\b|\bconfirm\w*\s+(?:the\s+company's|its|our)\s+(?:non-?\s?compliance|deficiency|failure)\b")


def begins(sen, told):
    """{reason: day of the letter} for each first notice about the share price or the company's size: a letter that counts 30 days
    below the line, gives 180 days from its own day, or asks for a plan within 45 days. An exchange sends a first notice only when no older one about the
    same rule is running, so what came before has ended, whether or not the company said so. About the board, or a rule of its
    own such as voting rights, every letter counts that grants, accepts and decides nothing."""
    out = {}
    for x in told:
        d, rest = told_first(x), sen[sen.index(x):]
        if d and not BACK.search(x) and not SAME.search(x) and not AGAIN.search(x) and not decided(x) and not appeals(x) and not stayed(x) and not ACCEPTS.search(x) and not re.search(r"(?i)\b(?:not|fail\w*\s+to)\s+regain\b", x):
            told_next = next((i for i, y in enumerate(rest) if i and told_first(y)), len(rest))
            fresh = any(GIVEN.search(y) and not AGAIN.search(y) and any(170 <= (dt.date.fromisoformat(z) - dt.date.fromisoformat(d)).days <= 190 for z in dates(y)) for y in rest[:told_next])
            out.update({k: d for k in about(x) if fresh and k in ("price", "size")})
            out.update({k: d for k in about(x)[:1] if k in ("price", "size") and (TERM.search(x) or k == "size" and any(PLAN45.search(y) for y in rest[:8])) or k in ("board", "other") and not LONGER.search(x)})
    return out


NOTIME = re.compile(r"(?i)\b(?:not\s+(?:be\s+)?|in)eligible\s+(?:for|to\s+(?:receive|have))\s+(?:any|an?|the)\s+(?:(?!second\b|additional\b|further\b|extended\b)[\w()-]+\s+){0,5}?(?:period|days)\b|\b5810\s?\(c\)\s?\(3\)\s?\(A\)\s?\(iv\)")


def recounts(told):
    """{"price": day of the letter} when a letter counts 30 days below $1 again, whatever it decides. Without a reverse split
    before it, the exchange first gives the company 180 days; with one it decides at once, about a new shortfall."""
    return {k: d for x in told for d in [told_first(x)] if d and TERM.search(x) and not BACK.search(x) and not AGAIN.search(x) and not UNMET.search(x) for k in about(x)[:1] if k == "price"}


QUOTED = re.compile(r"\bOTC\s?(?:QB|QX|ID|Markets?)?\b")
NATIONAL = re.compile(r"(?i)\bnasdaq\b|\bnyse\b|\bnew\s+york\s+stock\b|\bcboe\b")


def titled(x):
    """Is this "sentence" only the title of the item?"""
    return len(x) <= 170 and bool(re.search(r"(?i)\bfail\w*\s+(?:to?\s+)?satisfy\b|\btransfer\s+of\s+listing\b|^\W*notice\s+(?:of|or)\s+(?:a\s+)?(?:delisting|non-?\s?compliance|default)\b", x)) and not re.search(r"(?i)\b(?:received|notified|company|we|our|its?|was|were|has|had|20\d\d)\b", x)


PLACES = (r"\bnasdaq\b", r"\bnyse\s+(?:american|mkt|amex)\b", r"\bnyse\b(?!\s+(?:american|mkt|amex|arca|texas))|\bnew\s+york\s+stock\s+exchange\b(?!\s+american)", r"\bcboe\b")


def moves(sen):
    """Does the company say that it moves its shares to another US exchange? A Form 25 then ends the old listing, not the trading."""
    return any(OWN.search(x) and MOVE.search(x) and sum(bool(re.search("(?i)" + p, x)) for p in PLACES) > 1 and not aside([x]) and not NEWS_NOT.search(x) for x in sen[:5])


MARKET = r"\b(?:nasdaq|nyse|new\s+york\s+stock\s+exchange|cboe)"
THERE = r"\b(?:(?!\b(?:otc|over[- ]the[- ]counter|pink|tsx|toronto)\b)[^.;])"      # up to the US exchange, not past another market
FORLISTING = r"(?:for\s+(?:the\s+)?(?:initial\s+|re-?|original\s+|new\s+)?listing|to\s+(?:re-?)?list)\b"
STARTED = re.compile(r"(?i)\b(?:(?:commenced|began|begun|started)\s+(?:to\s+(?:trade|be\s+(?:listed|traded))|trading)|(?:was|were|became)\s+(?:listed|approved\s+for\s+(?:initial\s+)?listing))" + THERE + r"{0,90}?" + MARKET)
ADMITTED = re.compile(r"(?i)" + MARKET + r"\b[^.;]{0,160}?\bapproved\b[^.;]{0,60}?\bapplication\b[^.;]{0,60}?\b" + FORLISTING + r"|\bapplication\b[^.;]{0,60}?\b" + FORLISTING + r"[^.;]{0,160}?\b(?:was|were|has\s+been|had\s+been)\s+approved\b"
                      r"|\b(?:was|were|has\s+been|had\s+been|been)\s+approved\s+(?:by\s+[^.;]{0,30}?)?" + FORLISTING + r"[^.;]{0,60}?" + MARKET)
TRADES = re.compile(r"(?i)\b(?:will|(?:is|are)\s+expected\s+to|expects?\s+(?:to|that)[^.;]{0,60}?)\s*(?:(?:begin|commence|start)(?:\s+(?:regular[- ]way\s+)?trading|\s+to\s+(?:trade|be\s+(?:listed|traded))|\s+on)|be\s+(?:listed|traded)|trade)" + THERE + r"{0,120}?" + MARKET + r"|\b(?:is|are)\s+(?:now\s+|currently\s+)?(?:listed|approved\s+for\s+listing|traded)\b[^.;]{0,60}?" + MARKET)
BYGONE = re.compile(r"(?i)\b(?:prior\s+to|before|until|historically|previously|formerly|if|(?-i:may)|could|cannot|no\s+assurance|conditions?|conditional|conditioned)\b")
AWAY = re.compile(r"(?i)\bdelist|\bsuspen|\bproceedings\b")
TIERS = re.compile(r"(?i)\btransfer\w*\b[^.;]{0,200}?\b(?:capital|global)\s+(?:select\s+)?market")
ROUTINE = re.compile(r"(?i)\bsplit|\bconsolidation|\btransfer|\bchang\w+\s+(?:its|our|the\s+company's)\s+(?:corporate\s+)?name\b|\bsymbol\b[^.;]{0,160}?\bto\s+change\b|\bnew\s+(?:ticker\s+|trading\s+)?symbols?\b|\bnew\s+(?:corporate\s+)?name\b|\bname\s+change|\bcusip\b|\badditional\s+shares\b|\bsubject\s+to\s+(?:official\s+)?notice|\binitial\s+public\s+offering\b|\bipo\b|\bresum")


def listed(text, filed):
    """What an 8-K says of a new listing of the company's shares on a US exchange: [day or "", is it news by itself?, sentence], None
    when it says nothing. News by itself is that trading began within the last 60 days, or that the exchange has approved the
    company's application, apart from splits, new names and transfers between Nasdaq's markets. The rest ("are listed on Nasdaq under the symbols ...") counts only in the
    filing that reports a blank-check company's merger. The day is the one on which trading began, "" for the filing's own."""
    out, recent, tier = [], lambda d: dt.date.fromisoformat(filed) - dt.date.fromisoformat(d) <= dt.timedelta(60), bool(TIERS.search(flat(text)))
    for x in sentences(flat(text)):
        start, done = STARTED.search(x), ADMITTED.search(x)
        if (start or (done or TRADES.search(x)) and not AWAY.search(x)) and not BYGONE.search(x) and STOCK.search(BUYS.sub(" ", x)):
            days = [d for d in dates(x) if d <= filed]
            out.append((bool(done and not start or not tier and days and recent(max(days))) and not ROUTINE.search(x), max(filter(recent, days), default=""), x))
    if not out:
        return None
    news = max(out, key=lambda v: v[:2])
    return [max(v[1] for v in out if v[0] == news[0]), news[0], news[2]]


CALLS = re.compile(r"(?i)\b(?:nasdaq|nyse|new\s+york\s+stock|panel|staff|exchange)\b")
JUDGES = re.compile(r"(?i)\b(?:panel|council|hearings?|general\s+counsel)\b")      # else the exchange's staff, which gives time after a plan
DAYS30 = re.compile(r"(?i)\b(?:last|preceding|previous|prior|past|for)\s+(?:(?:the|a|an|period\s+of)\s+)*(?:thirty|3\d)\b[^.;]{0,40}?\b(?:business|trading)\s+days")


WORD = re.compile(r"(?i)\b(?:panel|council)(?:'s)?\s+(?:determination|decision|grant|extension)\b")


MEDICAL = re.compile(r"\b(?:FDA|CMS|CE-?\s?[Mm]ark|510\(k\)|[Bb]reakthrough\s+[Dd]evice)\b")
ASOF = re.compile(r"(?i)\b(?:as\s+of|ended|ending)\s+" + DAY)
HEARING = re.compile(r"(?i)\bhearing\b[^.;]{0,60}?\bon\s+(" + DAY + ")")


def fate(text, filed, news=False, skip=""):
    """What a filing tells outside its item 3.01 about the fate of the listing: [(day, may the company stay?, rules, sentence)].
    A hearings panel's word that lets it stay, with the rules this is about, or the exchange's decision to remove the shares when
    the sentence names the rule and the day of the letter. The panel's word without a day has the day of the grant told before it,
    or a later one told in the two sentences before (also the day of the hearing); in an 8-K (news) that of the last letter told before it, else the filing's own. Time that the exchange's staff
    gives has no rules here: it is the panel's word only for a matter that was decided. A sentence that counts 30 days below a
    limit is a first notice, whatever it calls the letter. skip: the words of the item 3.01, read by listing()."""
    out, sen, own = [], sentences(flat(text)), set(sentences(flat(skip))) if skip else ()
    for i, x in enumerate(sen):
        if x in own or not CALLS.search(x) or NEWS_NOT.search(NOAPPEAL.sub(" ", x)) or MEDICAL.search(x):
            continue
        stays = stayed(x)
        rules = (covers(sen, [x]) if JUDGES.search(x) else []) if stays else about(x) if decided(x) and not (DAYS30.search(x) and not re.search(r"(?i)\bdelist", x)) else []
        if not stays and not rules or aside([x]):
            continue
        just = re.search(r"(?i)\bon\s+(" + DAY + r")\s*,?\s+(?:(?:the|nasdaq|nyse|exchange|hearings?|listing|qualifications)(?:'s)?\s+)*$", x[:GRANT.search(x).start()]) if stays and GRANT.search(x) else None
        day = just and max(dates(just.group(1)), default="") or told_first(x) or letter_day(x)
        if stays and not day:                   # not a day by which something is due
            day = max((d for d in dates(TIMEUP.sub(" ", x[:GRANT.search(x).end()] if GRANT.search(x) else x)) if d <= filed), default="")
        if stays and not day:                   # "the Panel's determination to grant our request is subject to conditions": the grant told before
            same = max((d for d, ok, _, _ in out if ok), default="")
            before = [d for y in sen[max(0, i - 2):i] for d in [told_first(ASOF.sub(" ", y)) or letter_day(y)] + [dates(m.group(1))[0] for m in HEARING.finditer(y) if dates(m.group(1))]] + ([letter_day(y) for y in sen[:i]] if news else [])
            day = same if same and WORD.search(x) else max([same] + [d for d in before if d and d <= filed]) or news and filed
        if day and day <= filed:
            out.append((day, stays, rules, cut(x, (GRANT if stays else DELIST).pattern[4:])))
    return out


GROUND = re.compile(r"(?i)\bpublic\s+interest\s+concern|\bpublic\s+shell\b|\ban?\s+\W?shell\s+company\b|\b(?:IM-)?5101\b|\b102\.06")
SPENT = re.compile(r"(?i)\b(?:not\s+(?:yet\s+)?|fail(?:ed|ure)\b[^.;]{0,30}?\bto\s+)(?:complete|consummate)d?\s+(?:its|an?|the|one\s+or\s+more)\s+(?:initial\s+)?business\s+combinations?\b")      # the time of a blank-check company is up


def ground(told):
    """Does a notice name a ground for removal that is no listing standard: the exchange has public interest concerns, the company
    has become a shell, a blank-check company has run out of its 36 months? Not a bankruptcy, which has an event of its own."""
    return any(GROUND.search(x) or SPENT.search(x) for x in told) and not any(re.search(r"(?i)\b5110\b|\bbankrupt|\bchapter\s+(?:7|11)\b", x) for x in told)


FEES = re.compile(r"(?i)\b5250\s?\(f\)|\b(?:listing|annual|past\s+due|certain|required|unpaid|outstanding)\s+(?:\w+\s+)?fees?\b")
PAID = re.compile(r"(?i)\b(?:the\s+company|we|it)\s+(?:(?:has|have|had|since|subsequently|then|now|fully|already)\s+)*(?:paid|remitted|wired)\s+(?:the|its|our|all|such|these|those)\s+(?:(?!hearings?\b)[\w'-]+\s+){0,5}?(?:balance|fees?|amounts?|invoices?)\b")


def paid(sen):
    """Has the company paid the exchange's fees by the time it reports the notice about them? Not "if it paid", not the fee for a hearing."""
    return any(FEES.search(x) for x in sen) and any(m and not COND.search(x[:m.end()]) for x in sen for m in [PAID.search(x)])


# a report that was filed, but whose audit or review does not count
INVALID = re.compile(r"(?i)\b(?:10-[kq]|(?:annual|quarterly)\s+report|financial\s+statements)\b(?:[^.;]|\.(?=\d)){0,200}?\b(?:(?:was|were|had|has|have)\s+not\s+(?:been\s+)?(?:reviewed|audited)|(?:was|were|had\s+been)\s+audited\s+by|"
                     r"without\s+(?:(?:the|a|an|any|having)\s+)*(?:required\s+)?(?:review|audit)|did\s+not\s+(?:include|contain)\b[^.;]{0,80}?\b(?:audit|review)\w*)\b")


def listing(s):
    """What an item 3.01 section reports: {"warn": [(reason, has the exchange decided to remove or suspend the shares because of
    it? an appeal may be running)], "stay": a hearings panel has let the company stay for now, "cured": [reasons], "leave": the
    company itself gives up its listing, "move": it goes to another US exchange}. A filing with nothing but the panel's word has "stay" and no "warn";
    "stays": further rules that the panel's word is about; "lift" is the day of the panel's word when the filing also tells a newer notice; "own": the reason "other" is a rule of its own, unpaid
    fees, voting rights or a ground of its own (see ground), not one that the filing leaves unnamed; "new": the first notices among the warnings, with the day of
    the letter (see begins), and the decisions about a new shortfall, for which the exchange gives no time to recover; "again":
    decisions that count 30 days again without saying so; "back": what it only retells from an older letter, [(reason, had the
    exchange decided?, day of the letter, sentence)], for the case that no filing told it before. An exchange switch, a deal, a routine step or a notice that is only about warrants,
    notes or preferred shares gives nothing. One filing can close one matter and leave or open another."""
    s = s[:7000]
    for x in sentences(s):
        if LOOSE.search(x) and named(x) == ["float"]:
            s = re.sub(r"\b(5450\s?\(b\)\s?\(\d\))(?!\s?\([A-C]\))", r"\1(C)", s)
            break
    s = re.sub(r"(?i)\b802\.01\s?~?B,?\s+(?:and|or|&)\s+(?=(?:section\s+)?102\.06)", "", s)      # there it stands for the time limit, not for the company's size
    for x in filter(titled, sentences(s)):
        s = s.replace(x, " ", 1)
    sen = sentences(s)
    s = re.sub(r"\s*¶\s*", " ", s)
    none = {"warn": [], "stay": False, "lift": "", "own": False, "new": {}, "again": {}, "cured": [], "leave": False, "move": moves(sen), "stays": [], "back": []}
    let = panel(sen)
    asked = lambda x: ASKS.search(x) or MERGED.search(x) or re.match(r"(?i)\W*(?:as\s+a\s+result|accordingly|therefore|consequently|thus)\b(?!\s+of\b)", x) and x in sen[1:] and ASKS.search(sen[sen.index(x) - 1])      # "requested that Nasdaq suspend trading. As a result, ..."
    hard = lambda x: LACK.search(x) or not asked(x) and (appeals(x) or DELIST.search(HALT.sub(lambda m: m.group(0) if SPENT.search(x) or re.search(r"(?i)\bunless\b[^.]*\b(?:appeal|hearing)", x) else " ", one(x))))
    warns = [] if not any(map(hard, sen)) else [x for x in sen if (WARN.search(x) and (LACK.search(x) or not asked(x)) or appeals(x) or x in let) and not NEWS_NOT.search(NOAPPEAL.sub(" ", x))]
    bad = [i for i, x in enumerate(sen) if x in warns]
    files = [x for i, x in enumerate(sen) if (i > bad[0] if bad else not any(asked(y) or DEAL.search(y) for y in sen)) and FORM25.search(x) and not asked(x) and not re.search(r"(?i)\b(?:unless|if|expects?|anticipates?)\b", x[:FORM25.search(x).start()])]
    warns = [x for x in sen if x in warns or x in files]
    told = [x for x in warns if SAY.search(x) or decided(x) or appeals(x) or x in let or x in files]
    chose = [x for x in sen[:7] if gives_up(x)] or [x for x in sen[:7] if not told and CLOSES.search(one(x)) and not decided(x)]
    first = next((x for x in told if x not in chose and not BACK.search(x)), None)
    if chose and (not first or sen.index(chose[0]) <= sen.index(first) or told_first(chose[0]) > (told_first(first) or "9")):
        words = " ".join(chose)
        if (STOCK.search(words) or not PAPER.search(words)) and not re.search(r"(?i)\bsolely\b|\bonly\s+(?:the|its)\b", words) and not MOVE.search(s) and not MERGED.search(" ".join(sen[:4] + chose)):
            return {**none, "leave": True}
    warns, told = [[x for x in part if not gives_up(x)] for part in (warns, told)]      # a move to another exchange, or a step of a deal
    told_before = re.compile(r"(?i)^\W*(?:previously|as\s+disclosed)\b|\bas\s+previously\b|\bpreviously\b.{0,40}$")
    cured = [((d or "").rstrip("+") or None, k, x) for d, k, x in cures(s, here=True) if not told_before.search(x[:(cure_at(x) or moved(x)).start()])]
    news = [(k, x) for _, k, x in cured]
    if len(told) > 1 and not aside(told):       # the shares and, apart from them, the warrants
        paper = [x for x in told[1:] if ONLY.search(x) and aside([x])]
        if paper and FINE.search(s):
            warns = []
        warns, told = [[x for x in part if x not in paper] for part in (warns, told)]
    if told and QUOTED.search(told[0]) and not NATIONAL.search(" ".join(told)):
        warns = []                              # the notice comes from the OTC market, which is no exchange
    if not warns or aside([x for x in told if LACK.search(x) or decided(x)]) or not told and (DEAL.search(" ".join(sen[:3])) or any(OWN.search(x) for x in sen[:4])) and not any(re.search(r"(?i)\bto\s+regain\s+compliance\b", x) and about(x) for x in warns):
        stay = not news and not any(map(hard, sen)) and bool(let)
        return {**none, "stay": stay, "stays": covers(sen, let) if stay else [], "cured": [k for k, _ in news]}      # the panel's word alone, no failing told
    warn, stay, lift = matters(told, warns, sen, files)
    warn = [(k, d) for k, d in warn if k != "other"] if FEES.search(" ".join(told)) and paid(sen) else warn
    if news:
        rest, day = s[s.find(news[0][1]) + len(news[0][1]):], cured[0][0] or ""
        # a notice told after the statement counts as a new one, unless it is the older letter that the statement answers
        new = re.compile(r"(?i)\breceived\s+(?:a|an|another)\b[^.]{0,200}?(?:notice|letter|notification)[^.]{0,400}?(?:" + NOTOK + r")|remains\s+subject\s+to\s+(?:a\s+)?grace\s+period")
        was = re.compile(r"(?i)\bprior\s+to\b|\bpreviously\b|\bhad\s+(?:previously\s+)?received\b|\bearlier\b")
        fresh = next((m for m in new.finditer(rest) if (lambda y: not was.search(y) and not cured_all(y, True) and (dates(y) or ["9"])[0] >= day)(next((y for y in sentences(rest) if m.group(0)[:60] in y), m.group(0)))), None)
        # still open: a matter that no statement names, or a notice dated after a statement that opens with its own date or looks back
        lately = max([letter_day(y) for y in sen] + [d or "" for d, _, _ in cured])       # a date after the last letter is a deadline or a slip
        place = lambda y: s.find(re.sub(r"\s*¶\s*", " ", y))
        letter = lambda y: re.search(r"(?i)\b(?:receiv|notif|inform|advis|confirm|determin|letter|notice)", y)      # else the company's own "has regained compliance", said of the day of the filing
        older = lambda d, y, x: (letter(y) or place(y) < place(x)) and ((dates(y[:60]) or ["9"])[0] if not (d and re.search(r"(?i)\b(?:previous|prior|earlier)", y)) else d) < next((z for z in dates(x) if z <= (lately or "9")), "")
        left = [r for x in told + [x for x in warns if x not in told and REMAINS.search(x)] for r in about(x) if all(k not in ("any", r) or older(d, y, x) or REMAINS.search(x) and place(x) > place(y) or k == r == "board" and half(y, x) for d, k, y in cured)]
        main = reason(fresh.group(0) + rest[fresh.end():fresh.end() + 300], " ".join(told)) if fresh else left[0] if left else None
        gone = {k for k, _ in news}
        keep = [(k, x) for k, x in warn if k != main and k != "other" and k not in gone and "any" not in gone]
        warn = [(main, dict(warn).get(main, any(x for _, x in warn) and not keep))] + keep if main else keep if left else []
        since = max(d or "9" for d, _, _ in cured)
        if not warn and "any" not in gone and any(decided(x) and letter_day(x) > since for x in told):      # one rule was met again, and the decision that came later rests on another
            warn = [(next((k for k in named(s) if k not in gone), "other"), True)]
    over = {k for k, _ in news}
    back = [(k, *next((bool(decided(BACK.sub("", x))), told_first(x), x) for x in told if k in about(x) and LACK.search(x))) for k in newly(told, True) if k not in {*dict(warn), *over, "other"} and "any" not in over]
    count, once = {k: d for k, d in recounts(told).items() if dict(warn).get(k)}, any(NOTIME.search(x) for x in sen)
    apart = {k: d for k, d in count.items() if any(decided(x) and letter_day(x) > d for x in told) and not any(decided(x) and told_first(x) == d for x in told)}      # a letter of its own, told together with the decision that followed on it
    return {**none, "warn": warn, "stay": bool(warn and stay), "stays": [k for k in covers(sen, let) if k not in dict(warn)] if warn and stay else [], "lift": lift if warn else "", "own": "other" in dict(warn) and (any("other" in named(x) for x in warns) or ground(told) or ground(warns)),
            "back": back, "new": {**{k: d for k, d in begins(sen, told).items() if dict(warn).get(k) is False or k == "board" and k in dict(warn)}, **(count if once else apart)}, "again": {} if once else {k: d for k, d in count.items() if k not in apart}, "cured": [k for k, _ in news]}


REMAINS = re.compile(r"(?i)\b(?:remain(?:s|ed)?|continue[sd]?\s+to\s+be|(?:is|was)\s+still)\s+(?:\w+\s+)?(?:delinquent|deficient|non-?\s?compliant|(?:not\s+in|out\s+of)\s+compliance)\b")      # "Nasdaq stated further that the Company remained delinquent in filing its Form 10-Q"


def over_since(words, said):
    """The listing rules that an item 3.01 still holds against the company although another part of the same filing tells that
    they are met: a statement with a day of its own, after the last letter about that rule in the item. Reports and board seats are
    left out: there can be several, some of them still missing. said: cures()."""
    sen = sentences(re.sub(r"\s*¶\s*", " ", words))
    inside, told = {x[:300] for x in sen}, lambda k: max((letter_day(x) or came(x) for x in sen if k in about(x)), default="")
    return {k for d, k, x in said if k in ("price", "size", "float") and d and len(d) == 10 and x[:300] not in inside and d > (told(k) or "9")}


def short(f):
    """A listing() result in a few letters, for tables and tests: "price!+size" (the first matter is decided, the second only a
    warning), "size~" (a hearings panel lets the company stay for now), "leave", "-" (nothing)."""
    return "leave" if f.get("leave") else "+".join(k + "!" * decided for k, decided, *_ in f.get("warn", [])) + "~" * f.get("stay", False) or "-"


TITLE = re.compile(r"(?i)\b(?:common|ordinary|class\s+[a-c])\b(?!(?:\s+\w+){0,3}?\s+(?:purchase\s+)?(?:warrants?|rights?)\b)|\b(?:american|global)\s+depositary|\bad[rs]s?\b|\b(?:shares|units)\s+of\s+(?:fractional\s+)?(?:undivided\s+)?beneficial|\b(?:limited\s+partner\w*|trust)\s+(?:interests?|units?)|\bcapital\s+stock")
PART = re.compile(r"(?i)\b(?:each|exercis\w+|to\s+(?:purchase|receive|acquire)|consisting|comprised|representing|entitl\w+|convertible)\b[^;\n]*")


def removes_shares(raw):
    """Does a Form 25, which ends a listing, name the company's shares? Not when it is only about warrants, units, rights, notes or
    preferred shares, nor when a share is only what a warrant buys."""
    t = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw
    m = re.search(r"(?s)<descriptionClassSecurity>(.*?)</descriptionClassSecurity>", t)
    what = html.unescape(m.group(1)) if m else (re.search(r"(?is)executive\s+offices\s*\)?(.*?)\(?\s*description\s+of\s+class", clean(raw)) or ["", ""])[1]
    return any(TITLE.search(PART.sub(" ", x)) and not re.search(r"(?i)\bpreferred|\bpreference", x) for x in re.split(r"[;\n&]|,\s*(?=[A-Z]|\d[\d.]*\s?%)|\band\b", what))


# ------------------------------------------------------------------ late-filing notices (Form 12b-25)
def narrative(text):
    """Part III of a late-filing notice: the company's own words on why the report is late."""
    m = re.search(r"(?is)part\s*iii\W{0,12}\s*narrative", text)
    if not m:
        return ""
    t = re.split(r"(?i)\n\W*part\s*iv\b|\bpart\s*iv\b\W{0,12}(?:other\s+information|\(?1\)?\W{0,4}name\s+and)", text[m.end():])[0]
    t = flat(t)
    t = re.sub(r"(?is)^.{0,40}?state\s+below\s+in\s+reasonable\s+detail.{0,420}?(?:prescribed\s+(?:time\s+)?period|time\s+period)\W*", "", t)
    return re.sub(r"(?i)\(?\s*attach\s+(?:extra|additional)\s+sheets?[^.)]{0,30}[.)]*\W*", "", t, count=1).lstrip(" .:;-–—\u2610\u2612").rstrip(" \u2610\u2612")


REPORT = re.compile(r"(?i)\b10-?\s?([kq])(?![a-z])|\b(annual|quarterly)\s+reports?\b(?!\s+(?:on\s+)?(?:form\s+)?10-)")
ENDED = re.compile(r"(?i)\bend(?:ed|ing)\s+(?:on\s+)?(" + DAY + ")")


def period_of(text):
    """The period end that a late-filing notice names on its cover, "" when it gives none."""
    m = re.search(r"(?i)\bfor\s+(?:the\s+)?(?:\w+\s+)?(?:period|year|quarter)\s+end(?:ed|ing)\W{0,12}(?:(" + DAY + r")|(\d\d?)[/-](\d\d?)[/-](?:20)?(\d\d)\b)", re.sub(r"\s+", " ", text[:6000]))
    if not m:
        return ""
    return (dates(m.group(1)) or [""])[0] if m.group(1) else f"20{m.group(4)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"


NEEDS = re.compile(r"(?i)\b(?:needs?|requires?|will\s+(?:need|require))\s+(?:an?\s+)?(?:additional|more|further)\s+(?:\w+\s+)?time\b|\b(?:additional|more|further)\s+(?:\w+\s+)?time\s+(?:is|will\s+be)\s+(?:\w+\s+)?(?:needed|required|necessary)\b")


def other_report(x, form, period):
    """Does a sentence of a late-filing notice (form: "K" or "Q", period: its end) name only other reports than the late one? Not
    one that names this report's period, or that tells that time is needed now."""
    x = re.sub(r'\((?:[^()"]{0,40})"[^"]*"[^()]{0,40}\)', " ", x)        # the short name of a report, ("2025 Q1 Form 10-Q"), is not one more report
    at, mine = list(REPORT.finditer(x)), lambda d: abs((dt.date.fromisoformat(d) - dt.date.fromisoformat(period)).days) <= 7
    if not at or NEEDS.search(x) or period and any(mine(d) for e in ENDED.findall(x) for d in dates(e)):
        return False
    for m, n in zip(at, at[1:] + [None]):
        ends = ENDED.findall(x[m.end():n.start() if n else len(x)][:260])
        if (m.group(1) or {"a": "k", "q": "q"}[m.group(2)[0].lower()]).upper() == form and not (ends and period):
            return False
    return True


# ------------------------------------------------------------------ debt (item 2.04) and amended reports
UNKEPT = r"\b(?:did|does|do|were|was|are|is)\s+not\s+(?:meet|in\s+compliance\s+with|comply\s+with|satisfy|maintain)\b[^.;]{0,160}?\b(?:covenants?|coverage\s+ratio|leverage\s+ratio)\b"      # a promise to the lender that was not kept
DEFAULT = re.compile(r"(?i)" + UNKEPT + r"|event\s+of\s+default|events\s+of\s+default|\bdefault(?:ed|s)?\b|accelerat(?!\w*\s+(?:purchase|filer|vest))|declar\w+\s+[^.]{0,80}due\s+and\s+payable|immediately\s+due\s+and\s+payable|demand\w*\s+(?:for\s+)?(?:re)?payment|fail\w*\s+to\s+(?:pay|make|repay)|\bdid\s+not\s+(?:(?:re-?)?pay\b|make\s+(?:\w+\s+){0,4}(?:payment|installment|deposit))|\b(?:notes?|loans?|principal|interest|balance)\s+(?:was|were)\s+not\s+(?:re)?paid\b|breach|forbear|foreclos|non-?payment|cross-default|margin\s+call|amortization\s+event|trigger\s+event|early\s+amortization|notice\s+of\s+acceleration|notice\s+of\s+(?:private|public|proposed)\s+(?:sale|disposition|foreclosure)")
REDEEM = re.compile(r"(?i)\bredemption\b|\bredeem|\bprepay|\brepaid\s+in\s+full|\bvoluntar\w+\s+(?:re)?pa|\bpayoff|\bconversion\s+(?:right|rate|period)|\bconvertible\b[^.]{0,120}\bconver(?:t|sion)|\bterminat\w+\s+[^.]{0,60}credit\s+(?:agreement|facility)")


COULD = re.compile(r"(?i)^\W*(?:if|so\s+long\s+as|for\s+so\s+long|in\s+the\s+event)\b|\b(?:if|upon|unless|(?-i:may)|could|would|(?:customary|certain\s+events|other\s+events)(?![^.]{0,60}\b(?:ha(?:s|ve|d)\s+occurred|(?:is|are)\s+continuing)))\b[^.]{0,120}(?:default|accelerat)|\b(?:provides?|contains?|includes?)\s+(?:for\s+)?(?:certain\s+|customary\s+)?events?\s+of\s+default"
                   r"|\bno\s+(?:\w+\s+){0,2}(?:event\s+of\s+)?default|\b(?:after|following|during|(?<!notice\sof\s)(?<!notice\sof\sthe\s)(?:the\s+)?(?:event|occurrence|existence)(?:\s+and\s+(?:during\s+the\s+)?continuance)?\s+of)\s+(?:an?|any)\s+(?:\w+\s+){0,2}default|\bis\s+defined\s+as\b|\"\s+(?:means|occurs)\b")
TOLD = re.compile(r"(?i)constitut|became\s+aware|\bcomplaint\b|\blawsuit\b|occurr(?!ence)|result(?:ed|ing)\s+in\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,2}(?:breach|event|default|acceler)|receiv|notice|notif|\bfail|declared|accelerated|demanded|forbear|alleg|assert|trigger|did\s+not\s+(?:make|(?:re-?)?pay)|non-?payment")

FIRM = re.compile(r"(?i)\bconstitut(?:es|ed)\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,2}(?:events?\s+of\s+)?defaults?\b|\b(?:has|have|had)\s+occurred\b|\breceived\s+(?:an?\s+|the\s+)?(?:\w+\s+){0,4}notice|\b(?:failed\s+to|did\s+not)\s+(?:make|(?:re-?)?pay)\b")


PLAIN_DEFAULT = re.compile(r"(?i)\bevents?\s+of\s+default\b[^.;]{0,140}?\b(?:(?:ha(?:s|ve|d)\s+)?occurred|exists?|(?:is|are|was|were)\s+continuing\b(?!\s+to))|\b(?:is|are)\s+(?:(?:considered|deemed)\s+(?:to\s+be\s+)?)?(?:an?\s+)?(?:events?\s+of\s+)?default\b|\bin\s+default\b|\bdefaulted\b|\bdefaults?\s+(?:that\s+)?(?:has|have|had)\s+occurred"
                           r"|\b(?:notices?|letters?)\s+(?:\([^)]*\)\s+)?of\s+(?:the\s+occurrence\s+of\s+)?(?:an?\s+)?(?:events?\s+of\s+)?(?:default|acceleration)|\b(?:claims|claiming|alleges|alleging|asserts|asserting)\s+(?:an?\s+|certain\s+)?(?:events?\s+of\s+)?default|\balleg(?:es|ed|ing)\s+that\b[^.;]{0,200}?\b(?:breach|default)"
                           r"|\baccelerat(?:ed|ion|ing)\b(?!\s+payment)|" + UNKEPT + r"|\bdemand\w*\b[^.;]{0,60}?\b(?:re)?payment|\bimmediately\s+due|\b(?:failed|failure)\s+to\s+(?:make|(?:re)?pay)\b|\bdid\s+not\s+(?:make|(?:re)?pay)\b[^.;]{0,90}?\b(?:(?:re)?payments?|interest|principal|notes?|loans?|installments?|amounts?)\b|\b(?:notes?|loans?|principal|interest|balance)\s+(?:was|were)\s+not\s+(?:re)?paid\b|\bcomplaint\b|\bforeclos"
                           r"|\b(?:constitut(?:es|ed)|result(?:s|ed)\s+in|trigger(?:s|ed))\s+(?:an?\s+)?(?:\w+\s+){0,2}(?:events?\s+of\s+)?default|\bnotice\s+of\s+(?:private|public|proposed)\s+(?:sale|disposition|foreclosure)")
# what a default allows or comes after it, what an agreement says would be one
AFTERMATH = re.compile(r"(?i)\b(?:following|after)\s+(?:such|the|an?y?)\b[^.;]{0,30}\bdefault|\b(?:has|have)\s+the\s+(?:option|right)\s+to\b|\b(?:prior\s+to|before|avoid|without)\s+(?:any\s+|an?\s+|the\s+)?(?:accelerat|foreclos|default)|\b(?:agreement|indenture|note|documents?|lease)s?\s+(?:also\s+)?provides?\s+that\b")


def plain_default(x):
    """Does the sentence say outright that there is a default, a demand or an acceleration?"""
    m = PLAIN_DEFAULT.search(x)
    return bool(m) and not AFTERMATH.search(x[:m.end()]) and not re.search(r"\b(?:may|could|might|would)\b", x[:m.start()])


def defaulted(x):
    """Does this sentence report a default, a demand or an acceleration, rather than say what would be one?"""
    return bool(DEFAULT.search(x) and TOLD.search(x) and not COULD.search(x) and not re.search(r"(?i)\btax\s+receivable\s+agreement|^(?!.*\b(?:notes?|loans?|debts?|debentures?|credit|bonds?|lenders?|indentures?)\b).*\b(?:dividends?|preferred\s+(?:returns?|distributions?|units?|equity))\b", x))


SETTLED = re.compile(r"(?i)\bsatisfaction\s+and\s+release\b|\bis\s+(?:now\s+)?(?:fully|completely)\s+(?:satisfied|repaid|paid|discharged)\b|\bno\s+further\s+obligations?\s+under\s+the\b|\bpaid\s+(?:off\s+)?in\s+full\s+and\b")
AT_SALE = re.compile(r"(?i)\bupon\s+(?:the\s+)?(?:completion|closing|consummation)\s+of\s+(?:the\s+|such\s+)?(?:\w+\s+){0,2}(?:sale|divestiture|disposition)\b")      # repaid early because the company sold what stood behind the loan


def debt(s):
    """Item 2.04: "default" for a default, a demand or an acceleration by the lender; "own" for a redemption, prepayment or
    conversion that the company or the bond terms brought about, for the end of a default that an earlier filing told, and when
    the text names none of these."""
    sen = facts(sentences(re.sub(r"(?i)" + TITLES["2.04"], " ", s)))
    bad = [i for i, x in enumerate(sen) if defaulted(x) and not (AT_SALE.search(x) and not re.search(r"(?i)\bdefault|\bdemand|\bnotice", x))]
    if bad and all(BACK.search(sen[i][:100]) or OLDER.search(sen[i][:100]) for i in bad) and any(SETTLED.search(x) for x in sen[bad[-1] + 1:]):
        return "own"
    does = re.compile(r"(?i)\b(?:notic\w+|notif\w+|elect\w*|calls?|called|intend\w*|announc\w+|issued|deliver\w+|will|complet\w+|has|have|had|was|were|caused|is\s+required\s+to)\b[^.]{0,200}\b(?:redeem|redemption)|\bredeemed\b(?!\s+(?:for|in\s+whole|at)\b)")
    own = [i for i, x in enumerate(sen) if REDEEM.search(x) and not re.search(r"(?i)\bdid\s+not\b|\bfail|\bdefault|\bunable\b", x)]
    return "default" if bad and not any(i < bad[0] and does.search(sen[i]) for i in own) else "own"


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
SKIP = re.compile(r"(?i)^\W*except\s+(?:as|for)\b|forward-looking|\bfactors\s+that\s+(?:could|may|might)\s+cause\b|\bactual\s+results\s+(?:to|could|may|might)\b|subject\s+to\s+change|risks\s+and\s+uncertainties|(?<!which\sdescription\sis\s)incorporated\s+(?:herein\s+|by\s+|into)|safe\s+harbor|private\s+securities\s+litigation|copy\s+of\s+(?:the|such|this|which)|furnished\s+(?:as|here)|attached\s+(?:hereto\s+)?as\s+exhibit|qualified\s+in\s+its\s+entirety|(?<!listed\son\s)(?<!listed\sin\s)(?<!named\sin\s)exhibit\s+(?:no\.?\s*)?\d+\.\d|shall\s+not\s+be\s+deemed|capitalized\s+terms|check\s+mark|https?:|\b(?:for|see)\s+(?:more|additional|further)\s+information|\badditional\s+information\s+(?:about|on|regarding|concerning|is|can|may|will)\b|\b(?:may|can)\s+be\s+(?:found|obtained)|\bavailable\s+(?:at|free|on)\b")
CAUSE = r"\b(?:because|due\s+(?:primarily\s+|mainly\s+|in\s+part\s+)?to|as\s+a\s+result\s+of|result\s+of|attributable\s+to|in\s+light\s+of|owing\s+to|resulting\s+from|caused\s+by)\b(?!\s+(?:unreasonable|the\s+(?:foregoing|above)|(?:the\s+)?(?:following\s+)?reasons?\s+(?:described|set\s+forth|stated|discussed|given|below)))"
# not a sentence that only says what would happen, or what the rule says
NOIF = r"^(?!\W*(?:if|to\s+the\s+extent|unless|notwithstanding)\b)(?!.*\b(?:states?|provides?)\s+that,?\s+(?:if|to\s+the\s+extent)\b)(?!.*\b(?:may|would|will|can)\s+(?:not\s+|also\s+)?(?:appeal|be\s+(?:required|permitted|eligible)|request)\b)" \
    r"(?!(?!.*\breceived\s+(?:an?|another|the|written|notice|notification|letter|from)\b)(?=.*\b(?:no|not)\s+(?:\w+\s+){0,2}(?:effect|impact|affect|bearing)\b))"      # "the notification has no immediate effect on the listing"
ACTS = (r"(?:(?:approv|commit|announc|adopt|initiat|implement(?!ation)|determin|decid|decision|institut|undert|began|commenc|launch|authoriz|elect|complet|resolv|notif(?=[^.;]{0,60}\b(?:employees|associates|team\s+members)))\w*"
        r"|(?:plans?|intends?|agreed)\s+to\s+(?:permanently\s+|indefinitely\s+|temporarily\s+)?(?=clos|reduc|exit|ceas|suspend|shut|idle|wind|discontinu|consolidat|eliminat|terminat|lay|restructur))")
WORKERS = r"(?:employees|positions|personnel|staff|roles|jobs|executives|associates|team\s+members|workers|people|individuals|work\s?force|headcount)"
STEPS_TAKEN = (r"(?:\brestructur\w*|\bwork\s?force\s+(?:reduction|restructuring|realignment)|\b(?:headcount|labor|staff\w*|employee|personnel)\s+reduction|\breduction[\s-]+in[\s-]+force\b|\blay-?\s?offs?\b|\blaid\s+off\b|\bfurlough\w*|\b(?:down|right)-?\s?siz\w+|\bre-?balanc\w+\s+staff\w*|\b(?:reduc|terminat|eliminat|separat|cut)\w*\s+(?:[\w,%$.()'/-]+\s+){0,9}?" + WORKERS + r"\b"
               r"|\bvoluntary\s+(?:\w+\s+){0,2}(?:separation|retirement|severance|transition|exit|departure)|\bclosures?\b|\b(?:close|closed|closing)\s+(?:down\s+)?(?:of\s+)?(?:an?|the|its|our|one|two|three|four|five|all|certain|some|several|approximately|\d+)\s+(?!(?:transaction|agreement|merger|sale|offering|acquisition|market|date)\b)"
               r"|\b(?:reduc|suspen|halt|idl|curtail|mothball|rationali[sz])\w*\s+(?:[\w,%$.()'/-]+\s+){0,7}?(?:capacity|production|operations|footprint|facilit\w+|plants?|lines|development|programs?|activities)\b|\brationali[sz]ation\b"
               r"|\bexit(?:s|ed|ing)?\b|\bceas(?:e|es|ed|ing)\b|\bcessation\b|\bwind(?:ing)?[\s-]*down\b|\bwind\s+up\b|\bshut(?:ting)?[\s-]*down\b|\bdissol(?:ve|ution)\b|\bliquidat(?:e|ion|ing)\b|\bdiscontinu\w*|\bconsolidat(?:e|ing|ion)\b|\bdecommission\w*|\bdivest\w*|\bre-?organi[sz]\w*|\brealign\w*)")
PLAN = r"\b(?:plans?|programs?|initiatives?|actions?|measures|steps|cost[\s-]+(?:reduction|saving|cutting)s?)\b"
FIRST = r"^(?!\W*(?:if|given|when|decisions|as\s+the|certain\s+employees)\b)"
COUNTED = r"(?:\d%|\bpercent\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|\d[\d,]*)[\s-]+(?:\w+[\s-]+){0,3}" + WORKERS + r"|\b(?:(?:all|half)\s+of\s+(?:its|the|our)|all\s+(?:remaining\s+|other\s+)?(?:full-time\s+)?" + WORKERS + r"|one-(?:third|quarter|half|fifth))\b)"
FIRMLY = NOTOK.replace(r"\bdelinquen|", "") + r"|\b(?:has|have|had)\s+not\s+(?:yet\s+)?held\s+(?:an?|its)\s+annual\b|\b(?:10-[kq]|annual\s+report|quarterly\s+report)\b[^.]{0,120}\bnot\s+(?:been\s+)?(?:timely\s+)?filed"      # "the Filing Delinquency" is a name; a sentence that tells the failing itself is quoted before it
PICK = {   # tried in order; the first sentence that matches is quoted
    "late": (r"^(?=.*\b(?:additional\s+time|more\s+time|delay\w*|unable|cannot|(?:not|n't)\s+(?:\w+\s+)?(?:be\s+|been\s+)?(?:able|complete\w*|file\w*|finali[sz]ed?)|could\s+not)\b).*?" + CAUSE,
             r"\bas\s+a\s+result,.*\b(?:does|did)\s+not\s+have\b|\b(?:additional|more|further|sufficient)\s+(?:\w+\s+)?time\b[^.;]{0,90}?\bto\s+(?!(?:complete\s+and\s+)?file\b)|\b(?:needs?|requires?|needed|required|necessary)\b[^.;]{0,40}?\b(?:additional|more|further)\s+(?:\w+\s+)?time\b(?!\s+to\s+(?:complete\s+and\s+)?file\b)(?!.*without\s+unreasonable)"
             r"|\b(?:unable|not\s+able)\s+to\s+(?:complete|finali[sz]e|prepare)\b(?!\s+and\s+(?:timely\s+)?file\b)(?!.*without\s+unreasonable)|\bin\s+the\s+process\s+of\b|\bstill\s+(?:completing|finali[sz]ing|preparing|reviewing|working)\b|\bunable\s+to\s+(?:pay|fund)\b|\b(?:encountered|experienced|experiencing|faced)\s+(?:\w+\s+){0,3}(?:delays?|difficult\w+)|\b(?:has|have|had|is|was|are|were)\s+not\s+(?:yet\s+)?(?:been\s+)?(?:able\s+to\s+)?(?:completed?|finali[sz]ed?)\b",
             CAUSE,
             r"\b(?:additional\s+time|more\s+time|requires?|needs?|needed|(?<!will\sbe\s)complet\w+|finaliz\w+|process\s+of|review|audit|auditors?(?=\s+(?:is|are|has|have|was|were|needs?|requires?)\b)|restat\w+|technical)\b(?!.*without\s+unreasonable)",
             r"\b(?:unable|not\s+(?:been\s+)?able|delay|could\s+not|has\s+not|complet|not\s+be\s+filed)"),
    "nonreliance": (r"(?:\berrors?\b|misstat|misclassif|incorrect|overstat|understat|should\s+have\s+been|improper|irregularit)(?=.*(?:relat|due|result|because|identif|\bin\b|\bof\b))", r"(?:no\s+longer|not)\s+be\s+relied", r"\bnot\s+rely\b|\bwithdr\w+\s+(?:its|their|the)\s+(?:\w+\s+){0,3}(?:reports?|opinions?)", r"restat"),
    "auditor": (r"^(?=.*(?:\d{4}|effective|company|registrant))(?=.*(?:audit|accountan|public\s+accounting|accounting\s+firm|\bL\.?L\.?P\b|\bPLLC\b|\bCPA|\bdismiss|\bresign)).*?\b(?:dismiss|resign|declin\w+\s+to\s+stand|terminat|ceased|elected\s+to\s+replace|(?:elected|decided|determined|chose|chosen|voted)\s+not\s+to\s+(?:continue|renew|extend|retain|re-?\s?engage|re-?\s?appoint)|(?:will|would|decision|decided)\s+(?:to\s+)?not\s+(?:to\s+)?(?:be\s+able\s+to\s+)?(?:stand|seek)|(?:decision|determination|decided|determined)\s+to\s+release\b|(?:will|would)\s+no\s+longer\s+(?:be|serve|act))", r"\bon\s+\w+\s+\d.*\b(?:engag|appoint|selected|retained|approved)(?=.*(?:audit|accountan|public\s+accounting|accounting\s+firm))",
                r"\b(?:engag|appoint|select(?!ion\s+process)|approved)(?=.*(?:\d{4}|company|registrant))|\b(?:engaged|appointed|selected|retained)\b(?=.*(?:accounting\s+firm|accountant|auditor))",
                r"^(?=.*\b(?:was|were|is|has|have|had|will)\b).*\b(?:certifying\s+accountant|accounting\s+firm)"),
    "listing": (NOIF + r"(?!.*\b(?:such|this|its|the\s+resulting)\s+non-?\s?compliance)(?=.*\b(?:receiv|notif|determin|inform|advis|grant|den(?:y|ied))\w*\b)(?=.*(?:nasdaq|nyse|new\s+york\s+stock|exchange|staff|panel)).*?(?:" + FIRMLY + r")",
                NOIF + r".*?(?:" + FIRMLY + r")(?=.*(?:nasdaq|nyse|new\s+york\s+stock|rule|standard|require|section))", NOTOK, DELIST.pattern[4:]),
    "leave": (r"voluntar\w+\s+(?:de-?\s?list|withdraw|remov|transfer)|voluntary\s+(?:de-?\s?listing|withdrawal)|intention\s+to\s+(?:withdraw|de-?\s?list)", CHOSE.pattern[4:], CLOSES.pattern[4:], r"\bform\s+25\b|\bde-?\s?list"),
    "default": (DEFAULT.pattern[4:],),
    "bankruptcy": (r"\b(?:filed|commenced|initiated|filing)\s+(?:\([^)]*\)\s*)?(?:an?\s+|their\s+|its\s+|the\s+|respective\s+|jointly\s+|for\s+)*(?:voluntar\w+|involuntary|petitions?|chapter\s+(?:7|11|15)|bankruptcy|insolvency|relief|(?:cases?|proceedings?)\s+(?:\([^)]*\)\s*)?under)|\bfiled\b.{0,120}?\bnotices?\s+of\s+intention\s+to\b|\b(?:entered|issued)\s+(?:an|its|the)\s+(?:[\w-]+\s+)?order\b.{0,80}?\b(?:confirm|approv\w+\s+the\s+(?:\w+\s+){0,4}plan|dismiss|convert)|\bplan\b.{0,60}?\b(?:became|has\s+become)\s+effective|\bemerged\s+from|\b(?:appointed|appointing|appoints|(?<!intention\s)to\s+appoint)\b.{0,120}?\b(?:receiver|administrators?|liquidators?|trustee)|\bassignment\s+for\s+the\s+benefit", r"(?:chapter\s+(?:7|11|15)|bankruptcy\s+code|petition|receiver|assignment\s+for\s+the\s+benefit|insolvency|confirm\w+\s+(?:the\s+)?plan|effective\s+date\s+of\s+the\s+plan)",),
    "cyber": (r"(?:unauthori[sz]ed|cyber|ransomware|intrusion|threat\s+actor|security\s+incident)",),
    "restructuring": (FIRST + r".*?\b" + ACTS + r"\b(?=.*" + STEPS_TAKEN + ")", FIRST + "(?=.*" + COUNTED + ").*?" + STEPS_TAKEN,
                      FIRST + r".*?\b" + ACTS + r"\b[^.;]{0,90}?" + PLAN + r"[^.;]{0,160}?\b(?:costs?|expens\w+|efficien\w+|sav\w+|margins?|profitab\w+|cash|streamlin\w+|transform\w*|optimi[sz]\w+|restructur\w+|align\w*)\b", FIRST + ".*?" + STEPS_TAKEN,
                      FIRST + r".*?\b" + ACTS + r"\b[^.;]{0,90}?" + PLAN, r"\b(?:sales?\s+of|sell(?:ing)?|sold|loss\s+on\s+(?:the\s+)?(?:sale|disposal)|dispos\w+|purchase\s+(?:substantially\s+)?all|assets)\b",
                      r"\b(?:reduced\s+the\s+number|eliminated|severance)\b|\bterminat\w+\s+the\s+leases?\b|\b(?:charges?|costs?)\b.*\$|\$.*\b(?:charges?|costs?)\b"),
    "impairment": (r"^(?=.*(?:\$|million|billion))(?!.*\b(?:(?-i:may)|could|might)\b).*?\b(?:conclud|determin|expect|will|estimat|anticipat|record|recogni[sz]|incur|plans?\s+to)\w*\b.{0,240}?(?:\bimpairment|\bnon-?\s?cash\s+charges?\b|\bwrite-?\s?(?:down|off)|(?<!comprehensive\s)\bloss\s+on\b)",
                   r"impairment(?=.*(?:\$|million|billion|conclu|determin|expect|record))", r"^(?!.*\b(?:(?-i:may)|could|might)\b).*?\b(?:expect|will|estimat|anticipat|record|recogni[sz])\w*\b.{0,120}?\bcharges?\b.{0,80}?\$",
                   r"impair|write-?\s?(?:down|off)|\bnon-?\s?cash\s+charge|(?<!comprehensive\s)\bloss\s+on\b"),
}
NEWS = {"late": 3, "nonreliance": 3, "bankruptcy": 1, "impairment": 3, "restructuring": 5, "cyber": 0}      # how many of these are tried without retold sentences first; for the other kinds all of them
EFFECT = re.compile(r"(?i)\b(?:no|not\s+(?:expected\s+to\s+)?have\s+an?y?|not)\s+(?:\w+\s+){0,2}(?:impact|effect|change)\b|\bhas\s+the\s+effect\s+of\b|\b(?:revenues?|net\s+(?:loss|income)|expenses)\s+(?:\w+\s+){0,4}(?:increased|decreased)\b")   # talk of results, not of the delay
RESULTS = re.compile(r"(?i)\bactual\s+results\b|\binternal\s+controls?\b[^.;]{0,120}?\b(?:was|were|is|are)\s+(?:not\s+effective|ineffective)|\bdisclosure\s+controls\b[^.;]{0,90}?\bnot\s+effective|\bnotice\b[^.;]{0,90}?\b(?:nasdaq|nyse|new\s+york\s+stock)|\b(?:nasdaq|nyse|new\s+york\s+stock)\b[^.;]{0,90}?\bnotice\b|\battach\s+an\s+explanation")   # in a late notice: not why the report is late
AGREED = re.compile(r"(?i)\bneither\b|\bdisagreements?\b|\bconsult|\badverse\s+opinion|\bnot\s+advised\b|\bdid\s+not\s+seek\b|\bno\s+(?:resignation|dismissal)\b|^\W*this\s+(?:decision|change|action)\s+was\b")   # the routine paragraphs around an auditor change
ANSWERS = re.compile(r"(?i)^\W*(?:the\s+company|the\s+borrowers?|we|it)\s+(?:has\s+|have\s+|also\s+|timely\s+)*(?:respond(?:ed|s)|repl(?:ied|ies)|disput(?:ed|es?)|reject(?:ed|s)|contest(?:ed|s)|den(?:ied|ies|y)|disagree(?:d|s))\b")      # the company's reply, not the lender's word
SOOTHE = re.compile(r"(?i)\b(?:does|did|do|has|have|will|is|are|was|were)\s+not\b(?!\s+(?:yet\s+|timely\s+|been\s+)*(?:re-?)?(?:paid|pay|made|make|cured|met|satisf\w+|compl\w+))(?!\s+(?:meet|maintain|in\s+compliance)\b[^.;]{0,160}?\b(?:covenants?|ratio)\b)|\bno\s+(?:material\s+)?(?:impact|effect|change)|\bremains?\s+(?:committed|confident)|\b(?:disagrees?|disputes?|denies)\b")
ASIDE = {   # a sentence beside the event, never the one that reports it
    "default": re.compile(r"(?i)\bnotice\b[^.;]{0,90}?\b(?:withdraw|rescind)ing\b|\b(?:withdr[ae]w|rescinded)\s+(?:the|its|such|that)\b[^.;]{0,90}?\bnotice\b|\bforbear\s+from\s+(?:entering|declaring|calling|asserting)\b|\bdate\s+of\s+this\s+(?:current\s+)?report\b"),
    "nonreliance": re.compile(r"(?i)^(?!.*\brel(?:ied|iance)\b).*(?:\bmaterial\s+weakness|\bdisclosure\s+controls\s+and\s+procedures\s+(?:were|are|was)\b)"),
}
NOMATTER = re.compile(r"(?i)\b(?:does|do|did|will|is|are)\s+not\s+(?:\w+\s+)?(?:expect|estimat|anticipat|believ|impact|affect|result|involv|incur|reflect|includ|represent)|\bno\s+(?:material\s+)?(?:impact|effect|change)\b")
ACTED = re.compile(r"(?i)\bon\s+(" + DAY + r")\s*,?\s+[^.;]{0,160}?\b" + ACTS)      # "..., on February 3, 2025, the Company committed to"
TIMING = re.compile(r"(?i)^(?!.*\b(?:approv|announc|commit|adopt|decid|determin)\w*).*?\b(?:expect(?:s|ed)?|plan(?:s|ned)|anticipate[sd]?|intend(?:s|ed)?|estimate[sd]?)\b[^.;]{0,90}?\b(?:to\s+(?:be\s+)?|will\s+be\s+)(?:substantially\s+|largely\s+|fully\s+)?complete"
                    r"|\b(?:unable|not\s+(?:\w+\s+)?able)\b[^.;]{0,60}?\b(?:determin|estimat)")      # when a program ends, or that its cost is not known yet
OLDER = re.compile(r"(?i)\bpreviously\s+(?:disclosed|reported|announced)\s+(?:that|in|on|under)\b")
RETOLD = re.compile(r"(?i)\bpreviously\b|\bas\s+(?:disclosed|reported|announced)\b")
LIMIT = 420
KEY = {"nonreliance": r"\b(?:no\s+longer|not)\s+(?:be\s+)?(?:relied|rely)(?:\s+(?:up)?on)?\b"}      # words that the shown part of a long sentence should have
DATED = re.compile(r"(?i)\b(?:dated|as\s+of|entered\s+into\s+on)\s+(?:as\s+of\s+)?" + DAY)      # the day of a contract or a balance, not of the news
HEDGED = re.compile(r"\b[Tt]here\s+(?:can|is)\s+(?:be\s+)?no\s+assurance\b|\b(?:may|might|could)\s+(?:also\s+)?(?:incur|be\b|not\b|differ|result|record|recogni[sz]e|exceed)|\bactual\s+(?:results|amounts)\b")


START = 140                  # of a long sentence whose news stands far behind its start, this much of the start is shown
CONCLUDES = re.compile(r"(?i)\b(?:conclud|determin|decid|resolv)\w*\s+that\b")


def cut(x, pattern=""):
    """The sentence as it is shown: without marks before its first word or stray spaces. A long one is cut at a word; when what
    matches the pattern stands behind the cut, its start is shown and then the part with the match, with an ellipsis between."""
    x = re.sub(r"\s+", " ", re.sub(r"^\W+(?=[A-Z\"(])", "", x))
    x = re.sub(r'\((the\s+)?"\s*([^"()]{1,60}?)\s*"\)', r'(\1"\2")', x)
    x = re.sub(r":\s*\(?(?:1|i|a)[.)]$", ": …", x)
    short = lambda t: t.rsplit(" ", 1)[0].rstrip(" ,;:(")
    if len(x) <= LIMIT:
        return x
    m = re.search("(?i)" + pattern, x) if pattern else None
    if not m or m.end() <= LIMIT - 10:
        return short(x[:LIMIT]) + " …"
    says = next((t.end() for t in CONCLUDES.finditer(x) if START // 2 < t.end() <= 1.6 * START), 0)
    head = x[:says] if says else short(x[:START])
    room = LIMIT - len(head) - 3
    at = x.index(" ", max(len(head), m.end() - room // 2)) + 1
    while x[at].isdigit() and at - 1 > len(head):
        at = x.rindex(" ", 0, at - 1) + 1       # not in the middle of a date
    part = x[at:at + room]
    return head + " … " + (part if at + room >= len(x) else short(part) + " …")


def quote(kind, words, first=(), mine=lambda x: True, filed=""):
    """One sentence of the filing that names the event, unchanged except that spaces are joined and a long one is cut (see cut).
    None when no sentence fits."""
    x, pattern = choose(kind, words, first, mine, filed)
    return cut(x, pattern) if x else None


def choose(kind, words, first=(), mine=lambda x: True, filed=""):
    """(the sentence to quote in full, the pattern that found it), or (None, ""). What an earlier filing said already comes after
    the news, and so does what opens with a day more than 60 days before this one was filed. first: tests that a sentence should
    also pass, tried in order before going without (an exchange notice about two rules is quoted where it names the rule shown).
    mine: is the sentence about this event? Others are taken only when no such sentence fits."""
    sen = [x for x in (re.sub(r"[\s\u2022\u25cf\u25aa\u25cb\u25e6\u25a0\u00b7]+$", "", x) for x in sentences(words)) if len(x) >= 40 and re.search(r"[a-z]{2,}\s", x) and not titled(x) and not heading(x)]
    real = [x for x in facts(sen) if not PIECE.search(x) and not (kind in ("restructuring", "impairment") and HEDGED.search(x))]
    early = (dt.date.fromisoformat(filed) - dt.timedelta(60)).isoformat() if filed else ""
    new, ways = (lambda x: (not BACK.search(x[:100]) or RELEASED.match(x)) and not OLDER.search(x[:100]) and not "" < told_first(DATED.sub(" ", x)) < early), list(enumerate(PICK[kind]))
    n = 0 if kind in ("listing", "leave") else NEWS.get(kind, len(ways))
    # a default told first ("... certain events of default, as liens that do not constitute permitted liens") is not played down by what follows
    soothes = lambda x: SOOTHE.search(x[:PLAIN_DEFAULT.search(x).end()] if kind == "default" and PLAIN_DEFAULT.search(x) else x) or ASIDE.get(kind) and ASIDE[kind].search(x)
    if kind == "default":                       # a plain default, demand or acceleration goes first, the one with the latest day
        told = lambda x: not ANSWERS.search(x) and (defaulted(x) or FIRM.search(x) and not COULD.match(x) and not re.match(r"(?i)\W*(?:upon|during)\b", x) or plain_default(x) and not COULD.search(x))
        plain = lambda x: told(x) and new(x) and plain_default(x)
        last = max((told_first(x) for x in real if plain(x) and not SKIP.search(x) and not soothes(x)), default="")
        first = (lambda x: plain(x) and told_first(x) == last, plain, lambda x: told(x) and new(x), told)
    if kind == "restructuring" and filed:       # the decision taken in the days before the filing, not an earlier program
        late_day = (dt.date.fromisoformat(filed) - dt.timedelta(14)).isoformat()
        fresh = lambda x: new(x) and (told_first(DATED.sub(" ", x)) >= late_day or re.search(r"(?i)\btoday\b", x) or any(dates(m.group(1))[-1:] >= [late_day] for m in ACTED.finditer(x)))
        first = (lambda x: fresh(x) and re.search("(?i)" + COUNTED, x), fresh)
    tries = [(0, PICK[kind][0], f, real) for f in first] + [(i, p, lambda x: new(x) and mine(x), real) for i, p in ways[:n]] + [(i, p, mine, real) for i, p in ways] + [(i, p, lambda x: True, sen) for i, p in ways]
    for i, pat, also, part in tries:
        for x in part[:40]:
            if not also(x):
                continue
            if SKIP.search(x) or not re.search(r"(?i)" + pat, x[:LIMIT] if kind == "late" and part is real else x):
                continue      # why a report is late stands early in the sentence, or another one tells it better
            if (kind == "late" and (RESULTS.search(x) or i in (0, 2) and EFFECT.search(x))) or (kind == "auditor" and AGREED.search(x)):
                continue
            if i == 0 and kind in ("nonreliance", "default", "cyber", "impairment") and soothes(x) or i < 5 and kind == "restructuring" and (NOMATTER.search(x) or TIMING.search(x) and not re.search("(?i)" + COUNTED, x)):
                continue      # a sentence that plays the event down is not the one that reports it
            return x, next((k for k in (KEY.get(kind), pat) if k and re.search("(?i)" + k, x)), "")
    return None, ""


def late(text, form, period=""):
    """The sentence quoted for a late-filing notice (form: "NT 10-K" or "NT 10-Q", period: its end, when known): why this report is
    late, not an older one."""
    return quote("late", narrative(text), mine=lambda x: not other_report(x, form[-1], period))


NAMES = {   # words without which an item's text is not about its event: the number was a typing error
    "nonreliance": r"\brel(?:y|ied|iance)\b|restat|misstat|\berrors?\b", "auditor": r"\baccountants?\b|\baccounting\s+firm|\bauditors?\b",
    "bankruptcy": r"bankrupt|\bchapter\s+(?:7|11|15)\b|\breceiver|insolven|\bassignment\s+for\s+the\s+benefit|liquidat", "cyber": r"cyber|unauthori[sz]ed|ransomware|\bincident\b|\bbreach",
    "restructuring": r"restructur|workforce|layoff|severance|\bclos(?:e|ed|ing|ure)|\bexit|dispos|\bceas|terminat|\bwind|\bcharges?\b|\bcosts?\b", "impairment": r"impair|write-?\s?(?:down|off)|\bcharges?\b|\bloss(?:es)?\s+on\b",
}


def item_says(kind, text, item, filed=""):
    """What an 8-K says under one of its item numbers: {"q": the sentence quoted or None}, or None when neither the item nor the
    items of the same filing that it points to ("Item 2.05 is incorporated by reference") name such an event, when a bankruptcy
    is only planned, when assets are only being tested for a write-down, or when the filing says that no auditor left."""
    words = body(text, item)
    if not words or kind == "auditor" and STAYS_ON.search(words):
        return None                                            # the number is on the filing's cover but not in its text
    q = quote(kind, words, filed=filed)
    if q:
        return None if kind == "bankruptcy" and PLANNED.search(q) or kind == "impairment" and UNDECIDED.search(q) else {"q": q}
    points = [x for x in sentences(words)[:6] if re.search(r"(?i)\b(?:incorporated|set\s+forth|included|contained|described|discussed|see)\b", x)]
    more = " ¶ ".join(flat(section(text, i)) for i in dict.fromkeys(re.findall(r"\b(\d\.\d\d)\b", " ".join(points))) if i != item)
    q = quote(kind, more, filed=filed)
    if q and not any(re.search("(?i)" + p, q) for p in PICK[kind][:NEWS.get(kind) or 9]):
        q = None                                               # from another item only a sentence that plainly tells the event
    return {"q": q} if q or re.search("(?i)" + NAMES[kind], words + " " + more) else None


STAYS_ON = re.compile(r"(?i)\bthere\s+(?:was|were|has\s+been|have\s+been)\s+no\s+(?:resignation|dismissal)\b")      # after a merger the auditor of the business goes on
UNDECIDED = re.compile(r"(?i)\bimpairment\s+(?:review|analysis|test|assessment)\b[^.;]{0,120}?\bto\s+determine\s+(?:whether|if|the\s+extent)\b")      # a review, not yet a write-down
PLANNED = re.compile(r"(?i)\bin\s+anticipation\s+of\s+(?:the\s+)?(?:filing|commenc)")
PLANS = re.compile(r"(?i)\b(?:entitled|right|may|can)\s+(?:\w+\s+)?to\s+(?:appeal|request)|\bthe\s+company\s+(?:intends?|plans?)\s+to\b|\bis\s+appealing\b|(?<!unless\sthe\scompany\s)(?<!unless\sthe\scompany\stimely\s)(?<!\btimely\s)\brequested\s+(?:an?\s+)?(?:appeal|hearing)\b|\bcompany\s+timely\s+requested\b(?<!unless\sthe\scompany\stimely\srequested)|\b(?:may|can)\s+(?:appeal|request)\b|\bhas\s+requested\b|\btypically\b|\ballows?\b|\banticipates?\b|\bto\s+qualify\b|\bpostponed\b")
DENIED = re.compile(r"(?i)\b(?:determined|decided)\s+to\s+deny\b[^.;]{0,80}?\b(?:continued\s+listing|extension|exception)|\bdenied\s+the\s+company's\s+request\s+for\s+(?:continued\s+listing|an?\s+(?:extension|exception))")
STEPS = re.compile(r"(?i)\bpress\s+release\b|\bappealed\b|\bintends?\s+to\s+(?:cure|regain)|\bsubmitted\b|\bdescribed\s+(?:above|below)")


def notice(words, warn, delist, stay=False, alone=True):
    """The sentence quoted for an exchange notice: one that names the reason shown and, for a delisting, the decision, or the
    panel's word when it lets the company stay. If no sentence has both, the decision when it is the filing's only matter (alone),
    else the reason. If that sentence retells an earlier notice, the one with the latest day is taken instead, unless it names
    another reason; and a sentence that names only another reason gives way to one that names this one. A decision told only after such a sentence is quoted in its place: the one with the latest day or, when the
    retold sentence is a mere warning, the first one without a day ("The Notice advised the Company that ..."). A long sentence
    is cut so that the reason stays visible, or the decision when it is the filing's only matter."""
    sen = sentences(words)[:40]
    rule = [q.replace("(?i)", "") for q in (RULE.get(warn) if warn != "other" else "", dict(REASONS).get(warn)) if q]
    call = [DELIST.pattern[4:]] * delist
    show = lambda x, *more: cut(x, next((q for q in (call + rule if alone else rule + call) + list(more) if q and re.search("(?i)" + q, x)), ""))
    if stay:
        word = max(panel(sen), key=told_first, default=None)       # the first one of the latest day
        if word:
            return cut(word, GRANT.pattern[4:])
    same = lambda x: reason(x) == warn or warn in named(x)
    good = lambda x: not SKIP.search(x) and not NEWS_NOT.search(x) and not PLANS.search(x)
    q, found = choose("listing", words, (lambda x: decided(x) and same(x),) + ((decided, same) if alone else (same, decided)) if delist else (same,))
    short = lambda x: re.sub(r'\([^()]*"[^()]*\)', " ", x)               # without the short names a sentence defines
    pick = PICK["listing"][0].replace("receiv|", r"receiv|issued\s+an?\s+(?:\w+\s+)?letter|", 1)
    news = [x for x in sen if re.search(r"(?i)" + pick, x) and not SKIP.search(x) and (warn in named(short(x)) or reason(short(x)) in (warn, "other"))
            and not cured_all(x) and not STEPS.search(re.sub(r"\([^()]*\)", " ", x))]
    fresh = [x for x in sen if delist and not RETOLD.search(x[:120]) and good(x) and (x in news or decided(x) or DENIED.search(x)) and (alone or same(x))]
    news = [x for x in news if decided(x)] or [x for x in news if told_first(x) and not RETOLD.search(x[:120])] if delist else news
    last = max(news, key=told_first, default=None)
    if not q:
        return q
    if last and told_first(last):
        day, retold = told_first(q), RETOLD.search(q[:120])
        later = day and dt.date.fromisoformat(told_first(last)) - dt.date.fromisoformat(day) > dt.timedelta(7)
        first = warn == "other" and ground([q]) and not ground([last])       # the letter that names the ground, before the day on which trading stopped
        q = last if retold or later and not first and (same(last) or delist and decided(last)) else q
    if RETOLD.search(q[:120]):
        q = max((x for x in fresh if told_first(x) > told_first(q)), key=told_first, default=fresh[0] if fresh and not decided(q) else q)
    if delist and not same(q) and (not alone or GROUND.search(q)):    # one more ground for the delisting: the sentence that names it
        q = grounds(sen).get(warn) or next((x for x in sen if same(x) and UNMET.search(x) and good(x) and not RETOLD.search(x[:120])), q)
    if delist and alone and warn == "other" and not decided(q) and not (good(q) and SAY.search(q) and (ground([q]) or re.search(r"(?i)\bdelist", q))):      # no rule to name: the decision itself
        q = next((x for x in sen if decided(x) and good(x)), q)
    if warn == "other" and alone and "other" not in named(q) and not ground([q]) and not BROKE.search(q):      # past its 36 months, unpaid fees, voting rights: only the sentence that names it tells the reason
        tells = [x for x in sen if LACK.search(x) and good(x) and not RETOLD.search(x[:120])]
        q = next((x for x in tells if ground([x])), next((x for x in tells if "other" in named(x)), q))
    fails = any(not re.match(r"(?i)grant", m.group(0)) for m in LACK.finditer(one(q)))       # "Nasdaq granted the Company an extension until March 12" names no failing
    if not same(q) and (about(q) or not delist and warn != "other" and not (alone and fails)):      # it tells of another rule, or of none: a sentence that names the one shown goes before it
        mine = [x for x in sen if same(x) and not titled(x) and good(x)]
        tries = [lambda x: decided(x), lambda x: True] if delist else [lambda x: True]
        q = next((x for t in tries for p in PICK["listing"] for x in mine if t(x) and re.search(r"(?i)" + p, x)), q)
    return show(q, found)


PASSAGES = Path(__file__).resolve().parent.parent / "research" / "company" / "passages.json"


def reads(p):
    """How the rules read a passage of passages.json. An exchange notice: its matters in short and the reasons that the passage
    calls over. What a later report says of the end of a matter: day and rule, and the rules for which it still counts time. Any
    other item and a late-filing notice: the sentence quoted, None when nothing is shown."""
    text = flat(p["text"])
    if p["kind"] == "end":
        still = counts(p["text"], p["filed"])
        return "; ".join(f"{d} {k}" for d, k, _ in cures(text)) + (" still: " + ", ".join(still) if still else "")
    if p["kind"] == "listing":
        over = sorted({k for _, k, _ in cures(text, here=True)})
        return short(listing(text)) + (" ended: " + ", ".join(over) if over else "")
    if p["kind"] == "late":
        return quote("late", p["text"], mine=lambda x: not other_report(x, p["item"][-1], p.get("per") or ""))
    return None if p["kind"] == "default" and debt(p["text"]) == "own" else quote(p["kind"], text, filed=p["filed"])


# ------------------------------------------------------------------ self-test: short passages from real filings, each one a trap met while the rules were written
def selftest():
    w = lambda s: (lambda f: (f["warn"][0][0] if f["warn"] else None, any(x for _, x in f["warn"]), f["cured"], f["leave"]))(listing(flat(s)))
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
    assert w("On November 25, 2026, NET Power Inc. (the \"Company\") received written notice from the New York Stock Exchange (the \"NYSE\") that the Company is not in compliance with Section 802.01C of the NYSE Listed Company Manual, which requires an average closing price of at least $1.00 per share. In addition, under an amendment to Section 802.01C approved by the SEC on August 14, 2026, beginning July 1, 2027, the NYSE will immediately suspend trading in a listed security, and commence delisting proceedings, if its closing price is less than $0.25 per share on any trading day.")[:2] == ("price", False)
    # a hearings panel's word: with a rule named, alone, and about warrants only
    hear = lambda x: (lambda f: (short(f), f["stay"]))(listing(flat(x)))
    assert hear("The hearing was held on March 30, 2017 and the panel extended the deadline for us to regain compliance with Listing Rule 5550(a)(2) to June 16, 2017. On January 4, 2017, the Company received a letter from Nasdaq that it was not in compliance with the minimum bid price rule.")[1]
    alone = "On July 31, 2023, Mobiquity Technologies, Inc (the \"Company\") was notified that the Hearing Panel of The Nasdaq Stock Market has given a grace period until October 31,2023 to regain compliance of the bid price of its common stock closing at $1.00 per share or more for a minimum of ten consecutive business days and a grace period until November 14, 2023 to regain shareholder equity of at least $2.5 million."
    assert hear(alone) == ("~", True) and notice(alone, "other", False, True).startswith("On July 31, 2023, Mobiquity")
    assert not hear("In January 2018, the Company received a letter from Nasdaq indicating that the Company's common stock complies with the initial requirements for listing, whereas the Company's warrants did not comply with the minimum 400 round lot holder requirement set forth in Listing Rule 5515(a)(4). On February 20, 2018, a Nasdaq Hearings Panel granted the Company's request for an extension of time to demonstrate compliance by July 3, 2018. On July 10, 2018, the Company was notified of the Nasdaq Hearings Panel's determination to delist the warrants.")[1]
    latch = "On April 5, 2023, the Company received a decision from the Panel granting the Company's request for continued listing on The Nasdaq Global Select Market, subject to the Company demonstrating compliance with the Listing Rule on or before August 4, 2023. On April 6, 2023, the Company received an additional notice from the Staff notifying the Company that it is not in compliance with Listing Rule 5250(c)(1) as a result of its failure to timely file the Annual Report with the SEC."
    assert (lambda f: (short(f), f["lift"]))(listing(flat(latch))) == ("late", "2023-04-05")
    sonic = "On December 1, 2023, Sonic Foundry, Inc. (the \"Company\") received notice from The Nasdaq Stock Market LLC that the Nasdaq Hearings Panel has determined to delist the Company's common stock. As previously disclosed, on January 6, 2023, the Staff notified the Company that it no longer complied with the minimum bid price requirement under Listing Rule 5550(a)(2). On October 9, 2023, the Nasdaq Hearings Panel issued a decision in this matter granting the Company an extension until October 31, 2023."
    assert (lambda f: (short(f), f["lift"]))(listing(flat(sonic))) == ("price!", "")
    vallon = "On February 28, 2023, Vallon Pharmaceuticals, Inc. (the \"Company\") received notice from the Listing Qualifications Department of The Nasdaq Stock Market (\"Nasdaq\") that the Company's noncompliance with the $2,500,000 stockholders' equity rule 5550(b) serves as an additional basis for delisting the Company's securities. The Panel reached a decision on February 21, 2023, and informed the Company that it was granting the Company's request for a stay of delisting procedures until April 28, 2023, subject to certain conditions."
    assert (lambda f: (short(f), f["lift"]))(listing(flat(vallon))) == ("size!", "2023-02-21")
    assert stayed("Based on the evidence the Company presented via written updates to the Panel and at the Hearing, the Panel granted the Company an extended stay of delisting proceedings, to last until January 31, 2023.")
    assert not stayed("The Panel granted the Company's request to extend the automatic stay of suspension until January 31, 2023, pending the hearing.")
    assert not stayed("In the event the Panel does not grant an extension, or the Trust is not able to file the periodic reports by any extended deadline granted by the Panel, the Panel may issue a final determination to delist the Trust's securities.")
    # the panel's word, or a decision, told outside the item 3.01: (day, may it stay?, rules)
    word = lambda x, news=False: [tuple(v[:3]) for v in fate(x, "2026-08-14", news)]
    grant = "On July 24, 2026, the Panel granted the Company's request for continued listing on Nasdaq, subject to the Company demonstrating compliance with the Bid Price Rule by October 7, 2026."
    assert word(grant) == word(grant + " The Panel's determination to grant the Company's request is subject to certain conditions.") == [("2026-07-24", True, ["price"])]
    assert word("On June 3, 2026, the Staff determined to delist the Company's securities because the Company had not regained compliance with the stockholders' equity requirement in Listing Rule 5550(b)(1).") == [("2026-06-03", False, ["size"])]
    undated = "The Panel granted the Company's request for continued listing on Nasdaq."
    assert word(undated) == [] and word(undated, True) == [("2026-08-14", True, [])], "without a day it is news only in an 8-K"
    for x in ("There can be no assurance that the Panel will grant the Company's request for continued listing.", "On June 3, 2026, the Staff determined to delist the Company's securities.",
              "On May 5, 2026, the Company received a Staff Determination letter that the bid price of its common stock had closed below $1.00 for the last 30 consecutive business days as required by Listing Rule 5550(a)(2).",
              "On May 5, 2026, the NYSE determined to delist the Company's warrants because of their abnormally low selling price under Section 802.01D.",
              "On July 24, 2026, the Panel stated that the Company must regain compliance with the Bid Price Rule by October 7, 2026 or its securities would be removed from listing.",
              "The Panel routinely grants the request for continued listing of companies with a definitive plan to regain compliance with Listing Rule 5550(b)(1)."):
        assert word(x, True) == [], x
    # its day is the one right before it, or that of the hearing, not "as of" a day; a word without a rule is about the plans presented
    assert word("On June 2, 2026, the Company received a notification letter. The Company's stockholders' deficit was $18,488 as of June 30, 2026. A hearing before the Nasdaq Hearings Panel (the \"Panel\") was held on July 9, 2026. "
                "Based on the information presented at the hearing, the Panel determined to grant the Company's request for an exception to regain compliance with the Equity Rule.", True) == [("2026-07-09", True, ["size"])]
    assert word("As of July 10, 2026, the Company was not in compliance with the Bid Price Rule; however, on July 7, 2026, the Panel granted the Company an exception until January 30, 2027, to demonstrate compliance with that rule.") == [("2026-07-07", True, ["price"])]
    assert word("During the hearing, the Company presented its plans to regain compliance with the Minimum Bid Price Requirement, the MVPHS Requirement and the MVLS Requirement. On July 10, 2026, the Company received a decision letter "
                "from the Panel granting the Company's request for continued listing on Nasdaq, subject to the Company's strict adherence to certain interim deadlines and conditions.") == [("2026-07-10", True, ["price", "float", "size"])]
    for x in ("On May 1, 2026, the Company requested the Panel grant the Company an exception to re-allow the previously granted extension until May 30, 2026 to regain compliance with the Bid Price Rule.",
              "In August 2019, CMS granted approval for a New Technology Add-on Payment for the T2Bacteria Panel, effective October 1, 2019, which was extended through the 2022 fiscal year."):
        assert word(x, True) == [], x
    f = listing(flat("On September 29, 2023, the Company received written notice from Nasdaq that the Panel had granted the Company an exception through December 26, 2023, to allow the Company to complete its plan to demonstrate compliance with the Equity Rule. "
                     "The letter also confirmed that the Company had demonstrated compliance with the Minimum Bid Price Rule, and it granted the Company an exception through December 26, 2023, to allow the Company to demonstrate compliance with the Public Float Rule."))
    assert (short(f), f["cured"], f["stays"]) == ("size~", ["price"], ["float"])
    # a ground for removal that is no listing standard; a bankruptcy is an event of its own
    assert [ground([x]) for x in ("The Staff has public interest concerns under Listing Rule 5101.", "The Staff believes that the Company is a public shell.", "The Company did not complete a business combination within 36 months as required by IM-5101-2.",
                                  "Following the Chapter 11 petition the Staff determined under Rules 5101, 5110(b) and IM-5101-1 to delist.", "The bid price was below $1.00.")] == [True, True, True, False, False]
    # a dividend on preferred stock is not a debt
    assert debt("On October 2, 2023, Arcimoto, Inc. failed to make its required dividend payment on its Series D 8% Convertible Preferred Stock. Under the terms of the Series D Stock, the dividend rate increased due to such failure from 8% to 15%.") == "own"
    # only warrants or notes, not the shares
    assert w("On October 21, 2026, the NYSE notified Eve Holding, Inc. (the \"Company\") that the NYSE has determined to (a) commence proceedings to delist the Company's public warrants (the \"Warrants\"), and (b) immediately suspend trading in the Warrants due to \"abnormally low selling price\" levels. Trading in the Company's common stock will be unaffected.") == (None, False, [], False)
    assert w("On August 7, 2026, the NYSE notified BlackSky (the \"Company\") that it has determined to commence proceedings to delist the Company's warrants, exercisable for shares of Class A common stock at an exercise price of $92.00 per share.")[0] is None
    assert w("On January 20, 2026, 60 Degrees Pharmaceuticals, Inc. (the \"Company\") received a written notice from Nasdaq indicating that Nasdaq staff has determined to delist the Company's common stock and warrants because of the minimum bid price rule.")[:2] == ("price", True)
    assert w("On December 6, 2023, KORE Group Holdings, Inc. received notice from the New York Stock Exchange (the \"NYSE\") that the Company's warrants to purchase common stock (the \"Warrants\") are no longer suitable for listing based on \"abnormally low\" price levels, and that the NYSE Regulation has determined to commence proceedings to delist the Warrants.")[0] is None
    # fees that are paid by the time of the filing; "if it paid" and the fee for a hearing are something else
    fee = ("On May 10, 2023, the Company received a deficiency letter from Nasdaq notifying the Company that it had not paid certain fees required by Nasdaq Listing Rule 5250(f). Nasdaq would file a Form 25-NSE to remove the Company's securities from listing. "
           "The Company was informed that it did not need to appeal the delisting determination if it paid the past due fee balance on or prior to the date the appeal was due.")
    assert [w(fee + more)[0] for more in ("", " The Company paid the balance due prior to the close of business on May 17th.", " The Company paid the hearing fee.")] == ["other", None, "other"]
    # a move to another US exchange, told in its own words
    for x in ("On March 21, 2023, the Company was approved for listing on the NYSE American. In connection with listing on the NYSE American, the Company will voluntarily delist from the New York Stock Exchange (\"NYSE\").",
              "On April 6, 2023, the staff of NYSE Regulation determined to commence proceedings to delist the common stock of GigCapital5, Inc. On April 11, 2023, GigCapital5 announced that it is moving the listing of its common stock from the NYSE to The Nasdaq Global Market."):
        assert listing(flat(x))["move"], x
    # a blank-check company whose time is up
    for x in ("On March 4, 2025, Valuence Merger Corp. I (the \"Company\") received a written notice from the Nasdaq Listing Qualifications Department that the Company's securities will be delisted from Nasdaq by reason of the failure of the Company to complete its initial business combination by February 28, 2025 (or 36 months from the effectiveness of its IPO registration statement) as required by IM-5101-2.",
              "On October 9, 2023, the Company received a written notice from the staff of Nasdaq stating that since the Company had not completed its initial business combination within 36 months, as required by IM-5101-2, trading of the Company's securities will be suspended at the opening of business on October 16, 2023, and a Form 25-NSE will be filed.",
              "On November 15, 2022, the NYSE notified G&P Acquisition Corp. that the NYSE determined to commence proceedings to delist the Company's Class A common stock and units pursuant to Sections 802.01B and 102.06e of the NYSE Listed Company Manual because the Company failed to consummate a business combination within the time period specified by its constitutive documents."):
        assert (lambda f: (f["warn"], f["own"]))(listing(flat(x))) == ([("other", True)], True), x
    x = ("Pearl Holdings Acquisition Corp (the \"Company\") received a letter from the staff of Nasdaq dated as of December 16, 2022, indicating that, as a result of the Company's failure to complete one or more business combinations by December 14, 2022, the Company did not comply with the requirements of Nasdaq IM 5101-2. "
         "As a result, the Company's ordinary shares, units and warrants (the \"Securities\") became subject to delisting. On December 23, 2022, Nasdaq suspended trading in the Securities and indicated that a Form 25-NSE will be filed with the Securities and Exchange Commission.")
    assert listing(flat(x))["own"] and notice(x, "other", True).startswith("Pearl Holdings")
    x = ("On February 11, 2025, byNordic Acquisition Corporation (the \"Company\") received a letter from Nasdaq stating that the staff has determined that: the Company's securities will be delisted from Nasdaq, trading of the Company's Class A common stock will be suspended at the opening of business on February 18, 2025, pursuant to Nasdaq Listing Rule IM-5101-2. "
         "However, the Staff noted that pursuant to Nasdaq Listing Rule 5815(c)(1)(H), in the case of a Company whose business plan is to complete one or more acquisitions, as described in Rule IM-5101-2, where the Staff's delisting determination letter issued is based on a failure to satisfy the requirement to complete one or more business combinations within 36 months, a hearing request does not stay the suspension.")
    assert listing(flat(x))["own"] and notice(x, "other", True).startswith("On February 11, 2025")
    x = ("On April 2, 2025, Metal Sky Star Acquisition Corporation (the \"Company\") received a letter from Nasdaq stating that the Staff has determined that the Company's securities will be delisted and that trading will be suspended at the opening of business on April 9, 2025. "
         "Since the Company failed to complete its initial business combination by March 31, 2025, the Company did not comply with IM-5101-2, and its securities are now subject to delisting.")
    assert listing(flat(x))["own"], "the ground may stand in the sentence after the news"
    x = ("On July 21, 2022, the Company notified Nasdaq that due to Mr. James' resignation, the Company is no longer in compliance with Nasdaq Listing Rule 5605(c)(2)(A), which requires the audit committee to have three members. "
         "On November 17, 2022, Nasdaq issued a letter to the Company confirming the Company's noncompliance with Nasdaq Listing Rule 5605.")
    assert listing(flat(x))["new"] == {"board": "2022-07-21"}, "a letter that confirms a shortfall is no first notice"
    x = ("On February 7, 2023, the New York Stock Exchange (the \"NYSE\") notified Adit EdTech Acquisition Corp. that trading in the Company's common stock, units and warrants had been halted, as the Company no longer satisfies the continued listing standard of the NYSE "
         "requiring the Company to maintain an average aggregate global market capitalization attributable to its publicly-held shares over a consecutive 30 trading day period of at least $40,000,000.")
    assert [w[0] for w in listing(twofold(flat(x), flat(x)))["warn"]] == ["float"], "the value of the shares in public hands, no rule number"
    x = ("On September 2, 2025, the Company received a written notice from Nasdaq indicating that because the Company did not regain compliance with Nasdaq Listing Rule 5450(b)(2)(A), requiring that the Company maintain a minimum market value of its publicly held shares of "
         "$50,000,000 for 30 consecutive trading days, by September 1, 2025, Nasdaq will consider this deficiency in its decision.")
    assert named(x) == ["size"] and named(x.replace("$50,000,000", "$15,000,000")) == ["float"], "the amount tells which of the two was mistaken"
    x = ("On April 21, 2025, Yotta Acquisition Corporation (the \"Company\") received a letter from Nasdaq stating that the Staff has determined that the Company's securities will be delisted from the Nasdaq Stock Market and trading will be suspended on April 28, 2025. "
         "Since the Company failed to complete its initial business combination by April 19, 2025, the Company did not comply with IM-5101-2, and its securities are now subject to delisting. Additionally, the Company has not paid certain fees required by Listing Rule 5250(f).")
    assert notice(flat(x), "other", True).startswith("Since the Company failed to complete"), "the ground goes before one more reason"
    x = ("On June 6, 2023, the Company received written notice from the staff of Nasdaq that, as a result of its Chapter 11 filing and in accordance with Nasdaq Listing Rules 5101, 5110(b) and IM-5101-1, the staff had determined that the common stock will be delisted from Nasdaq. "
         "In the notice, the staff of Nasdaq referenced concerns about the Company's ability to sustain compliance with all requirements for continued listing and public interest concerns related to the filing.")
    assert notice(flat(x), "other", True).startswith("On June 6, 2023"), "a bankruptcy is told by the decision itself"
    # NYSE's rule 802.01B on shares and holders in public hands, and rule numbers that contradict the words before them
    rows = lambda x: listing(flat(twofold(x, x)))["warn"]
    assert rows("On January 26, 2026, Rithm Acquisition Corp. (the \"Company\") received a notice from the NYSE notifying the Company that it is not in compliance with Section 802.01B of the NYSE Listed Company Manual, which requires an NYSE-listed company to maintain a minimum of 300 public stockholders on a continuous basis.") == [("float", False)]
    x = ("On December 1, 2023, ShoulderUp Technology Acquisition Corp. (the \"Company\") received notice from the NYSE that the Company is not in compliance with the continued listing standard set forth in Section 802.01B of the NYSE's Listed Company Manual (the \"Listing Rule\"). "
         "The Listing Rule requires a listed acquisition company to maintain an average aggregate global market capitalization attributable to its publicly held shares over a consecutive 30 trading day period of at least $40,000,000.")
    assert rows(x) == [("float", False)] and unmark({"q": [twofold(x, x)]}) == {"q": [x]}
    x = ("On April 23, 2025, Cumulus Media Inc. received a notification from Nasdaq indicating that, as a result of the Company's previously disclosed noncompliance with Nasdaq Listing Rules 5450(a)(2) and 5450(b)(1)(A), "
         "Nasdaq has determined to delist the Company's Class A common stock from the Nasdaq Global Market.")
    assert rows(x) == [("price", True), ("size", True)] and unmark(twofold(x, x)) == x, "the number of the rule on holders, but no word about holders: the bid price, whose rule is 5550(a)(2) on the other market"
    assert rows(x.replace("5450(a)(2)", "5450(a)(2), which asks for 400 total holders,"))[0] == ("float", True) and rows("On October 9, 2023, Nasdaq notified the Company that it failed to comply with the total shareholder requirement as set forth in Listing Rule 5450(a)(2).") == [("float", False)]
    assert rows("On March 1, 2026, the Company was notified by the NYSE that it is not in compliance with Section 802.01B because its average global market capitalization over a consecutive 30 trading-day period was less than $50 million and its stockholders' equity was less than $50 million, on a day with 20 million publicly held shares.") == [("size", False)]
    assert rows("On March 12, 2025, the Company received written notification from Nasdaq that the Company's securities would be delisted for failing to comply with the 400 total holders requirement under Listing Rule 5450(a)(2) and the minimum 1,100,000 publicly held shares under Listing Rule 5450(b)(2)(A).") == [("float", True)]
    x = ("On January 31, 2023, Apeiron Capital Investment Corp. (the \"Company\") received a written notice from the NYSE stating that the Company was not in compliance with Section 802.01B of the NYSE Listed Company Manual, which requires a listed company to maintain an average aggregate global market capitalization attributable to its publicly-held shares over a consecutive 30 trading day period of at least $40,000,000 (the \"Market Capitalization Requirement\"). "
         "The NYSE further advised the Company that, as a result of its failure to comply with the Market Capitalization Requirement, the NYSE had determined to commence proceedings to delist the Company's Class A common stock from the NYSE.")
    assert rows(x) == [("float", True)]
    # a notice about warrants alone, though it tells which share they buy
    assert not rows("On December 5, 2022, the NYSE notified Concord, and publicly announced, that the NYSE determined to commence proceedings to delist Concord's warrants, each whole warrant exercisable to purchase one share of Concord's Class A common stock, par value $0.0001 per share (the \"Class A Common Stock\"), at a price of $11.50 per share, and listed to trade on the NYSE under the symbol \"CND WS\" (the \"Warrants\"), from the NYSE due to \"abnormally low\" trading price levels pursuant to Section 802.01D.")
    # trading that stops because the company asked for it
    x = ("The Board of Directors determined to dissolve and liquidate the Company. The Company has requested that Nasdaq (A) suspend trading of the Company's shares of common stock effective before the opening of trading on December 12, 2022, and (B) file with the SEC a Form 25 to delist the shares. "
         "As a result, the shares will be suspended from trading on Nasdaq on December 12, 2022.")
    assert not rows(x)
    # unpaid fees: the sentence that names them
    x = ("On April 21, 2023, Financial Strategies Acquisition Corp. (the \"Company\") received a notice from Nasdaq stating that the Company is not in compliance with Nasdaq Listing Rule 5250(f) because it has not paid certain fees to Nasdaq. The Company's past due fee balance currently totals $133,000. "
         "The Company will be delisted unless it appeals this determination as described pursuant to the procedures set forth in the Nasdaq Listing Rule 5800 Series.")
    assert rows(x) == [("other", True)] and notice(x, "other", True).startswith("On April 21, 2023")
    x = "Because dMY Squared will not complete its initial business combination by such date, the trading of dMY Squared's Class A common stock, warrants, and units will be suspended at the closing of business on September 29, 2025, and a Form 25-NSE will be filed by NYSE American with the Securities Exchange Commission."
    assert listing(flat(x))["warn"] == [("other", True)]
    assert w("On March 24, 2025, the Company received written notice from Nasdaq stating that the Company is not in compliance with Nasdaq Listing Rule 5450(b) because the Company has not maintained a minimum 1,100,000 publicly held shares.")[0] == "float"
    assert listing(flat("On April 11, 2025, the Company received a notice from Nasdaq stating that the Company's failure to file its Annual Report on Form 10-K for the year ended December 31, 2024 serves a basis for delisting the Company's securities from Nasdaq."))["warn"] == [("late", True)]
    # a report that was filed, but without a valid audit or review
    for x, there in (("since its Form 10-Q for the period ended June 30, 2023 was not reviewed by an independent registered public accounting firm, the Company does not comply with Listing Rule 5250(c)(1)", True),
                     ("because the Company's Form 10-K for the year ended December 31, 2022 was audited by a firm that the SEC has barred, the Company no longer complies with Listing Rule 5250(c)(1)", True),
                     ("because the Company has not yet filed its Form 10-K for the year ended December 31, 2022, it does not comply with Listing Rule 5250(c)(1). The new auditor has to audit the financial statements again", False)):
        assert bool(INVALID.search(x)) is there, x
    # a new listing: the day trading began, or the exchange's word; a split, a new name or an old story is none
    new = lambda x, filed: (listed(x, filed) or [None, None])[:2]
    assert new("On June 12, 2023, CalciMedica, Inc. issued a press release announcing that The Nasdaq Stock Market LLC approved its application for listing the Company's common stock on the Nasdaq Capital Market under the ticker symbol \"CALC.\"", "2023-06-12") == ["2023-06-12", True]
    assert new("The Common Stock and Warrants commenced trading on Nasdaq under the symbols \"MDAI\" and \"MDAIW\", respectively, on September 12, 2023.", "2023-09-15") == ["2023-09-12", True]
    assert new("The Class A ordinary shares and Public Warrants are listed for trading on the Nasdaq Capital Market under the symbols \"AERT\" and \"AERTW,\" respectively.", "2023-11-13") == ["", False]
    assert new("The Company's common stock began trading on Nasdaq on a post-reverse split basis on December 4, 2023.", "2023-12-04")[1] is False and new("Our common stock began trading on the Nasdaq Capital Market on June 8, 2022.", "2025-05-30") == ["", False]
    for x in ("Prior to the Closing, the units, common stock and public warrants were listed on the Nasdaq under the symbols \"OLITU,\" \"OLIT\" and \"OLITW.\"", "The Company's warrants commenced trading on The Nasdaq Capital Market on September 25, 2023.", "The shares began trading on the OTCQB marketplace on April 17, 2025."):
        assert listed(x, "2025-05-01") is None, x
    for x, filed in (("On April 19, 2023, Lannett Company, Inc. received a written notice notifying the Company that the NYSE will commence proceedings to delist the Company's common stock (\"Common Stock\") from the NYSE.", "2023-04-20"),
                     ("Trading of the Company's securities on the Pink Tier of the OTC market is expected to commence shortly after the Company's securities are delisted from Nasdaq on April 21, 2025.", "2025-04-21"),
                     ("The Company expects its common stock to begin trading on the OTC Pink market on April 21, 2025, when Nasdaq will suspend trading.", "2025-04-21"),
                     ("On March 27, 2023, the Company issued a press release announcing that the Common Shares will commence trading on the TSX Venture Exchange and its decision to voluntarily delist the Common Shares from The Nasdaq Global Market.", "2023-03-27")):
        assert listed(x, filed) is None, x
    for x, filed in (("The Common Shares began trading on a share consolidation-adjusted basis on the Nasdaq Capital Market on September 8, 2023.", "2023-09-08"),
                     ("On December 12, 2025, the Company announced that it changed its name to Axe Compute Inc. and that its common stock began trading on Nasdaq under the ticker symbol AGPU on December 12, 2025.", "2025-12-12"),
                     ("On November 30, 2022, Nasdaq approved the Company's request to transfer the listing of its common shares from The Nasdaq Global Select Market to The Nasdaq Capital Market. As a result, the Company's common shares will begin trading on The Nasdaq Capital Market effective with the open of trading on December 2, 2022.", "2022-12-02")):
        assert listed(x, filed)[1] is False, x
    # "the transfer resolves the deficiency": on the day of the transfer, not on that of the old notice or of the filing that told it
    done = lambda x: [v[:2] for v in cures(flat(x))]
    assert done("On July 14, 2025, the listing of the common stock of Alpha Modus Holdings, Inc. was transferred to The Nasdaq Capital Market. The transfer resolves (i) the Company's Market Value of Publicly Held Shares deficiency under Nasdaq Listing Rule 5450(b)(2)(C), and Nasdaq's related notice dated January 6, 2025 "
                "(as disclosed in the Company's Current Report on Form 8-K filed on January 10, 2025), and (ii) the Company's Market Value of Listed Securities deficiency under Nasdaq Listing Rule 5450(b)(2)(A), and Nasdaq's related notice dated February 5, 2025.") == [("2025-07-14", "float"), ("2025-07-14", "size")]
    assert done("On October 28, 2022, Nasdaq notified the Company that it no longer meets the Market Value of Listed Securities requirement in Listing Rule 5450(b)(2)(A). On April 19, 2023, Nasdaq approved the Company's application to transfer its listing to The Nasdaq Capital Market. The Company complies with the net income standard of the Nasdaq Capital Market, and the transfer of the listing resolves the October 28, 2022 noncompliance notification.") == [("2023-04-19", "size"), ("2023-04-19", "float"), ("2023-04-19+", "size")]
    assert done("On September 24, 2025, the Company received a written notice indicating the Company has regained compliance with Nasdaq Listing Rule 5250(c)(1), which requires all listed companies to timely file all required periodic financial reports, and Nasdaq Listing Rule 5450(a)(1), which requires listed securities to maintain a minimum bid price of $1.00 per share.") == [("2025-09-24", "late"), ("2025-09-24", "price")]
    assert done("On May 28, 2025, Newton Golf Company Inc. issued a press release announcing its receipt of formal notice from Nasdaq that the Company has regained compliance with the stockholders' equity requirement. On May 27, 2025, the Company received formal notice from Nasdaq stating that the Company has regained compliance with the stockholders' equity requirement.") == [("2025-05-27", "size")]
    # one matter closed, another left open
    assert w("On June 1, 2026, the Company received notice from Nasdaq that it has regained compliance with the stockholders' equity requirement in Nasdaq Listing Rule 5550(b)(1). On June 1, 2026, the Company received a letter from Nasdaq granting the Company an additional 180-day period to regain compliance with Nasdaq's minimum $1.00 bid price requirement.") == ("price", False, ["size"], False)

    # an older matter closed, a newer notice for the next report
    assert w("On June 1, 2026, the Company received a notice from Nasdaq that, as a result of the Company's delay in filing its 1Q2026 10-Q, the Company is not currently in compliance with Nasdaq Listing Rule 5250(c)(1). On May 29, 2026, Nasdaq delivered a notice indicating that as a result of the filing of the 2025 10-K on May 19, 2026, the Company returned to compliance with the Rule.")[0] == "late"
    assert w("On August 26, 2026, Profusa, Inc. received a letter (the \"Determination Letter\") from Nasdaq that the Company had fewer than the 500,000 publicly held shares required under Nasdaq Listing Rule 5550(a)(4). The Determination Letter further stated that, based on correspondence on August 21, 2026, Nasdaq determined that the Company complies with the Publicly Held Shares Requirement.") == (None, False, ["float"], False)

    assert w("On March 16, 2026, Incannex Healthcare Inc. (the \"Company\") received a letter from Nasdaq notifying the Company that the bid price deficiency under Nasdaq Listing Rule 5550(a)(2), which the Company previously reported on in its Current Report on Form 8-K filed on April 23, 2025, has been cured, and that the Company is now in compliance with the Minimum Bid Price Rule.") == (None, False, ["price"], False)
    # the older letter that a statement answers is told after it: closed, not a new warning
    assert w("On October 23, 2026, Medicus Pharma Ltd. (the \"Company\") received written notice from Nasdaq notifying the Company that it had regained compliance with the $1.00 minimum bid price requirement, and that the matter was now closed. On October 20, 2026, the Company received a delisting determination letter from Nasdaq indicating that the Company had not regained compliance with the Minimum Bid Price Requirement and that Nasdaq had determined to delist the Company's common shares.") == (None, False, ["price"], False)
    assert w("On October 19, 2026, the Company received written notice from Nasdaq. Accordingly, the Company has regained compliance with the Minimum Bid Price Requirement of Nasdaq. Prior to receiving the Compliance Notice, the Company received a determination letter from the Staff notifying the Company that it had not regained compliance with the Minimum Bid Price.") == (None, False, ["price"], False)

    c = lambda s: [(d, k) for d, k, _ in cures(flat(s))]
    assert c("On May 19, 2026, Nasdaq confirmed that the Company has regained such compliance.") == [("2026-05-19", "any")]
    assert c("On July 7, 2023, Nasdaq approved the Company's application to list its common stock, units, and warrants on the Capital Market.") == [("2023-07-07", "size"), ("2023-07-07", "float")]
    assert c("On April 20, 2023, the Panel concluded that, as of that date, the Company met the requirements of the Listing Rules for continued listing on The Nasdaq Capital Market, and instructed the Staff to transfer the Company.") == [("2023-04-20", "any")]
    assert not c("These risks include, but are not limited to: (i) the Company's ability to regain compliance; (ii) the Company's ability to obtain approval to transfer its listing to the Nasdaq Capital Market.")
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
    assert c("On April 21, 2026, the Panel determined that the Company has regained compliance with the stockholders' equity requirement in Nasdaq Listing Rule 5550(b)(2) and has otherwise evidenced compliance with all other applicable criteria for continued listing.") == [("2026-04-21", "size"), ("2026-04-21", "any")]
    # the conditions of the panel's decision are met as well: that ends whatever was before the panel
    assert c("On July 29, 2025, Greenlane Holdings, Inc. received a letter from Nasdaq that the Company has demonstrated compliance with Listing Rule 5550(a)(2) (the \"Bid Price Rule\") and satisfied the conditions of the Hearings Panel's (\"Panel\") decision dated May 30, 2025.") == [("2025-07-29", "price"), ("2025-07-29", "panel")]
    # two rules in one sentence, but not the rule that the same letter still holds against the company
    assert c("On September 11, 2026, Nasdaq confirmed that Celularity has regained compliance with the minimum bid price requirement under Listing Rule 5550(a)(2) and the minimum market value of listed securities requirement under Listing Rule 5550(b)(2).") == [("2026-09-11", "price"), ("2026-09-11", "size")]
    assert c("On August 27, 2026, Nasdaq confirmed that the Company had regained compliance with the Minimum Bid Price Requirement and separately notified the Company of the Staff's determination to delist its common stock for failure to satisfy the MVLS Requirement.") == [("2026-08-27", "price")]
    assert sorted(c("On August 12, 2026, the Panel has notified the Company that, as part of the phase-down to The Nasdaq Capital Market, the Company had regained compliance with (i) the stockholders' equity rule, which satisfied the alternative to the MVLS requirement, and (ii) the MVPHS requirement.")) == [("2026-08-12", "float"), ("2026-08-12", "size")]
    # a move to Nasdaq's lower market, once approved, ends what only the higher market asked for
    tier = [("size", "2022-03-03"), ("float", "2022-03-03")]
    assert sorted((k, d) for d, k in c("On March 3, 2022, Tonix Pharmaceuticals Holding Corp. (the \"Company\") received approval from the Listing Qualifications Department of The Nasdaq Stock Market (\"Nasdaq\") to transfer the listing of the Company's common stock from the Nasdaq Global Market to the Nasdaq Capital Market (the \"Approval\").")) == sorted(tier)
    assert c("On July 31, 2026, the Panel granted the Company's request to transfer the Company's listing to The Nasdaq Capital Market, effective August 4, 2026, and granted the Company an exception to demonstrate compliance with the $2.5 million stockholders' equity requirement of Listing Rule 5550(b)(1).") == [("2026-07-31", "float")]
    for no in ("The Panel granted the Company's request for continued listing on Nasdaq, subject to the Company's application to transfer its listing from the Nasdaq Global Market to the Nasdaq Capital Market on or before October 20, 2025.",
               "The Panel granted the Company's request for continued listing on Nasdaq, subject to the following conditions: (i) on or before August 7, 2026, the Company must file an application to transfer to The Nasdaq Capital Market.",
               "On May 6, 2019, the Board of Directors of the Company approved an application to transfer the Company's common stock to the Nasdaq Capital Market.",
               "If such transfer request was granted, the Company would transfer its listing to the Nasdaq Capital Market."):
        assert not c(no), no
    # the exchange takes its notice back, calls the shortfall over or closes the matter
    assert c("On July 25, 2023, the Partnership received notice from the NYSE informing the Partnership that it has resolved the continued listing deficiency with respect to low selling price as described in Section 1003(f)(v) of the Company Guide. As a result, the staff of NYSE Regulation has withdrawn its delisting determination.") == [("2023-07-25", "price")] * 2
    assert c("On February 8, 2023, the Company received a written notice from the Staff notifying the Company that the Staff is withdrawing the MVLS Notice and closing the matter upon determining that the Company would have met the MVLS Requirement.") == [("2023-02-08", "size")]
    assert c("On May 23, 2023, the Company received a letter from Nasdaq confirming that the Company had regained compliance with the Shareholders' Equity Requirement and is in compliance with all other applicable requirements for listing on Nasdaq. Accordingly, the Panel determined to continue the listing of the Company's securities on Nasdaq and closed the matter.") == [("2023-05-23", "size"), ("2023-05-23", "any"), ("2023-05-23", "size")]
    assert c("On April 4, 2019, the Company received a written notice from the Panel that the Minimum Bid Price deficiency had been cured and that an extension through April 30, 2019 had been granted to demonstrate compliance with the Stockholders' Equity Rule.") == [("2019-04-04", "price")]
    for no in ("The Panel granted the Company's request, on the condition that on March 31, 2023, the Company had demonstrated compliance with the Shareholders' Equity Requirement.",
               "On May 1, 2023, the Company withdrew its request for a hearing before the Nasdaq Hearings Panel on the delisting determination.",
               "With the staff we hired, we have remediated the deficiency in our internal control over the listing of accounts."):
        assert not c(no), no
    # the day of the statement, not the ends of a period, an older notice or the next sentence run on
    assert c("On April 24, 2026, the Company received a letter from Nasdaq. For 10 consecutive business days, from April 10, 2026, to April 23, 2026, the Company's MVPHS has been $15,000,000 or greater, and, as a result, the Company has regained compliance with the Rule.") == [("2026-04-24", "float")]
    assert c("We previously received a notice relating to Nasdaq's minimum bid price requirement in March 2025 and regained compliance in September 2025.") == [("2025-09", "price")]
    assert c("On May 4, 2026, we effected the Reverse Stock Split and on May 29, 2026, we received notice from Nasdaq that we have regained compliance with the Bid Price Rule.") == [("2026-05-29", "price")]
    assert c("Subsequent to March 31, 2026, we regained compliance with the MVPHS Requirement.") == [(None, "float")]
    assert c("On April 24, 2026, Nasdaq notified us that we had regained compliance with Nasdaq Listing Rule 5450(b)(2)(C), and that this matter is now closed.") == [("2026-04-24", "float")]
    assert c("On September 9, 2026, Tevogen Inc. received written notice from Nasdaq that it had regained compliance with the $15 million minimum market value of publicly held shares requirement under Nasdaq Listing Rule 5450(b)(2&3)(C) for continued listing.") == [("2026-09-09", "float")]
    assert c("On May 9, 2026, Nasdaq determined that the Company has regained compliance with Nasdaq Listing Rule 5450(b)(1)(A), the minimum stockholders' equity requirement.") == [("2026-05-09", "size")]
    assert c("On October 14, 2025, a hearing was held. Nasdaq subsequently confirmed that the Company had regained compliance with its deficiencies, On February 18, 2026, the Company received a notice that its MVLS had closed below the minimum.")[0][0] == "2025-10-14+"
    assert not c("Although we previously regained compliance with the Nasdaq minimum bid price requirement, there is no guarantee that we will remain in compliance.")
    for no in ("As of June 17, 2026, the Company had neither regained compliance with the Bid Price Rule nor met the condition for an extension.",
               "The compliance period expired on July 27, 2026 without the Company having regained compliance with the Bid Price Rule.",
               "The Company submits this report to the Panel in support of a determination that the Company has regained compliance with the Stockholders' Equity Requirement.",
               "The Company will be subject to a Mandatory Panel Monitor for one year from the date the Nasdaq staff confirms the Company has regained compliance with the Bid Price Rule.",
               "There is a risk that the Panel disagrees with our belief that we have regained compliance with the equity rule.", "Regained Compliance with the Stockholders' Equity Requirement",
               "The Board determined that the Company meets the definition of a \"shell company\" under Rule 12b-2 of the Exchange Act."):
        assert not c(no), no
    # one million dollars of publicly held shares is not the one-dollar price rule
    assert w("On December 11, 2026, the Company received a notice from Nasdaq indicating that the Company no longer meets the requirement under Nasdaq Listing Rule 5550(a)(5) to maintain a minimum MVPHS of $1,000,000.")[0] == "float"

    # Form 25: the company's shares, or only a paper that buys them
    off = lambda x: removes_shares(f"<notificationOfRemoval><descriptionClassSecurity>{x}</descriptionClassSecurity></notificationOfRemoval>")
    for x in ("Common Stock, Warrants", "Class A Common Stock; Warrants, each whole warrant exercisable for 1/15th of a share of Class A common stock", "Common Units Representing Limited Partner Interests",
              "Common Stock &amp; 8.125% Series A Cumulative Redeemable Preferred Stock", "American Depositary Shares, each representing one Ordinary Share"):
        assert off(x), x
    for x in ("Redeemable Warrants, each whole warrant exercisable for one share of Common Stock at an exercise price of $11.50", "7.375% Series B Cumulative Redeemable Perpetual Preferred Shares",
              "Units, each consisting of one share of Class A Common Stock and one half of one redeemable warrant", "Common Stock Purchase Warrants", "Depositary Shares, each representing a 1/1,000th interest in a share of Preferred Stock", "unit, right"):
        assert not off(x), x
    assert removes_shares("<p>(Address and telephone number of Issuer's principal executive offices)</p><p>Common Stock, par value $0.0001 per share</p><p>(Description of class of securities)</p>")
    # what the notices of 2014 to 2023 taught, each from a real filing: (what it says, how it is read)
    for text, want in (
            ("On November 11, 2014, the Company received notification from the NYSE MKT that the Company is not in compliance with Section 1003(a)(i) of the Company Guide given its stockholders' equity. In its notification, the Exchange acknowledged that the Company had resolved the continued listing deficiency with respect to Sections 134 and 1101 in that it had filed its Form 10-K. The Exchange further acknowledged that the Company had resolved its deficiency with respect to Section 1003(f)(iv) since it had paid its outstanding listing fees.", "size"),
            # bankruptcy, a shell, unpaid fees: a decision of its own, whatever older letters say
            ("On November 17, 2017, Real Industry, Inc. received written notice from Nasdaq stating that in accordance with Nasdaq Listing Rules 5101, 5110(b) and IM-5101-1, Nasdaq has determined that the Company's common stock will be delisted from Nasdaq. As previously disclosed, the Company's bid price was below $1.00.", "other!"),
            ("On May 8, 2014, the Company received a letter from Nasdaq indicating that the Staff believes the Company is a \"public shell\" and the continued listing of its securities is no longer warranted. Accordingly, unless the Company requests an appeal of the Staff's determination, trading of the Company's common stock will be suspended and the Company's securities will be removed from listing and registration on Nasdaq.", "other!"),
            ("On May 10, 2023, the Company received a deficiency letter from Nasdaq notifying the Company that it had not paid certain fees required by Nasdaq Listing Rule 5250(f). On May 11, 2023, the Company received a deficiency letter from Nasdaq notifying the Company that it is not in compliance with the minimum bid price of $1.00 per share in Nasdaq Listing Rule 5550(a)(2).", "other+price"),
            # other words for a decision
            ("On April 28, 2014, FAB Universal Corp. received a notice from the NYSE MKT LLC indicating that the staff of NYSE MKT intends to strike the common stock of the Company from listing on the NYSE MKT by filing a delisting application with the SEC.", "other!"),
            ("On February 19, 2015 the Company received a notice from Nasdaq indicating that, since the Company failed to file the Form 10-Q for the quarter ended September 30, 2014 by the required date, trading of the Company's common stock will be suspended from The Nasdaq Capital Market at the opening of business on March 2, 2015. The Company has appealed the above determination to a Hearings Panel.", "late!"),
            ("On January 7, 2016, Perseon Corporation received a notice from Nasdaq stating that the Company failed to solicit proxies and hold an annual meeting of stockholders, as required by Nasdaq Listing Rules 5620(a) and (b). Accordingly, trading in the Company's common stock will be suspended at the opening of business on January 19, 2016 and a Form 25-NSE will be filed with the Securities and Exchange Commission.", "board!"),
            ("As previously reported, on March 29, 2018, Netlist, Inc. received a letter from Nasdaq, notifying the Company that its securities are subject to delisting because the Company failed to comply with Nasdaq Listing Rule 5550(a)(2). The Company has elected to pursue such an appeal, and it will request a hearing for the appeal.", "price!"),
            # a right, a chance or a plan is no decision
            ("Due to the delay in filing its Form 10-Q for the quarter ended June 30, 2019, the Company received a notice from the NYSE stating that it is not in compliance with Section 802.01E. The NYSE notice also states that the NYSE reserves the right to commence delisting proceedings at any time if circumstances warrant.", "late"),
            ("On February 5, 2020, the Company received a letter from Nasdaq indicating that it no longer complies with the minimum bid price requirement in Nasdaq Listing Rule 5550(a)(2). If the Company does not regain compliance, then Nasdaq will notify the Company of its determination to delist the Company's common stock, at which point the Company will have an opportunity to appeal.", "price"),
            # two matters in one filing; the news first, in the order the filing names the rules
            ("On October 9, 2023, the Company received a deficiency letter from Nasdaq that its closing bid price was below US$1.00 per share as required by Listing Rule 5550(a)(2). As previously reported, on April 13, 2023, the Company was notified that its MVLS was below the minimum of US$35 million. On October 11, 2023, the Company received a determination letter stating that the Company has not regained compliance with the MVLS requirement. The Letter stated that, unless the Company requests an appeal, the Staff has determined that the Company's common stock will be scheduled for delisting.", "price+size!"),
            ("On January 5, 2017, the Company received a notice from NYSE MKT LLC that it is not in compliance with Section 1003(a)(ii) and Section 1003(f)(v) of the Company Guide.", "size+price"),
            ("As previously disclosed on November 27, 2015, on November 24, 2015 the Company received a letter that its Common Stock no longer met the minimum closing bid price of $1.00 per share in Rule 5550(a)(2). On May 17, 2016, the Company received a letter from Nasdaq notifying the Company that its stockholders' equity was below the minimum stockholders' equity of $2,500,000 set forth in rule 5550(b)(1).", "size"),
            ("On January 16, 2018, InspireMD, Inc. received notification from the NYSE AMERICAN that the Company is not in compliance with certain continued listing standards. This was in addition to our prior disclosed non-compliance with Sections 1003(a)(ii)-(iii) of the Company Guide. The Deficiency Letter states that the Company's shares have been selling for a low price per share for a substantial period of time.", "price"),
            # the rules a company does meet are not the one it breaks
            ("As previously disclosed, on September 5, 2017, the Company received a letter from Nasdaq that it no longer meets the minimum bid price of $1 per share in Rule 5550(a)(2). On March 6, 2018, the Company received a letter granting an additional compliance period of 180 calendar days to regain compliance. Nasdaq granted it after the Company continued to meet the continued listing requirement for market value of publicly held shares and all other initial listing standards, with the exception of the Bid Price Requirement.", "price"),
            # a hearings panel lets it stay; what counts is the later of the panel's word and the exchange's
            ("On January 24, 2018, the Company received formal notification that the Nasdaq Hearings Panel had determined to grant the Company's request for the transfer of its listing to The Nasdaq Capital Market, pursuant to an extension through May 14, 2018 to evidence compliance. As previously disclosed, on November 17, 2017, the Staff had determined to delist the Company's securities due to non-compliance with Listing Rule 5450(b)(1)(A).", "size~"),
            ("On December 1, 2023, Sonic Foundry, Inc. received notice that the Nasdaq Hearings Panel has determined to delist the Company's common stock. As previously disclosed, on January 6, 2023, the Staff notified the Company that it no longer complied with Listing Rule 5550(a)(2). On July 6, 2023, the Staff notified the Company that it had determined to delist the Company as it did not comply with the bid price requirement. On October 9, 2023, the Nasdaq Hearings Panel issued a decision granting the Company an extension until October 31, 2023.", "price!"),
            ("On July 26, 2023, Connexa Sports Technologies Inc. received a letter from Nasdaq indicating that its stockholders' equity did not satisfy the continued listing requirement under Rule 5550(b)(1). On April 12, 2023, Nasdaq notified the Company that the Panel had granted the Company's request for continued listing subject to the filing of the delinquent Form 10-K.", "size"),
            ("As previously disclosed, on May 5, 2026, Purple Innovation, Inc. received a letter from Nasdaq indicating that the bid price of the Company's listed security had closed at less than $1 per share and did not comply with Listing Rule 5450(a)(1). On July 20, 2026, the Company received a written decision from the Panel noting the Panel's determination to grant the Company's request for continued listing on Nasdaq, subject to the condition that, on or before July 31, 2026, the Company demonstrate compliance with the Rule.", "price~"),
            # which rule a decision is about, when the filing also retells other matters
            ("On August 27, 2026, GeoVax Labs Inc. received a Staff Determination Letter from Nasdaq notifying the Company that the Staff has determined to delist the Company's common stock. Nasdaq determined that the Company does not comply with Nasdaq Listing Rule 5550(a)(2), which requires a minimum bid price of $1.00 per share. As previously disclosed, the Company received a notification from Nasdaq that it was not compliant with the minimum $2,500,000 stockholders' equity requirement under Nasdaq Listing Rule 5550(b). The Company plans to timely request a hearing before the Nasdaq Hearings Panel before the September 3, 2026 deadline.", "price!"),
            ("As previously disclosed, Triller Group Inc. received a delisting determination letter on October 14, 2025, from Nasdaq, due to the Company's non-compliance with Nasdaq Listing Rule 5250(c)(1). On December 3, 2025, the Company received a decision letter from the Panel, indicating that the Panel had determined to grant the Company an exception period to continue its listing on Nasdaq subject to the condition that on or before February 27, 2026, the Company shall demonstrate compliance with the $1.00 per share minimum bid price requirement. On December 26, 2025, the Company received notice from the Panel stating that the Panel had determined to delist the Company's securities from Nasdaq.", "late!"),
            ("On November 20, 2026, the Company received a letter from the Staff notifying the Company that the closing bid price of the Common Stock had been $0.10 or less for ten consecutive trading days and that the Staff has determined to delist the Common Stock. The Staff Determination relates solely to the Bid Price Requirement; as previously disclosed, the Staff notified the Company that it had regained compliance with the minimum stockholders' equity requirement of Nasdaq Listing Rule 5550(b)(1). The Staff Determination states that trading in the Common Stock will be suspended at the opening of business on November 27, 2026.", "price!"),
            ("As previously disclosed, on May 11, 2026, Glucotrack, Inc. received a Staff Determination letter from Nasdaq notifying the Company that it no longer complied with Rule 5550(a)(2). The Company intends to timely request a hearing before a Nasdaq Hearings Panel by May 18, 2026, to appeal Nasdaq Staff's determination. On May 15, 2026, the Company received a second letter from Nasdaq notifying the Company that it no longer meets the $2,500,000 minimum stockholders' equity requirement set forth under Listing Rule 5550(b)(1). Accordingly, the failure to comply with the Minimum Stockholders' Equity Requirement has become an additional basis for delisting.", "price!+size!"),
            # other words: "would cease ..., and that Nasdaq determined", "determining to delist", "expects to file with Nasdaq an appeal", "by timely filing a request"
            ("On December 31, 2025, the Company received a letter from Nasdaq stating that trading of the Company's securities on Nasdaq would cease at the close of trading on January 2, 2026, and that Nasdaq determined to delist the Company's securities based on the Company's failure to satisfy Nasdaq Listing Rule 5550(b)(1) (minimum stockholders' equity) and Nasdaq Listing Rule 5250(c)(1) (timely filing of periodic reports).", "size!+late!"),
            ("As previously disclosed, trading in the common stock was suspended effective at the open of trading on August 26, 2026, due to the Company's non-compliance with the minimum bid price requirement set forth in Nasdaq Listing Rule 5550(a)(2). On October 23, 2026, the Company received a written decision from the Panel denying the Company's request for continued listing and determining to delist the Company's securities from Nasdaq.", "price!"),
            ("On March 20, 2026, the Company received a notice from Nasdaq indicating that the Common Stock did not meet the minimum bid price required set forth in Nasdaq Listing Rule 5550(a)(2). The Company expects to file with Nasdaq an appeal of the Nasdaq staff's delisting determination no later than March 27, 2026.", "price!"),
            ("As previously reported, on May 19, 2026, Tempest Therapeutics, Inc. received a notice from Nasdaq stating that the Company was not in compliance with Nasdaq Listing Rule 5550(b)(1). On November 17, 2026, the Company received a delisting notification from the Staff, notifying the Company that it did not meet the terms of the extension for compliance with the Minimum Stockholders' Equity Rule. The Company plans to appeal the Staff's delisting determination by timely filing a request for an oral hearing before the Nasdaq Hearings Panel.", "size!"),
            ("The Company expects that trading in its common stock on Nasdaq will be suspended and that Nasdaq will submit an application to the Securities and Exchange Commission to delist the Company's common stock. On January 4, 2019, the Company received notice from Nasdaq that the Company is not in compliance with Nasdaq Listing Rule 5550(a)(2).", "price"),
            # one more ground for a delisting that is under way counts as decided; not when it "could" be one or is only retold
            ("On May 6, 2026, Allied Gaming & Entertainment Inc. received a notice notifying the Company that the Staff has determined that the Company's Common Stock will be scheduled for delisting from The Nasdaq Capital Market. The Staff Determination was issued on the grounds that the Company has not regained compliance with the Minimum Bid Price Rule. Accordingly, the Delinquent 10-K serves as an additional basis for delisting the Common Stock from Nasdaq.", "price!+late!"),
            ("On January 6, 2026, the Company received a determination letter from Nasdaq stating that because the Company did not hold an annual meeting of stockholders as required by Nasdaq Listing Rule 5620(a), the resulting non-compliance would be an additional basis for delisting the Company's securities.", "board!"),
            ("On May 1, 2026, the Company received a letter from Nasdaq. As a result, the Company does not comply with the minimum 500,000 Publicly Held Shares requirement set forth in Nasdaq Listing Rule 5550(a)(4). Accordingly, this matter serves as an additional basis for delisting the Company's securities from Nasdaq. In addition, the Company will remain non-compliant with both the minimum $1 bid price requirement and the Publicly Held Shares Requirement.", "float!"),
            ("On May 22, 2026, Nasdaq notified the Company that its non-compliance with Nasdaq Listing Rule 5250(c)(1) could serve as an additional basis for delisting.", "late"),
            ("On November 20, 2014, BG Medicine, Inc. received written notice from NASDAQ indicating that the Company did not meet the minimum $2.5 million in stockholders' equity required by NASDAQ Listing Rule 5550(b)(1). The Company has 45 calendar days to submit a plan. As previously disclosed on September 11, 2014, the Company received a letter that its common stock did not maintain a minimum closing bid price of $1.00. The Minimum Bid Price Deficiency serves as an additional basis for delisting the Company's common stock from NASDAQ, in addition to the deficiency described above.", "size"),
            # a fund, a trust or a blank-check company that ends itself; the exchange's own decision goes first
            ('On August 7, 2018, United States Commodity Funds LLC announced that its board of directors had approved a plan of liquidation and termination to (i) liquidate UHN and (ii) terminate the continuous offering of UHN. Trading in the shares of UHN on the NYSE Arca will be suspended prior to the open of market on September 7, 2018.', "leave"),
            ('On December 26, 2014 shares of the Direxion Daily Gold Bear 3X Shares (the "Fund") will cease trading on the NYSE Arca, Inc. On or about December 30, 2014, the Fund will liquidate its assets and distribute cash pro rata to all remaining shareholders.', "leave"),
            ('On January 9, 2023, Calithera Biosciences, Inc. announced that our Board of Directors had unanimously approved the dissolution and liquidation of Calithera Biosciences. In light of our planned dissolution, on January 24, 2023, we received written notice from Nasdaq advising us that pursuant to Listing Rule 5101, Nasdaq believes that we are a "public shell," and that the continued listing of our securities is no longer warranted.', "other!"),
            ('On September 30, 2026, Spark I Acquisition Corporation received a written notice from Nasdaq that the Company\'s securities will be delisted from Nasdaq by reason of the failure of the Company to complete its initial business combination by September 29, 2026 as required by IM-5101-2.', "other!"),
            # the shares and, apart from them, the warrants
            ("On November 9, 2026, the NYSE notified PSQ Holdings, Inc. that it had determined to commence proceedings to delist the Company's Class A common stock and public warrants from the NYSE. NYSE Regulation reached its decision as a result of the Company's non-compliance with Section 802.01B of the NYSE's Listed Company Manual. Further, NYSE Regulation determined that the Warrants are no longer suitable for listing based on \"abnormally low selling price\" levels pursuant to Section 802.01D of the NYSE's Listed Company Manual.", "size!"),
            ("On February 20, 2018, the Company received a notice from Nasdaq acknowledging that the Company has met the Common Stock Listing Requirement and that the Company's common stock will continue to be listed. As previously disclosed, the Company received a notice from Nasdaq of the Company's non-compliance with the minimum number of round lot stockholders for its common stock and warrants. Additionally, the Panel had determined to delist the Company's warrants and suspend the trading of the Company's warrants.", "-"),
            # nothing: only warrants, a redemption, a merger, a risk factor, the item's own title
            ("On August 22, 2023, the NYSE notified WeWork Inc., and publicly announced, that the NYSE has determined to commence proceedings to delist the Company's warrants, each whole warrant exercisable to purchase one share of the Company's Class A common stock, par value $0.0001 per share, at a price of $11.50 per share.", "-"),
            ("Notice of Delisting or Failure to Satisfy a Continuing Listing Rule or Standard; Transfer of Listing. In connection with the Preferred Stock Redemption, trading in the Preferred Stock was suspended on the NYSE prior to the opening of business on September 22, 2023.", "-"),
            ("On May 17, 2018, Skyline Corporation announced its intent to transfer the trading of its common stock to the New York Stock Exchange from the NYSE American. Such factors, among others, include, but are not limited to: potential failure to obtain shareholder approval of the Exchange-related proposals.", "-"),
            # the company's own choice
            ("On October 6, 2017 the Board of Directors (the \"Board\") of Rentech, Inc. (the \"Company\") made a determination to delist the Company's shares of common stock from the NASDAQ Capital Market and transfer them to the OTCQB Market.", "leave"),
            # closed, but not by an older statement about an older letter
            ("On November 6, 2014, the Company received a letter that it has failed to comply with Rule 5550(b)(2), a minimum Market Value of Listed Securities of $35 million. On December 2, 2014, the Staff notified the Company that its market value has been $35,000,000 or greater. The Staff also stated that the Company has regained compliance with the Rule and the matter is now closed.", "-"),
            ("On November 29, 2018, the Company received written notice from Nasdaq that it is not in compliance with the minimum bid price requirement in Rule 5550(a)(2). The Company previously received a similar notification from Nasdaq on November 28, 2017 and announced that it regained full compliance with the Bid Price Rule on June 29, 2018.", "price")):
        assert short(listing(flat(text))) == want, (short(listing(flat(text))), want, text[:90])

    # a statement about one rule closes only that rule, also when the rule has no number
    c = lambda s: [(d, k) for d, k, _ in cures(flat(s))]
    assert c("On October 16, 2023, Nasdaq notified the Company that it had regained compliance with the Voting Rights Rule.") == [("2023-10-16", "other")]
    assert c("On March 28, 2023, the Company received a notice from NASDAQ stating that the Company's fee delinquency has been cured, and as a result the Company has regained compliance with the applicable listing standard.") == [("2023-03-28", "other")]
    assert c("On August 1, 2023, NYSE provided notice that the Company had regained compliance with the minimum stock price standard, however, the Company continues to be out of compliance with the market capitalization standard.") == [("2023-08-01", "price")]
    assert c("On April 13, 2023, the Company completed an underwritten public offering. After completing this transaction, the Company regained compliance with NASDAQ regarding the notice it received on November 22, 2022.") == [("2023-04-13+", "any")]
    assert c("Ms. Hutchings' appointment to the Audit Committee cures the Company's non-compliance with the audit committee requirements of Nasdaq Listing Rule 5605.") == [(None, "board")]
    # an end told in other words: in an exchange notice "the Rule" is enough; the day the shortfall arose is not the day it ended
    here = lambda s: [(d, k) for d, k, _ in cures(flat(s), here=True)]
    letter = "On April 3, 2023, the Company received a letter from Nasdaq that it failed to comply with the $50,000,000 market value of listed securities requirement (the \"Rule\"). "
    over = "On November 9, 2023, the staff determined that the Company met all standards to phase down. Accordingly, the Company has regained compliance with the Rule and this matter is now closed."
    assert here(letter + over) == [("2023-11-09", "size")] and c(letter + over) == [] and short(listing(letter + over)) == "-"
    assert here("The notification stated that the matter of the price deficiency, which arose as of August 8, 2017, is now closed.") == [(None, "any")]
    assert here("The Company previously received a similar notice about its bid price on December 26, 2017 but regained compliance on February 1, 2018.") == [("2018-02-01", "price")]
    assert c("On June 8, 2023, Biora received a letter from Nasdaq notifying it that the Company's previously announced noncompliance with the $50 million in total assets and $50 million in total revenue requirement "
             "for continued listing on The Nasdaq Global Market has been cured. Accordingly, the letter provided that the matter has been closed with Nasdaq.") == [("2023-06-08", "size"), ("2023-06-08", "size")]
    assert c("On May 1, 2023, the price closed above $1.00. Accordingly, the Company is considered to have regained compliance with NYSE's continued listing standards.") == [("2023-05-01+", "price")]
    assert c("The Company will be considered to have regained compliance with NYSE's continued listing standards on May 1, 2023.") == []
    assert c("On April 24, 2023, the Company paid the requisite listing fee, and on April 26, 2023, the Company received notice from Nasdaq that Nasdaq considers the matter closed.") == [("2023-04-26", "other")]

    assert c("Although it has regained compliance with the minimum bid price requirement of Nasdaq, the Company is also required to demonstrate compliance with the equity requirement in Listing Rule 5550(b)(1) by March 31, 2023.") == [(None, "price")]
    seat = ("On October 23, 2026, the Company notified Nasdaq that it was no longer in compliance with the majority independent director requirement under Rule 5605(b)(1) and the audit committee requirement under Rule 5605(c)(2)(A). "
            "On October 27, 2026, the Board appointed Melanie Furlan to the Audit Committee and the Audit Committee deficiency has been cured. ")
    assert short(listing(seat)) == "board" and short(listing(seat.replace("the majority independent director requirement under Rule 5605(b)(1) and ", ""))) == "-"

    # a first notice, with the day of its letter; not a second grace period, an older letter retold, a decision or a panel's word
    new = lambda s: listing(flat(s))["new"]
    assert new(price) == {"price": "2026-07-21"}
    assert new("On May 18, 2023, HTG received notice from Nasdaq that its stockholders' equity fell below $2.5 million and does not satisfy Rule 5550(b)(1). The Company has 45 calendar days to submit a plan to regain compliance with the Rule.") == {"size": "2023-05-18"}
    assert new("As previously disclosed, on July 21, 2026, the Company received a notice from Nasdaq that its bid price has been below $1.00 for thirty consecutive business days and it is not in compliance with Rule 5550(a)(2).") == {}
    assert new("On July 21, 2026, Nasdaq notified the Company that it has not regained compliance with the $1.00 bid price requirement and is eligible for an additional 180 calendar day period.") == {}
    assert new("On April 12, 2023, ContraFect received notice that the Nasdaq Hearings Panel had granted the Company's request for continued listing, subject to the Company evidencing compliance with the $2.5 million stockholders' equity requirement in Rule 5550(b)(1). The Company has 45 calendar days to update its plan.") == {}
    votes = "On June 21, 2023, BitNile Metaverse, Inc. received a letter from the Staff of Nasdaq notifying the Company that it has violated Nasdaq's voting rights rule set forth in Listing Rule 5640."
    fees = "On September 12, 2014, KiOR, Inc. received a notification of deficiency from NASDAQ based on the Company's failure to pay certain fees required by Listing Rule 5250(f)."
    plain = "On May 1, 2026, the Company received a letter from Nasdaq that it is not in compliance with a continued listing rule."
    assert [(short(f), f["own"]) for f in map(listing, (votes, fees, plain))] == [("other", True), ("other", True), ("other", False)]
    assert short(listing("Accordingly, the Company has not filed a Form 25 and the Company's Common Stock will continue to trade on NASDAQ.")) == "-"
    trust = "Notice of Noncompliance with a Continued Listing Rule or Standard. On February 4, 2021, the Trust requested an extension from the NYSE until April 15, 2021 to cure the filing delinquency."
    assert short(listing(trust)) == "late" and notice(trust, "late", False).startswith("On February 4"), "a title is never the sentence quoted"
    twice = ("On May 5, 2026, the Company received a notice from Nasdaq that as a result of the Company's filing under the Bankruptcy Code its Common Stock will be suspended from trading and delisted. "
             "On January 7, 2026, Nasdaq also notified the Company that it had failed to maintain compliance with the $1 minimum bid price requirement.")
    assert notice(twice, "other", True).startswith("On May 5") and notice(twice, "price", False, alone=False).startswith("On January 7")

    # a matter that the filing only retells, a letter that gives 180 days, a company that does not appeal
    got = lambda s: listing(flat(s))
    lens = ('As previously disclosed, on November 18, 2025, F45 Training Holdings Inc. received a notice from the NYSE that the Company is not in compliance with Section 802.01E of the NYSE Listed Company Manual because it did not timely file its Form 10-Q. '
            'On May 22, 2026, the NYSE notified the Company that it is not in compliance with Section 802.01C because the average closing price of its common stock was less than $1.00 over a consecutive 30 trading-day period.')
    assert [(k, d) for k, _, d, _ in got(lens)["back"]] == [("late", "2025-11-18")] and got(price)["back"] == []
    half_year = ("On May 2, 2026, Mobix Labs, Inc. received a letter from Nasdaq notifying the Company that it is not in compliance with the $1.00 minimum bid price requirement in Listing Rule 5450(a)(1). "
                 "The Company has a period of 180 calendar days, or until October 29, 2026, to regain compliance.")
    assert new(half_year) == {"price": "2026-05-02"}
    wind = ("On December 1, 2026, the Company received a written notice from Nasdaq indicating that the Staff has determined that the Company did not return to compliance with Listing Rule 5450(b)(2)(A) by November 22, 2026. "
            "The Company does not intend to appeal these determinations.")
    assert short(got(wind)) == "size!" and notice(wind, "size", True).startswith("On December 1")
    ends = "On October 31, 2026, Zovio Inc received a notice from Nasdaq that the Company has not regained compliance with Listing Rule 5450(a)(1). Due to its previously disclosed pending dissolution, the Company has elected not to appeal the delisting of its common stock."
    assert short(got(ends)) == "price!"
    unless = ("On April 20, 2026, NorthView Acquisition Corp. received notice from Nasdaq that, because of the Company's failure to pay certain annual fees, the Company no longer complies with Nasdaq Listing Rule 5250(f). "
              "If, however, the Company elects not to appeal Nasdaq's determination, the Company's common stock will be delisted at the open of business on May 1, 2026.")
    assert short(got(unless)) == "other!"
    months = ('On November 10, 2026, Edoc Acquisition Corp. received a notice from Nasdaq indicating that the Company has failed to comply with Nasdaq IM-5101-2, which requires that a special purpose acquisition company must complete a business combination within 36 months. '
              'Additionally, on September 25, 2026, Nasdaq notified the Company that it did not comply with Nasdaq Listing Rule 5550(a)(3), due to the failure to maintain 300 public holders. Pursuant to the Notice, this deficiency serves as an additional basis for delisting. '
              "Unless the Company timely requests a hearing before the Panel, the Company's securities would be subject to suspension and delisting at the opening of business on November 21, 2026.")
    assert got(months)["warn"] == [("other", True), ("float", True)] and got(months)["own"] and notice(months, "float", True, alone=False).startswith("Additionally")
    assert short(got('On August 4, 2026, Greenlane Holdings, Inc. received a letter from Nasdaq notifying the Company that it no longer is in compliance with the minimum 500,000 publicly held shares requirement in Listing Rule 5550(a)(4).')) == "float"
    late_meeting = ("On January 23, 2026, GameSquare Holdings, Inc. received a notification letter from Nasdaq regarding the timing of its annual meeting of shareholders. Nasdaq noted that the Company has not yet held an annual meeting of shareholders "
                    "within twelve months of the end of its fiscal year, as required under Listing Rules 5620(a) and 5810(c)(2)(G). Nasdaq granted the Company an extension until March 12, 2026 to regain compliance.")
    assert short(got(late_meeting)) == "board" and notice(late_meeting, "board", False).startswith("Nasdaq noted that the Company has not yet held")
    # a class of preferred shares named after the common stock, and a trust's units
    form25 = lambda x: removes_shares(f"<descriptionClassSecurity>{x}</descriptionClassSecurity>")
    assert form25("Common Stock, 13.00% Series A Cumulative Redeemable Preferred Stock") and form25("Units of Beneficial Interest") and not form25("13.00% Series A Cumulative Redeemable Preferred Stock")

    # a long report is read in pieces: one that begins after the "if" of a sentence takes nothing from it
    for n in range(230, 300, 3):
        report = ("x y. " * 20000 + "If the closing bid price stays above $1.00 before March 24, 2026, Nasdaq will provide written notification that the Company has achieved compliance with the Minimum Bid Requirement. "
                  + "x y. " * n + "On May 14, 2026, Nasdaq confirmed that the Company has regained compliance with the stockholders' equity requirement. " + "x y. " * 20000)
        assert [(d, k) for d, k, _ in cures_in(report)] == [("2026-05-14", "size")], n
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
    over = ("As previously disclosed in a Current Report on Form 8-K filed on November 8, 2022, EF Hutton notified the Company on November 2, 2022 that it was in default on a promissory note in the total amount of $2,166,250. On March 10, 2023, the parties agreed to resolve the balance due for $550,000. "
            "On March 13, 2023, SHF was provided with a fully executed Satisfaction and Release of Promissory Note. As such, the Note is fully satisfied and SHF has no further obligations under the Note.")
    assert debt(over) == "own" and debt(over.replace("As previously disclosed in a Current Report on Form 8-K filed on November 8, 2022, ", "")) == "default", "an old default told again with its end; one told here for the first time"
    assert debt("Pursuant to the Loan Agreement, upon the completion of the sale of the Facility described in Item 2.01 above all amounts owed by us under the Loan Agreement accelerated. The outstanding balance of the loan was repaid by us on April 26, 2023.") == "own"
    took_back = "By letter dated August 6, 2025, GNCU notified New Rise Reno of additional events of default and the acceleration of the full unpaid balances of the GNCU Loan. On August 27, 2025, the Company received a notice from GNCU withdrawing the August 6, 2025 notice of acceleration."
    assert quote("default", took_back, filed="2025-08-29").startswith("By letter dated August 6, 2025, GNCU notified")
    waited = "On December 13, 2022, the parties entered into a letter agreement pursuant to which Jefferson agreed to forbear from entering an Event of Default under the terms of the Jefferson Note until December 29, 2022. The Jefferson Note was not paid on December 29, 2022. Accordingly, a charge was added to the principal amount."
    assert quote("default", waited, filed="2023-08-30") == "The Jefferson Note was not paid on December 29, 2022."
    assert quote("default", "In February 2023, the Company determined that as of December 31, 2022, we did not meet the required Post-Distribution Basic Fixed Charge Coverage Ratio contained in each of our six loans. While we believe we may regain compliance, continued non-compliance with the covenant "
                 "grants the lender the right to exercise certain remedies under the loans, including the right to accelerate the indebtedness.", filed="2023-03-01").startswith("In February 2023, the Company determined")
    assert quote("default", "*The date of this Report is indicated to be February 22, 2023, provided, however, the breach of lender covenant disclosed hereunder may be deemed to have occurred on or about December 31, 2022. "
                 "On February 23, 2023, we received from the lender a written waiver of the breach of the Fixed Charge Covenant.", filed="2023-03-01").startswith("On February 23, 2023, we received")
    said = lambda kind, item, x, day="": (item_says(kind, "Item " + item + " " + TITLED[item] + " " + x + " Item 9.01 Financial Statements and Exhibits.", item, day) or {}).get("q")
    TITLED = {"4.01": "Changes in Registrant's Certifying Accountant.", "2.05": "Costs Associated with Exit or Disposal Activities.", "2.06": "Material Impairments.", "4.02": "Non-Reliance on Previously Issued Financial Statements."}
    assert said("auditor", "4.01", "On August 15, 2023, the audit committee of the Company received notice from Plante & Moran, PLLC, the Company's independent registered public accounting firm, regarding Plante Moran's decision to not stand for re-election. "
                "The Audit Committee intends to conduct a competitive selection process to determine the Company's independent registered public accounting firm for the fiscal year ending February 28, 2024.").startswith("On August 15, 2023")
    assert said("auditor", "4.01", "On November 29, 2023, we informed Audit Alliance LLP of the determination to release AA as our independent accountants, effective immediately. This decision was approved and ratified by our board of directors on November 30, 2023.").startswith("On November 29, 2023")
    assert said("auditor", "4.01", "The Audit Committee of the Company recently conducted a competitive selection process to determine the Company's independent registered public accounting firm for the fiscal year ending December 31, 2025. "
                "As a result of this process, the Committee approved the engagement of Cherry Bekaert LLP as the independent registered public accounting firm for the Company.").startswith("As a result of this process")
    assert said("auditor", "4.01", "On December 10, 2025, the Company engaged KNAV CPA LLP as its independent public accounting firm. As a result, there was no resignation, dismissal or refusal to stand for re-appointment of an accounting firm.") is None
    assert said("impairment", "2.06", "The management of the Company is conducting an impairment review under applicable accounting rules to determine whether, and to what extent, this change creates any impairment.") is None
    assert said("restructuring", "2.05", "As announced in the Press Release, on January 18, 2025, Fortune Brands Innovations, Inc. decided to consolidate its U.S. regional offices into one campus headquarters in Deerfield, Illinois. "
                "At this time, the Company is unable in good faith to make a determination of an estimate required by Item 2.05 with respect to such consolidation activities.", "2025-01-22").startswith("As announced in the Press Release")
    assert said("restructuring", "2.05", "On February 14, 2023, Ecolab announced that it has expanded its previously announced Europe cost savings program to also focus on other regions. Ecolab expects that these restructuring actions will be completed by the end of 2024. "
                "Program actions include headcount reductions from terminations, not filling certain open positions and facility closures.", "2023-02-14").startswith(("On February 14, 2023", "Program actions"))
    assert said("auditor", "4.01", "The Audit Committee of the Company recently conducted a competitive selection process to determine the Company's independent registered public accounting firm. As a result of this process, on July 12, 2023, the Committee approved the appointment of "
                "Rosenberg Rich Baker Berman P.A. (\"RRBB\") as the Company's independent registered public accounting firm for 2023, replacing Mayer Hoffman McCann P.C. During the two most recent fiscal years the Company did not consult with RRBB regarding any of the matters.").endswith("McCann P.C.")
    assert said("restructuring", "2.05", "As a component of the plan, on February 5, 2024, the Company announced a two-year restructuring program. The Company has since disclosed information about specific initiatives approved under the restructuring program, including in the latest Form 8-K/A filed on December 20, 2024. "
                "After reviewing additional potential initiatives and the progress of previously approved initiatives, on February 3, 2025, the Company committed to the expansion of the PRGP, including an expansion of the restructuring program.", "2025-02-04").startswith("After reviewing")
    assert said("nonreliance", "4.02", "On February 4, 2025, the management and the Board of Directors of the Company concluded that the Company's previously issued financial statements for 2023, Management's Report on Internal Control over Financial Reporting, and the related report should no longer be relied upon due to a material weakness and a material misclassification. "
                "Also, the Board concluded that the unaudited statements included in the quarterly reports should no longer be relied upon.", "2025-02-06").startswith("On February 4, 2025")
    weak = ("After further review, the Company's management concluded that the interim financial statements for the quarter ended September 30, 2022 should no longer be relied upon. As a result of the error, management has determined that a material weakness existed in the Company's internal control over financial reporting.")
    assert quote("nonreliance", weak).endswith("should no longer be relied upon.")
    assert quote("bankruptcy", "On July 23, 2023, the Debtors named in Exhibit 99.1 filed voluntary petitions for relief under chapter 11 of Title 11 of the United States Code. The Company will continue to operate its business as a debtor in possession under the jurisdiction of the Bankruptcy Court.").startswith("On July 23, 2023, the Debtors")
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
    assert quote("listing", both).startswith("On June 17") and quote("listing", both, (lambda x: reason(x) == "float",)).startswith("On September 2") and quote("listing", both, (lambda x: False,)).startswith("On June 17")
    # the new notice, not the earlier one that the same filing retells
    again = "As previously reported, on July 1, 2025, the Company received a letter from Nasdaq notifying the Company that its bid price was below $1.00 and that it was not in compliance with Rule 5550(a)(2). On December 30, 2025, the Company received written notification from Nasdaq granting a 180-day extension to regain compliance with the Bid Price Rule."
    assert notice(again, "price", False).startswith("On December 30, 2025") and notice(price, "price", False).startswith("On July 21, 2026, GoPro")
    # what the quotes of 2023 and 2026 taught, each from a real filing: (kind, text, how the right sentence starts)
    for kind, text, start in (
            ("bankruptcy", 'As previously disclosed, on March 4, 2026, Cumulus Media Inc. filed voluntary petitions under chapter 11 of title 11 of the United States Code. On April 15, 2026, the Bankruptcy Court entered an order confirming the Plan (the "Confirmation Order").', "On April 15"),
            ("bankruptcy", 'On February 20, 2023, Starry Group Holdings, Inc. and those subsidiaries of the Company listed on Exhibit 99.1 (the "Debtors") commenced voluntary chapter 11 proceedings. The Debtors have requested that the chapter 11 proceedings be jointly administered.', "On February 20"),
            ("bankruptcy", 'On December 13, 2023, Cupola Infrastructure Income Fund filed a complaint requesting the District Court to appoint a receiver over Lightning eMotors, Inc. Upon appointment of the Receiver, the Receiver will exercise the powers of the directors.', "On December 13"),
            ("cyber", "As previously reported, on August 28, 2026, Park Dental Partners, Inc. identified unauthorized access to its computer network. The Company engaged external cybersecurity experts and notified law enforcement.", "As previously reported"),
            ("impairment", "Goodwill is tested for impairment once a year, which may result in a charge. On May 10, 2023, the Company determined that it will record a $1.5 billion impairment charge in the third quarter.", "On May 10"),
            ("auditor", 'On June 8, 2026, our Auditor sent a letter (the " Letter ¶ "), in which the Auditor stated it was resigning as our independent registered public accounting firm.', 'On June 8, 2026, our Auditor sent a letter (the "Letter"), in which'),
            ("leave", "On March 10, 2022, ProShare Capital Management LLC notified the NYSE Arca of its decision to voluntarily close, de-list and liquidate ProShares Short Euro and to withdraw the shares from registration.", "On March 10")):
        assert (quote(kind, text) or "").startswith(start), (kind, start, quote(kind, text))
    # an item number typed by mistake, and an item that only points to another one
    says = lambda kind, item, text: item_says(kind, clean("".join(f"<p>{x}</p>" for x in text.split("|"))), item)
    head = "Item 4.01 Changes in Registrant's Certifying Accountant|"
    assert says("auditor", "4.01", head + "Effective July 4, 2026, Greenland Mines, Ltd. terminated its At-the-Market Sales Agreement with A.G.P./Alliance Global Partners. No shares remain available for sale.") is None
    assert says("auditor", "4.01", head + "On June 8, 2026, the Audit Committee dismissed Marcum LLP as the Company's independent registered public accounting firm.")["q"].startswith("On June 8")
    assert says("auditor", "4.01", head + "On April 24, 2023, Kandi Technologies Group, Inc. elected not to continue the engagement of Kreit & Chiu CPA LLP (\"K&C\") serving as the Company's independent registered public accounting firm. The termination of the engagement of K&C was approved by the Company's audit committee.")["q"].startswith("On April 24")
    points = "Item 2.05 Costs Associated with Exit or Disposal Activities|{}|Item 2.06 Material Impairments|The disclosure under Item 2.05 is incorporated by reference into this Item 2.06.|" + "This report contains forward-looking statements. " * 20
    assert says("impairment", "2.06", points.format("On January 5, 2026, the Company decided to idle its plant. The Company expects to record a non-cash impairment charge of $12 million."))["q"].startswith("The Company expects to record")
    assert says("impairment", "2.06", points.format("On January 8, 2026, HNI Corporation announced a plan to streamline its workplace furnishings business.")) is None
    cut = quote("listing", price.replace("for thirty (30) consecutive business days.", "for thirty (30) consecutive business days, " + "and so on, " * 40 + "."))
    assert cut.endswith(" …") and len(cut) <= LIMIT + 2 and quote("cyber", "Nothing here.") is None
    # what the rules got wrong before the second test, in the words of the filings, each reading checked by eye
    for p in json.loads(PASSAGES.read_text(encoding="utf-8")):
        assert reads(p) == p["reads"], (p["acc"], p["item"], p["reads"], reads(p))
    print("company text selftest passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    else:
        sys.exit(__doc__)
