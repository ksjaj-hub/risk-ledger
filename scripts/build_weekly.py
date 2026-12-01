#!/usr/bin/env python3
"""Builds one weekly note from weekly/N.json into docs/weekly/N.html (English first, with a language switch)
and docs/weekly/N.ko.html (Korean). Usage: python3 scripts/build_weekly.py 1
(--snapshot and --checks print the snapshot blocks for a new issue; --email N writes the email edition.)
The JSON holds the wording and a snapshot of the numbers on the day of writing, so a note does not drift
when the record moves on. Section order is fixed here; see weekly/README.md. Reading aid, not part of the record."""
import html, json, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://ksjaj-hub.github.io/risk-ledger/"
STATES = {"en": ["Calm", "Guarded", "Watch", "Elevated", "Stress"], "ko": ["평온", "관심", "주의", "경계", "위기"]}
# Rule v4 (rules/v4.md, from 2026-12-01): three states from the OFR Financial Stress Index rank. Issues No. 1 and No. 2
# carry rule v3 snapshots and are built as published; a snapshot with "rule": "v4" uses these instead.
STATES4 = {"en": ["Calm", "Watch", "Elevated"], "ko": ["평온", "주의", "경계"]}
jr = lambda v: math.floor(v + 0.5)  # JavaScript's Math.round, as the home page rounds (Python's round(18.5) is 18)
KO_ED = lambda w: w + ("이었던" if (ord(w[-1]) - 0xAC00) % 28 else "였던")  # 주의였던, 평온이었던
COMP = {"en": {"equity_volatility": "Equity volatility", "credit_stress": "Credit stress", "financial_conditions": "Financial conditions",
               "equity_drawdown": "Equity drawdown", "yield_curve": "Yield curve"},
        "ko": {"equity_volatility": "주식 변동성", "credit_stress": "신용 불안", "financial_conditions": "금융 여건",
               "equity_drawdown": "주가 낙폭", "yield_curve": "금리 곡선"}}
MONTHS = "January February March April May June July August September October November December".split()
T = {"en": dict(lbl=lambda n, d: f"AFMX Weekly · No. {n} · {d}", of="out of 100",
                since=lambda d, m, s: f"Since {d} · in the past {s} typically lasted {m} trading days",
                h_score=lambda a, b: f"What a score of {a} to {b} has meant", mix=["Within 5%", "Down 5 to 10%", "Down 10 to 20%", "Down more than 20%"],
                under1="under 1%", more="Read more", less="Show less", cells=lambda n: f"{n} of 3 cells",
                h_cards="Event cards", counts=["Open", "Worse", "Eased", "Resolved"],
                met=lambda m, n: f"Resolution measures met: {m} of {n}.",
                shows=lambda k, n, names: f"Prices show the risk on {k} of the {n} cards checked" + (f": {names}." if names else "."),
                h_counter="The case against one of our cards", h_relief="Good news that left the risk in place",
                h_new="New facts this week", src="Sources", h_sectors="Sectors", strained="Strained", quiet="Quiet", normal="Normal",
                changed="Changed this week", all_sectors="All sector steps", h_dates="Dates ahead", sample="Sample briefing",
                h_about="What this is and is not", all_cards="See all 12 cards", cta="Get the next one by email", ko_note="",
                of4=lambda r, d: f"OFR rank: financial stress higher than on {r}% of days since 2000 (data of {d})",
                not_warn="That is no more than on an average day, so this state is not a warning by itself.",
                but_recent=lambda r, a: f"Since 2020, though, it was a little more often ({r}% against {a}%).",
                h_state=lambda w: f"What {w} days have meant",
                pf=lambda w, y: f"{w} days since {y}", pf_any=lambda y: f"Any day since {y}",
                pf_unit="Share of days followed by a fall of more than 10% within three months.",
                pf_line=lambda w, n, a, y: f"Past frequency, not a forecast: {n}% of {w} days since {y} were followed by a fall of more than 10% within three months (any day: {a}%).",
                ofr=lambda d, r: f"OFR Financial Stress Index, data of {d}: higher than on {r}% of days since 2000."),
     "ko": dict(lbl=lambda n, d: f"AFMX 주간 글 · {n}호 · {d}", of="100점 중",
                since=lambda d, m, s: f"{d}부터 · 과거 {s}는 보통 {m}거래일",
                h_score=lambda a, b: f"{a}~{b}점 뒤에 과거에 있었던 일", mix=["5% 안쪽", "5~10% 조정", "10~20% 하락", "20% 넘게 하락"],
                under1="1% 미만", more="더 보기", less="접기", cells=lambda n: f"3칸 중 {n}칸",
                h_cards="사건 카드", counts=["열림", "악화", "완화", "해소"],
                met=lambda m, n: f"해소 기준 {n}개 중 {m}개 충족.",
                shows=lambda k, n, names: f"가격과 대조한 카드 {n}장 중 {k}장은 가격에 리스크가 보입니다" + (f": {names}." if names else "."),
                h_counter="저희 카드 하나에 대한 반론", h_relief="호재 뒤에 남은 것",
                h_new="이번 주 새로 확인한 사실", src="출처", h_sectors="섹터", strained="긴장", quiet="잠잠", normal="평소",
                changed="이번 주 바뀜", all_sectors="섹터 단계 전체", h_dates="다가오는 날짜", sample="브리핑 견본",
                h_about="이 글이 하는 것과 하지 않는 것", all_cards="카드 12건 모두 보기", cta="다음 글을 이메일로 받기",
                ko_note="영어 원문을 옮긴 것입니다.",
                of4=lambda r, d: f"OFR 순위: 금융 스트레스가 2000년 이후 날의 {r}%보다 높음({d} 자료)",
                not_warn="아무 날보다 많지 않아, 이 상태만으로는 경고가 아닙니다.",
                but_recent=lambda r, a: f"다만 2020년 이후로는 조금 많았습니다({r}% 대 {a}%).",
                h_state=lambda w: f"{KO_ED(w)} 날 뒤에 과거에 있었던 일",
                pf=lambda w, y: f"{y}년 이후 {KO_ED(w)} 날", pf_any=lambda y: f"{y}년 이후 아무 날",
                pf_unit="석 달 안에 10% 넘게 하락한 날의 비율입니다.",
                pf_line=lambda w, n, a, y: f"예측이 아니라 과거 빈도: {y}년 이후 {KO_ED(w)} 날의 {n}%가 석 달 안에 10% 넘게 하락했습니다(평소 {a}%).",
                ofr=lambda d, r: f"OFR 금융 스트레스 지수, {d} 자료: 2000년 이후 날의 {r}%보다 높음.")}
CSS = """:root{color-scheme:dark;--bg:#07080a;--line:#1c2026;--line2:#2b3139;--fg:#e9ebee;--muted:#8d959e;--link:#86b4ee;--watch:#e2a43a;--sans:"Archivo","Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box}
html,body{background:var(--bg);margin:0}
html[lang="ko"] body{word-break:keep-all;overflow-wrap:anywhere}
body{color:var(--fg);font-family:var(--sans);font-size:16px;line-height:1.65;-webkit-text-size-adjust:100%}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}p a,li a{text-decoration:underline;text-underline-offset:3px}
.wrap{max-width:680px;margin:0 auto;padding:0 16px}
.bar{border-bottom:1px solid var(--line)}
.bar .wrap{display:flex;align-items:center;justify-content:space-between;height:48px}
.brand{display:flex;align-items:center;gap:8px;font-weight:700;font-stretch:118%;letter-spacing:.09em;font-size:13px;color:var(--fg);min-height:44px}
.lang{display:flex;border:1px solid var(--line2)}
.lang button{background:none;border:0;font:inherit;cursor:pointer;padding:0 12px;min-height:44px;font-size:13px;font-weight:600;color:var(--muted)}
.lang button[aria-pressed="true"]{background:var(--fg);color:var(--bg)}
article{padding:28px 0 56px}
.lbl{font-size:13px;letter-spacing:.04em;color:var(--muted)}
.now{margin:14px 0 26px;padding:16px 0;border-top:1px solid var(--line2);border-bottom:1px solid var(--line2)}
.now .st{font-size:30px;line-height:1.1;font-weight:700;font-stretch:108%;color:var(--watch);margin:0}
.now .st span{color:var(--fg);font-weight:600;font-size:22px}.now .st small{color:var(--muted);font-weight:400;font-size:14px}
.steps{display:flex;gap:4px;margin:12px 0 6px}.steps i{flex:1;height:6px;background:var(--line2)}.steps i.on{background:var(--watch)}
.stn{display:flex;gap:4px;font-size:13px;color:var(--muted);margin:0 0 10px}.stn span{flex:1}.stn .on{color:var(--watch);font-weight:600}
.now .since{font-size:14px;color:var(--muted);margin:0}
h1{font-size:32px;line-height:1.18;font-weight:700;font-stretch:108%;letter-spacing:-.01em;margin:0 0 12px;text-wrap:balance}
.lead{font-size:18px;color:var(--muted);margin:0 0 8px}
.note{font-size:13px;color:var(--muted);margin:0 0 6px}
h2{font-size:20px;line-height:1.3;font-weight:700;margin:38px 0 12px;padding-top:20px;border-top:1px solid var(--line)}
h3{font-size:13px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted);font-weight:600;margin:22px 0 2px}
p{margin:0 0 14px}b{font-weight:600}
ul{margin:0;padding:0;list-style:none}
li{padding:12px 0;border-bottom:1px solid var(--line)}li:last-child{border-bottom:0}
li p{margin:0}li .h{font-weight:600}
.mixbar{display:flex;height:14px;gap:2px;margin:4px 0 10px}.mixbar i{display:block;min-width:3px}
.m0{background:#59626d}.m1{background:#a8905a}.m2{background:#e2a43a}.m3{background:#e5604d}
.mix li{display:flex;align-items:center;gap:10px;padding:7px 0;border:0}.mix li i{width:10px;height:10px;flex:none}.mix li span{flex:1}.mix li b{font-variant-numeric:tabular-nums}
.counts{display:flex;border:1px solid var(--line2);margin:0 0 6px}.counts div{flex:1;padding:10px 0;text-align:center;border-left:1px solid var(--line2);font-size:13px;color:var(--muted)}.counts div:first-child{border-left:0}.counts b{display:block;font-size:22px;line-height:1.2;color:var(--fg);font-variant-numeric:tabular-nums}
details{margin:6px 0 0}
summary{list-style:none;cursor:pointer;color:var(--link);font-size:14px;min-height:44px;display:inline-flex;align-items:center;gap:6px}
summary::-webkit-details-marker{display:none}
summary::after{content:"";width:7px;height:7px;border-right:1.5px solid;border-bottom:1.5px solid;transform:translateY(-2px) rotate(45deg)}
details[open]>summary::after{transform:translateY(2px) rotate(-135deg)}
summary .l,details[open]>summary .m{display:none}details[open]>summary .l{display:inline}
details .in{color:#c3c8ce;font-size:15px;padding:0 0 4px}details .in p{margin:0 0 10px}
.srcs{font-size:13px;color:var(--muted)}.srcs a{display:inline-block;padding:4px 0}
.cells{display:inline-flex;gap:3px;vertical-align:middle;margin-right:8px}.cells i{width:16px;height:8px;background:var(--line2)}.cells i.on{background:var(--fg)}
.comp li{display:flex;justify-content:space-between;gap:10px;padding:8px 0;font-size:15px}.comp li span:last-child{color:var(--muted);white-space:nowrap}
.sec{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)}.sec:last-of-type{border-bottom:0}
.sec .k{flex:none;width:76px;font-weight:600}.sec .k.hi{color:var(--watch)}.sec .k small{display:block;font-weight:400;color:var(--muted);font-size:13px}
.tag{display:inline-block;font-size:13px;color:var(--bg);background:var(--watch);font-weight:600;padding:1px 8px;margin-bottom:10px}
.dt{display:flex;gap:14px}.dt .d{flex:none;width:112px;font-size:14px;color:var(--muted)}.dt .d b{display:block;color:var(--fg);font-size:15px}
.dt .b{flex:1;min-width:0}
.cta{margin-top:32px}
.btn{display:inline-block;background:var(--fg);color:var(--bg);font-weight:600;font-size:15px;padding:12px 18px;min-height:44px}
.btn:hover{background:#fff;text-decoration:none}
[data-l]{display:none}
html[lang="en"] [data-l="en"],html[lang="ko"] [data-l="ko"]{display:block}
@media(max-width:600px){h1{font-size:26px}.dt .d{width:96px}}"""
# rule v4 issues only, so that No. 1 and No. 2 rebuild byte for byte as published
CSS4 = """
.pf li{display:flex;align-items:center;gap:10px;padding:7px 0;border:0;font-size:15px}.pf li span{flex:1;min-width:0}.pf li b{flex:none;width:3.2em;text-align:right;font-variant-numeric:tabular-nums}
.pf .bar{flex:none;width:28%;height:8px;background:var(--line2)}.pf .bar i{display:block;height:8px;background:#59626d}.pf .bar i.on{background:var(--watch)}.pf li:nth-child(3){margin-top:10px}"""
E = html.escape


def fmt(date, lang):
    y, m, d = (int(x) for x in date.split("-"))
    return f"{MONTHS[m-1]} {d}, {y}" if lang == "en" else f"{y}.{m}.{d}"


def fold(t, paras, srcs=()):
    if not paras and not srcs:
        return ""
    body = "".join(f"<p>{E(x)}</p>" for x in paras)
    if srcs:
        body += f'<p class="srcs">{t["src"]}: ' + " · ".join(f'<a href="{E(u)}">{E(n)}</a>' for n, u in srcs) + "</p>"
    return f'<details><summary><span class="m">{t["more"]}</span><span class="l">{t["less"]}</span></summary><div class="in">{body}</div></details>'


def section1_v3(I, lang):
    """Rule v3: the four outcome groups for the current ten-point score band, and the five measures in cells out of 3."""
    t, c, s = T[lang], I[lang], I["snapshot"]
    band = s["band"]
    pct = lambda v: t["under1"] if v < 1 else f"{v:g}%"
    o = [f'<h2>{t["h_score"](band["from"], band["to"])}</h2><p>{E(c["score_p"])}</p>']
    o.append('<div class="mixbar" aria-hidden="true">' + "".join(f'<i class="m{i}" style="flex:{max(v, .5)}"></i>' for i, v in enumerate(band["mix"])) + "</div>")
    o.append('<ul class="mix">' + "".join(f'<li><i class="m{i}"></i><span>{t["mix"][i]}</span><b>{pct(v)}</b></li>' for i, v in enumerate(band["mix"])) + "</ul>")
    o.append(f'<p class="note">{E(c["score_note"])}</p>')
    comp = '<ul class="comp">' + "".join(
        f'<li><span>{COMP[lang][k]}</span><span><span class="cells" aria-hidden="true">' + "".join(f'<i{" class=on" if j < n else ""}></i>' for j in range(3)) + f'</span>{t["cells"](n)}</span></li>'
        for k, n in s["components"]) + "</ul>"
    o.append(fold(t, [c["score_more"]]).replace("</div></details>", comp + "</div></details>"))
    return "\n".join(o)


# Rule v3 wording that must not reach a rule v4 note (the 0 to 100 score, its bands and its cells)
V3_WORDS = ("cell", "out of 100", "score has been", "score of", "between 30", "칸", "100점", "점수가", "점이던")


def check_v4_text(I):
    """A v4 note copied from a v3 one would build without error and keep "five of 15 cells gives 33" beside the rank.
    Stop the build instead."""
    bad = [(lang, k, w) for lang in ("en", "ko") for k in ("score_p", "score_note", "score_more")
           for w in V3_WORDS if w in I[lang].get(k, "").lower()]
    if bad:
        raise SystemExit("rule v4 note still has rule v3 wording: " + "; ".join(f"{l}.{k}: {w!r}" for l, k, w in bad)
                         + ". Under rule v4 the number is the OFR rank: write 'OFR rank' / 'OFR 순위', not 'score' / '점수', and no cells or bands.")


def not_warning(s):
    """True when days in the current state fell no more often than any day: then the note says so in plain words."""
    return s["past"]["share"] <= s["past"]["any"]


def warn_line(t, s):
    """The "not a warning" sentence, with the since-2020 exception when the recent share is above the recent any-day share,
    so the line does not contradict the rows under it. Empty when the state's share is above any day's."""
    if not not_warning(s):
        return ""
    R = s["past"]["recent"]
    return " " + t["not_warn"] + (" " + t["but_recent"](R["share"], R["any"]) if R["share"] > R["any"] else "")


def section1_v4(I, lang):
    """Rule v4: the share of days in the current state that were followed by a fall of more than 10% within three
    months, beside the share for any day, over the full test period and since 2020 (snapshot.past, from --snapshot).
    The same numbers the home page shows; past counts only."""
    t, c, s = T[lang], I[lang], I["snapshot"]
    w, P = STATES4[lang][s["state_index"]], s["past"]
    top = max(P["share"], P["any"], P["recent"]["share"], P["recent"]["any"], 1)
    row = lambda label, v, on: (f'<li><span>{label}</span><span class="bar" aria-hidden="true"><i{" class=on" if on else ""} '
                                f'style="width:{round(100 * v / top)}%"></i></span><b>{v}%</b></li>')
    o = [f'<h2>{t["h_state"](w)}</h2><p>{E(c["score_p"])}</p><ul class="pf">',
         row(t["pf"](w, P["first_year"]), P["share"], True), row(t["pf_any"](P["first_year"]), P["any"], False),
         row(t["pf"](w, P["recent"]["first_year"]), P["recent"]["share"], True), row(t["pf_any"](P["recent"]["first_year"]), P["recent"]["any"], False),
         f'</ul><p class="note">{t["pf_unit"]}{warn_line(t, s)} {E(c["score_note"])}</p>']
    o.append(fold(t, [t["ofr"](fmt(s["ofr_date"], lang), s["score"]), c["score_more"]]))
    return "\n".join(o)


def article(I, lang, names):
    t, c, s = T[lang], I[lang], I["snapshot"]
    v4 = s.get("rule") == "v4"
    st = (STATES4 if v4 else STATES)[lang]
    o = [f'<article lang="{lang}" data-l="{lang}">', f'<div class="lbl">{t["lbl"](I["n"], fmt(I["date"], lang))}</div>']
    if v4:  # the number is the OFR rank, not an AFMX score; say so on the same screen, as the home gauge does
        o.append('<div class="now"><p class="st">%s <span>· %d</span></p><p class="since">%s</p>' % (st[s["state_index"]], s["score"], t["of4"](s["score"], fmt(s["ofr_date"], lang))))
    else:
        o.append('<div class="now"><p class="st">%s <span>· %d</span> <small>%s</small></p>' % (st[s["state_index"]], s["score"], t["of"]))
    o.append('<div class="steps" aria-hidden="true">' + "".join(f'<i{" class=on" if i == s["state_index"] else ""}></i>' for i in range(len(st))) + "</div>")
    o.append('<div class="stn" aria-hidden="true">' + "".join(f'<span{" class=on" if i == s["state_index"] else ""}>{x}</span>' for i, x in enumerate(st)) + "</div>")
    o.append(f'<p class="since">{t["since"](fmt(s["since"], lang), s["typical_days"], st[s["state_index"]])}</p></div>')
    o.append(f'<h1>{E(c["title"])}</h1><p class="lead">{E(c["lead"])}</p>')
    if t["ko_note"]:
        o.append(f'<p class="note">{t["ko_note"]}</p>')
    if c.get("revised"):
        o.append(f'<p class="note">{E(c["revised"])}</p>')
    # 1. what the score (v3) or the state (v4) has meant
    o.append(section1_v4(I, lang) if v4 else section1_v3(I, lang))
    # 2. event cards
    o.append(f'<h2>{t["h_cards"]}</h2><div class="counts">' + "".join(f'<div><b>{s["cards"][k]}</b>{t["counts"][i]}</div>' for i, k in enumerate(["open", "worse", "eased", "resolved"])) + "</div>")
    ck = s.get("checks")  # from No. 2 on: the cards' numeric count and price check, see weekly/README.md
    ckp = f'<p>{t["met"](ck["met"], ck["measures"])} {E(t["shows"](len(ck["shows"]), ck["checked"], ", ".join(x[lang] for x in ck["shows"])))}</p>' if ck else ""
    o.append(f'<p class="note">{E(c["cards_p"])}</p>{ckp}<h3>{t["h_relief"]}</h3><ul>')
    for r in c["relief"]:
        o.append(f'<li><p class="h">{E(r["h"])}</p><p>{E(r["p"])}</p>{fold(t, r["more"], r["src"])}</li>')
    if c.get("counter"):  # one counter view of the week, quoted from a card
        o.append(f'</ul><h3>{t["h_counter"]}</h3><ul><li><p class="h">{E(c["counter"]["h"])}</p><p>{E(c["counter"]["p"])}</p></li>')
    o.append(f'</ul><h3>{t["h_new"]}</h3><ul>')
    for r in c["new"]:
        o.append(f'<li><p><b>{E(r["h"])}</b> {E(r["p"])} <a href="{E(r["src"][1])}">{E(r["src"][0])}</a></p></li>')
    home = "../" + ("?lang=ko" if lang == "ko" else "")
    o.append(f'</ul><p><a href="{home}#risks">{t["all_cards"]}</a></p>')
    # 3. sectors
    sec, nm = s["sectors"], lambda ks: ", ".join(names[k][lang] for k in ks)
    o.append(f'<h2>{t["h_sectors"]}</h2><p>{E(c["sectors_p"])}</p>')
    if sec["changed"]:
        o.append("<ul>" + "".join(f'<li><b>{names[k][lang]}</b> {t[a]} → {t[b]}</li>' for k, a, b in sec["changed"]) + "</ul>")
    o.append(f'<div class="sec"><div class="k hi">{t["strained"]}<small>{len(sec["strained"])}</small></div><div>{nm(sec["strained"])}</div></div>')
    o.append(f'<div class="sec"><div class="k">{t["quiet"]}<small>{len(sec["quiet"])}</small></div><div>{nm(sec["quiet"])}</div></div>')
    o.append(fold(t, [f'{t["normal"]} ({len(sec["normal"])}): {nm(sec["normal"])}', c["sectors_more"]]).replace(
        "</div></details>", f'<p><a href="{home}#sectors">{t["all_sectors"]}</a></p></div></details>'))
    # 4. dates ahead, with the sample briefing
    o.append(f'<h2>{t["h_dates"]}</h2><span class="tag">{t["sample"]}</span><p class="note">{E(c["dates_p"])}</p><ul>')
    for d in c["dates"]:
        o.append(f'<li class="dt"><div class="d"><b>{E(d["d"])}</b>{E(d["t"])}</div><div class="b"><p class="h">{E(d["h"])}</p>{fold(t, d["more"])}</div></li>')
    o.append('</ul><p class="srcs">%s: %s</p>' % (t["src"], " · ".join(f'<a href="{E(u)}">{E(n)}</a>' for n, u in c["dates_src"])))
    # 5. what this is
    o.append(f'<h2>{t["h_about"]}</h2><p>{c["about"]}</p>')
    o.append(f'<p class="cta"><a class="btn" href="{home}#subf">{t["cta"]}</a></p></article>')
    return "\n".join(o)


def page(I, fixed, names):
    if I["snapshot"].get("rule") == "v4":
        check_v4_text(I)
    n, c = I["n"], I[fixed or "en"]
    url = f"{SITE}weekly/{n}{'.ko' if fixed else ''}.html"
    head_title = (f"AFMX 주간 글 {n}호: " if fixed else f"AFMX Weekly No. {n}: ") + c["title"]
    js = 'let lang="ko";' if fixed else 'let lang="en";try{lang=localStorage.getItem("lang")||((navigator.language||"").startsWith("ko")?"ko":"en")}catch(e){if((navigator.language||"").startsWith("ko"))lang="ko"}'
    return f"""<!doctype html>
<html lang="{fixed or 'en'}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(head_title)}</title>
<meta name="description" content="{E(c['desc'])}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{SITE}weekly/{n}.html">
<link rel="alternate" hreflang="ko" href="{SITE}weekly/{n}.ko.html">
<meta property="og:type" content="article">
<meta property="og:site_name" content="AFMX">
<meta property="og:url" content="{url}">{'''
<meta property="og:locale" content="ko_KR">''' if fixed else ''}
<meta property="og:title" content="{E(c['title'])}">
<meta property="og:description" content="{E(c['desc'])}">
<meta property="og:image" content="{SITE}og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..700&family=Noto+Sans+KR:wght@400;500;700&display=swap">
<style>
{CSS}{CSS4 if I["snapshot"].get("rule") == "v4" else ""}
</style>
</head>
<body>
<header class="bar"><div class="wrap">
  <a class="brand" href="../"><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><rect x=".5" y=".5" width="15" height="15" fill="none" stroke="#e9ebee"/><rect x="0" y="9" width="7" height="7" fill="#e9ebee"/></svg>AFMX</a>
  <div class="lang" role="group" aria-label="Language"><button type="button" data-lang="en">EN</button><button type="button" data-lang="ko">한국어</button></div>
</div></header>
<main class="wrap">
{article(I, 'en', names)}
{article(I, 'ko', names)}
</main>
<script>
{js}
function set(){{document.documentElement.lang=lang;document.querySelectorAll("[data-lang]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.lang===lang))}}
document.querySelectorAll("[data-lang]").forEach(b=>b.addEventListener("click",()=>{{lang=b.dataset.lang;try{{localStorage.setItem("lang",lang)}}catch(e){{}}set()}}));
set();
</script>
</body>
</html>
"""


def checks():
    """Prints the snapshot.checks block for a new issue from the current docs/data.json."""
    D = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
    D["ko"] = json.loads((ROOT / "docs" / "ko.json").read_text(encoding="utf-8"))
    live = [e for e in D["events"] if e["status"] != "resolved"]
    met, measures = (sum(e.get("nres", [0, 0])[i] for e in live) for i in (0, 1))  # counted per card by build_site.py
    mk = D["aids"].get("market", {}).get("cards", {})
    checked = [e for e in live if mk.get(e["id"], {}).get("verdict") in ("shows", "does_not_show")]
    print(json.dumps({"checks": {"as_of": D["aids"].get("market", {}).get("as_of"), "measures": measures, "met": met,
                                 "checked": len(checked),
                                 "shows": [{"en": e["title"], "ko": D["ko"][e["id"]]["title"]} for e in checked if mk[e["id"]]["verdict"] == "shows"]}},
                     indent=1, ensure_ascii=False))


def snapshot():
    """Prints the top of snapshot for a new rule v4 issue from the current docs/data.json: state, rank, since, typical
    spell, and the past-frequency shares, rounded the way the home page rounds them, so the note and the home agree."""
    D = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
    L, A = D["latest"], D["aids"]
    if L.get("rule_version") != "v4":
        sys.exit("latest record is not rule v4; write the snapshot by hand as in No. 1 and No. 2")
    R, H = A["state_ranges"], D.get("history") or []
    since = None
    for h in reversed(H):  # same walk as the home page: back while the state and the rule are the same
        if h["state"] != L["state"] or (h.get("rule") and h["rule"] != L["rule_version"]):
            break
        since = h["date"]
    base = lambda B: jr(100 * sum(x["days"] * x["share"] for x in B["states"]) / sum(x["days"] for x in B["states"]))
    pick = lambda B: next(x for x in B["states"] if x["state"] == L["state"])
    yr = lambda d: int(d[:4]) + (d[5:7] == "12")  # a series that starts in late December counts from the next year
    dur = next(x for x in A["state_durations"]["states"] if x["state"] == L["state"])
    fs = L["components"]["financial_stress"]
    print(json.dumps({"rule": "v4", "record": L["_path"], "state": L["state"], "state_index": STATES4["en"].index(L["state"]),
                      "score": L["score"], "ofr_date": fs["observation_date"], "since": since, "typical_days": jr(dur["median"]),
                      "past": {"first_year": yr(R["first"]), "share": jr(100 * pick(R)["share"]), "any": base(R),
                               "recent": {"first_year": yr(R["recent"]["first"]), "share": jr(100 * pick(R["recent"])["share"]), "any": base(R["recent"])}}},
                     indent=1, ensure_ascii=False))


# ---- email edition -------------------------------------------------------------------------------------------
# Mail apps drop <style> blocks, CSS variables, web fonts, scripts and <details>, so the page cannot be mailed as it is.
# The email is a shorter cut of the same JSON: tables, inline styles, system fonts, one language per file, no folds.
# The full note with conditions and sources stays on the page; the email links to it.
ET = {"en": dict(subject=lambda n, t: f"AFMX Weekly No. {n}: {t}", left="Good news that left the risk in place", new="New facts this week",
                 dates="Dates ahead", sectors="Sectors", full="Read the full note", full_p="Conditions, sources and the briefing for each date are on the page.",
                 why="You are getting this because you asked for the AFMX weekly note.",
                 stop="To stop, reply to this email with the word remove, or use the form on the privacy page.",
                 privacy="Privacy", not_advice="AFMX describes risk conditions. Nothing here is advice to buy or sell anything."),
      "ko": dict(subject=lambda n, t: f"AFMX 주간 글 {n}호: {t}", left="호재 뒤에 남은 것", new="이번 주 새로 확인한 사실",
                 dates="다가오는 날짜", sectors="섹터", full="전체 글 읽기", full_p="조건, 출처, 날짜별 브리핑은 페이지에 있습니다.",
                 why="AFMX 주간 글을 신청하셔서 보내 드립니다.",
                 stop="그만 받으시려면 이 메일에 remove 라고 답장하시거나 개인정보 안내 페이지의 삭제 요청 칸을 쓰시면 됩니다.",
                 privacy="개인정보 안내", not_advice="AFMX는 리스크 상태를 설명합니다. 무엇을 사거나 팔라는 조언이 아닙니다.")}
CONTACT = "AFMX.risk@gmail.com"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',sans-serif"


def email(I, lang, names):
    """Returns (subject, html, text) for one language."""
    t, e, c, s = T[lang], ET[lang], I[lang], I["snapshot"]
    v4 = s.get("rule") == "v4"
    n, st = I["n"], (STATES4 if v4 else STATES)[lang][s["state_index"]]
    if v4:
        check_v4_text(I)
    of = t["of4"](s["score"], fmt(s["ofr_date"], lang)) if v4 else t["of"]
    pf = (t["pf_line"](STATES4[lang][s["state_index"]], s["past"]["share"], s["past"]["any"], s["past"]["first_year"])
          + warn_line(t, s)) if v4 else ""
    url = f"{SITE}weekly/{n}{'.ko' if lang == 'ko' else ''}.html"
    home = SITE + ("?lang=ko" if lang == "ko" else "")
    kb = "word-break:keep-all;overflow-wrap:anywhere;" if lang == "ko" else ""
    P = f"{kb}margin:0 0 12px;font:16px/1.6 {FONT};color:#e9ebee"
    H = f"margin:28px 0 10px;padding-top:18px;border-top:1px solid #2b3139;font:700 13px/1.4 {FONT};color:#8d959e;letter-spacing:.04em"
    A = "color:#86b4ee;text-decoration:underline"
    item = lambda h, p, link="": f'<p style="{P}"><b>{E(h)}</b><br>{E(p)}{link}</p>'
    sec = s["sectors"]
    o = [f'<p style="margin:0 0 14px;font:13px/1.4 {FONT};color:#8d959e">{t["lbl"](n, fmt(I["date"], lang))}</p>',
         f'<p style="margin:0 0 4px;font:700 28px/1.15 {FONT};color:#e2a43a">{st} <span style="color:#e9ebee;font-weight:600;font-size:20px">· {s["score"]}</span> <span style="color:#8d959e;font-weight:400;font-size:14px">{"" if v4 else of}</span></p>',
         *([f'<p style="{kb}margin:0 0 4px;font:14px/1.5 {FONT};color:#8d959e">{of}</p>'] if v4 else []),
         f'<p style="margin:0 0 22px;padding-bottom:16px;border-bottom:1px solid #2b3139;font:14px/1.5 {FONT};color:#8d959e">{t["since"](fmt(s["since"], lang), s["typical_days"], st)}{f"<br>{pf}" if v4 else ""}</p>',
         f'<h1 style="{kb}margin:0 0 10px;font:700 24px/1.25 {FONT};color:#e9ebee">{E(c["title"])}</h1>',
         f'<p style="{P}">{E(c["cards_p"])}</p>',
         f'<p style="{H}">{e["left"]}</p>'] + [item(r["h"], r["p"]) for r in c["relief"]]
    o += [f'<p style="{H}">{e["new"]}</p>'] + [item(r["h"], r["p"], f' <a style="{A}" href="{E(r["src"][1])}">{E(r["src"][0])}</a>') for r in c["new"]]
    o += [f'<p style="{H}">{e["sectors"]}</p>', f'<p style="{P}">{E(c["sectors_p"])}<br><b style="color:#e2a43a">{t["strained"]}</b> {", ".join(names[k][lang] for k in sec["strained"])}<br><b>{t["quiet"]}</b> {", ".join(names[k][lang] for k in sec["quiet"])}</p>',
          f'<p style="{H}">{e["dates"]}</p>', '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">']
    for d in c["dates"]:
        o.append(f'<tr><td valign="top" width="112" style="padding:8px 10px 8px 0;border-bottom:1px solid #1c2026;font:14px/1.45 {FONT};color:#8d959e"><b style="color:#e9ebee">{E(d["d"])}</b><br>{E(d["t"])}</td>'
                 f'<td valign="top" style="padding:8px 0;border-bottom:1px solid #1c2026;font:600 16px/1.45 {FONT};color:#e9ebee">{E(d["h"])}</td></tr>')
    o += ["</table>",
          f'<p style="margin:24px 0 10px;font:14px/1.5 {FONT};color:#8d959e">{e["full_p"]}</p>',
          f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td bgcolor="#e9ebee" style="background:#e9ebee"><a href="{url}" style="display:inline-block;padding:13px 20px;font:600 16px/1.2 {FONT};color:#07080a;text-decoration:none">{e["full"]}</a></td></tr></table>',
          f'<p style="margin:30px 0 0;padding-top:16px;border-top:1px solid #2b3139;font:13px/1.6 {FONT};color:#8d959e">{e["not_advice"]}<br>{e["why"]} {e["stop"]}<br>'
          f'<a style="{A}" href="{SITE}privacy.html">{e["privacy"]}</a> · <a style="{A}" href="{home}">AFMX</a> · <a style="{A}" href="mailto:{CONTACT}">{CONTACT}</a></p>']
    subject = e["subject"](n, c["title"])
    html_ = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
             f'<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>{E(subject)}</title></head>'
             f'<body style="margin:0;padding:0;background:#07080a" bgcolor="#07080a"><div style="display:none;max-height:0;overflow:hidden">{E(c["desc"])}</div>'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#07080a" style="background:#07080a"><tr><td align="center" style="padding:24px 16px">'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px"><tr><td align="left">'
             f'<p style="margin:0 0 22px;font:700 13px/1 {FONT};color:#e9ebee;letter-spacing:.09em">AFMX</p>' + "\n".join(o) + "</td></tr></table></td></tr></table></body></html>\n")
    tx = [t["lbl"](n, fmt(I["date"], lang)), f'{st} · {s["score"]}' + (f'\n{of}\n{pf}' if v4 else f' {t["of"]}'), "", c["title"], "", c["cards_p"], "", e["left"].upper()]
    tx += [f'- {r["h"]} {r["p"]}' for r in c["relief"]] + ["", e["new"].upper()] + [f'- {r["h"]} {r["p"]} {r["src"][1]}' for r in c["new"]]
    tx += ["", e["dates"].upper()] + [f'- {d["d"]} {d["t"]}: {d["h"]}'.replace(" :", ":") for d in c["dates"]]
    tx += ["", f'{e["full"]}: {url}', "", e["not_advice"], f'{e["why"]} {e["stop"]}', f'{SITE}privacy.html', CONTACT]
    return subject, html_, "\n".join(tx) + "\n"


def emails(n):
    """Writes weekly/email/N.<lang>.html, .txt and .subject.txt. Not under docs/: these are for sending, not for the site."""
    I = json.loads((ROOT / "weekly" / f"{n}.json").read_text(encoding="utf-8"))
    names = json.loads((ROOT / "aids" / "reading.json").read_text(encoding="utf-8"))["sector_names"]
    out = ROOT / "weekly" / "email"
    out.mkdir(exist_ok=True)
    for lang in ("en", "ko"):
        subject, h, tx = email(I, lang, names)
        (out / f"{n}.{lang}.html").write_text(h, encoding="utf-8")
        (out / f"{n}.{lang}.txt").write_text(subject + "\n\n" + tx, encoding="utf-8")
    print("built email", n)


def selftest():
    """Published issues rebuild byte for byte; the v4 snapshot rounds as the home page does; a v4 issue builds."""
    names = json.loads((ROOT / "aids" / "reading.json").read_text(encoding="utf-8"))["sector_names"]
    for f in sorted((ROOT / "docs" / "weekly").glob("*.html")):
        n, fixed = f.name.split(".")[0], "ko" if f.name.endswith(".ko.html") else None
        I = json.loads((ROOT / "weekly" / f"{n}.json").read_text(encoding="utf-8"))
        assert page(I, fixed, names) == f.read_text(encoding="utf-8"), f"{f.name} no longer rebuilds as published"
    assert (jr(18.5), jr(12.7), jr(14.0), jr(0.5)) == (19, 13, 14, 1)
    assert (KO_ED("주의"), KO_ED("평온"), KO_ED("경계")) == ("주의였던", "평온이었던", "경계였던")
    I = json.loads((ROOT / "weekly" / "2.json").read_text(encoding="utf-8"))
    I["snapshot"] = {**{k: v for k, v in I["snapshot"].items() if k not in ("band", "components")},
                     "rule": "v4", "state": "Watch", "state_index": 1, "score": 51, "ofr_date": "2026-11-26", "since": "2026-12-01",
                     "typical_days": 15, "past": {"first_year": 2004, "share": 13, "any": 14, "recent": {"first_year": 2020, "share": 19, "any": 16}}}
    for f in (lambda: page(I, None, names), lambda: email(I, "ko", names)):  # No. 2's v3 wording left in: the build stops
        try:
            f()
            raise AssertionError("v3 wording in a v4 note was not stopped")
        except SystemExit as x:
            assert "rule v3 wording" in str(x) and "OFR 순위" in str(x) and "en.score_p" in str(x) and "ko.score_more" in str(x), x
    for lang, w in (("en", "Watch"), ("ko", "주의")):
        I[lang].update(score_p=f"{w} past days.", score_note="Past counts, not a forecast." if lang == "en" else "과거에 센 것입니다.",
                       score_more="Rule v4 began on December 1, 2026." if lang == "en" else "규칙 v4는 2026년 12월 1일 시작했습니다.")
    h = page(I, None, names)
    for x in ("higher than on 51% of days since 2000 (data of November 26, 2026)", "51%보다 높음(2026.11.26 자료)",
              "What Watch days have meant", "Watch days since 2004", "<b>19%</b>", "주의였던 날 뒤에", T["en"]["not_warn"], T["ko"]["not_warn"]):
        assert x in h, x
    assert "out of 100" not in h and "100점 중" not in h and h.count('<div class="steps"') == 2 and h.count("<i class=on></i>") >= 2
    for lang in ("en", "ko"):
        _, eh, tx = email(I, lang, names)
        for x in ((T[lang]["not_warn"], "(2026.11.26 자료)" if lang == "ko" else "(data of November 26, 2026)") + (("13% of Watch days since 2004", "(any day: 14%)") if lang == "en" else ())):
            assert x in eh and x in tx, (lang, x)
        assert "out of 100" not in tx and "100점 중" not in tx
    assert T["en"]["but_recent"](19, 16) in h and T["ko"]["but_recent"](19, 16) in h and T["en"]["but_recent"](19, 16) in email(I, "en", names)[2]
    I["snapshot"]["past"] = {**I["snapshot"]["past"], "recent": {"first_year": 2020, "share": 15, "any": 16}}  # recent not above: no "though"
    assert "Since 2020, though" not in page(I, None, names) and T["en"]["not_warn"] in page(I, None, names)
    I["snapshot"]["past"] = {**I["snapshot"]["past"], "share": 57}  # Elevated-like: share above any day, no "not a warning" line
    assert T["en"]["not_warn"] not in page(I, None, names) and T["en"]["not_warn"] not in email(I, "en", names)[2]
    print("build_weekly selftest ok")


def main():
    if sys.argv[1] == "--selftest":
        return selftest()
    if sys.argv[1] == "--checks":
        return checks()
    if sys.argv[1] == "--snapshot":
        return snapshot()
    if sys.argv[1] == "--email":
        return emails(sys.argv[2])
    n = sys.argv[1]
    I = json.loads((ROOT / "weekly" / f"{n}.json").read_text(encoding="utf-8"))
    names = json.loads((ROOT / "aids" / "reading.json").read_text(encoding="utf-8"))["sector_names"]
    (ROOT / "docs" / "weekly" / f"{n}.html").write_text(page(I, None, names), encoding="utf-8")
    (ROOT / "docs" / "weekly" / f"{n}.ko.html").write_text(page(I, "ko", names), encoding="utf-8")
    print("built", n)


if __name__ == "__main__":
    main()
