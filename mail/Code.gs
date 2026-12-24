// AFMX 알림 메일, 30일 시험판. 이 구글 계정이 자기 자신에게만 보냅니다. 다른 주소로 보내는 기능은 없습니다.
// AFMX alert mails, a 30-day trial. It writes to the Google account it runs in and to no other address.
//
// 쓰는 법: 아래 TICKERS를 고치고 저장한 뒤, 위쪽에서 start를 골라 실행합니다. 멈출 때는 stop을 실행합니다.
// 하는 일: 한 시간마다 공개 파일 하나(SITE 아래 e/mail.json)를 읽고, 내 종목에 새 소식이 있으면 하루 한 통까지 보냅니다.
// 못 하는 일: 이 계정의 메일을 읽지 못합니다. 종목 목록은 이 스크립트 안에만 있고 어디로도 보내지 않습니다.
// 글은 저장소에서 만들고 시험합니다: https://github.com/ksjaj-hub/risk-ledger (scripts/mail_build.js, scripts/mail_test.js)

// 지켜볼 미국 종목. 쉼표로 나누어 50개까지. 가지고 계신 종목을 앞에 더하고, 고친 뒤에는 저장하고 start를 다시 실행하세요.
// 지금 적힌 것은 시험용입니다. NVDA부터 XLE까지는 리스크 카드가 있는 큰 종목이고, 나머지는 보고서가 늦어져서 곧 소식이 나올 회사입니다. 사라는 뜻이 아닙니다.
const TICKERS = "NVDA, KHC, SPY, TLT, USO, XLE, DRVN, SPWR, ABX, BZAI, CNTY, DRCT, GDC, HLSQ, HODO, SIDU, AAME, AIEV, BRLS, BRTX, DVLT, FEED, GCTK, IPST, ITP, SCLX, SHPH, PTIV, HFUS, SSGC, MSS, CRMTQ, KPTIQ, BTAIQ";
const LANG = "ko"; // "ko" 또는 "en"

const SITE = "https://ksjaj-hub.github.io/risk-ledger/";
const HOUR = 36e5, DAY = 24 * HOUR;
const FROM = 8, TO = 23; // 한국 시간으로 이 사이에만 보냅니다
const SHOW = 14; // 첫 메일에는 지난 이만큼의 소식을 담습니다
const TRIAL = 30; // 이만큼 지나면 그동안 보낸 것을 모두 적은 보고서 한 통을 보냅니다

const TEXT = {
  ko: {
    sub: (tk, n, h) => n === 1 ? tk + ": " + h : tk + " 새 소식 " + n + "건",
    more: n => " 외 " + n + "종목", card: "리스크 카드", see: "AFMX에서 보기", orig: "(영문 원문)", same: "위와 같은 까닭으로 판단 안 함.",
    foot: d => "자동으로 보내는 메일입니다. 이 구글 계정이 자기 자신에게 보냅니다. 확인한 것은 " + d + "까지 나온 SEC 공시 중 정해 둔 종류와 AFMX 리스크 카드뿐입니다. 경영진 교체, 뉴스, 주가는 보지 않습니다. 투자 조언이 아닙니다. 멈추려면 script.google.com에서 이 프로젝트를 열고 stop을 실행하세요.",
    on: "알림을 켰습니다", watch: l => "지켜보는 종목 " + l.length + "개: " + l.join(", "), miss: l => "찾지 못한 종목: " + l.join(", "),
    abroad: l => "해외 회사라 공시 사건은 못 보고 리스크 카드만 보는 종목: " + l.join(", "), fund: l => "펀드라 리스크 카드만 보는 종목: " + l.join(", "),
    past: (n, d) => n ? "지난 " + d + "일이었다면 받았을 소식 " + n + "건입니다. 다음 메일부터는 새 소식만 갑니다." : "지난 " + d + "일 동안 이 종목들에는 새 소식이 없었습니다. 새 소식이 생기면 메일이 갑니다.",
    again: (n, d) => "목록을 새로 맞췄습니다. " + (n ? "아직 알려 드리지 않은 소식 " + n + "건입니다." : "지난 " + d + "일 소식 중 아직 알려 드리지 않은 것은 없습니다."),
    week: "이번 주 확인", weekp: (n, m, d) => "지난번 확인 메일 뒤로(처음이면 켠 뒤로) 자료를 " + n + "번 확인했고 소식 메일을 " + m + "통 보냈습니다. 자료는 " + d + "까지 나온 공시입니다. 이 메일은 알림이 살아 있는지 보여 드리려고 월요일마다 한 통 갑니다.",
    sick: "알림이 멈춰 있습니다", sickp: d => "새 자료를 받지 못하고 있습니다. 마지막으로 받은 것은 " + d + " 자료입니다. 그 뒤의 소식은 아직 모릅니다. 다시 받으면 밀린 소식을 보냅니다.",
    done: "30일 시험 결과", donep: n => "지난 30일 동안 알린 소식 " + n + "건입니다(first는 켤 때 첫 메일에 담은 것). 이 메일을 AFMX 프로젝트 대화창에 그대로 복사해 주시면 사이트 기록과 하나씩 맞춰 봅니다. 알림은 stop을 실행할 때까지 계속됩니다."
  },
  en: {
    sub: (tk, n, h) => n === 1 ? tk + ": " + h : tk + ": " + n + " new events",
    more: n => " and " + n + " more", card: "Risk card", see: "See it on AFMX", orig: "", same: "Not judged, as above.",
    foot: d => "This mail is sent automatically, by this Google account to itself. It looks at the kinds of SEC filing we follow, through " + d + ", and at the AFMX risk cards. Not at executive changes, news or prices. Not investment advice. To stop it, open this project on script.google.com and run stop.",
    on: "Alerts are on", watch: l => "Watching " + l.length + ": " + l.join(", "), miss: l => "Not found: " + l.join(", "),
    abroad: l => "Foreign filers, only risk cards are looked at: " + l.join(", "), fund: l => "Funds, only risk cards are looked at: " + l.join(", "),
    past: (n, d) => n ? "What you would have had in the last " + d + " days: " + n + ". From the next mail on you get only what is new." : "Nothing new at these tickers in the last " + d + " days. A mail comes when there is.",
    again: (n, d) => "The list is set. " + (n ? "Not told before: " + n + "." : "Of the last " + d + " days there is nothing you have not been told."),
    week: "Weekly check", weekp: (n, m, d) => "Since the last weekly check (or since the start) the data was looked at " + n + " times and " + m + " alert mails were sent. The data holds filings through " + d + ". This mail comes every Monday to show that the alerts are alive.",
    sick: "The alerts are stuck", sickp: d => "No new data is coming in. The last data is of " + d + ", and what happened since is not known here. When the data is back, what was missed is sent.",
    done: "The 30-day trial", donep: n => "The " + n + " events you were told of in the last 30 days (first: in the mail sent when the alerts were turned on). The alerts go on until you run stop."
  }
};

// 켜기: 종목을 확인하고, 첫 메일을 보내고, 한 시간마다 확인하도록 맞춥니다. 종목을 고친 뒤에도 이것을 실행합니다.
function start() {
  LockService.getScriptLock().waitLock(30000); // 한 시간마다 도는 확인과 겹치지 않게 기다립니다
  if (!Session.getEffectiveUser().getEmail()) throw new Error("이 계정의 메일 주소를 읽지 못해서 켜지 않았습니다. 개인 지메일 계정으로 해 주세요.");
  const t = TEXT[LANG], P = PropertiesService.getScriptProperties(), S = P.getProperties(), M = load_("e/mail.json");
  if (!M) throw new Error("사이트 자료를 받지 못했습니다. 잠시 뒤에 start를 다시 실행해 주세요.");
  const want = watched_();
  if (!want.length || want.length > 50) throw new Error("TICKERS에 종목을 1개에서 50개까지 적어 주세요.");
  const X = load_("e/index.json"), N = load_("tabs/named.json");
  if (!X || !N) throw new Error("사이트 자료를 받지 못했습니다. 잠시 뒤에 start를 다시 실행해 주세요.");
  const own = k => X.c[k] || X.c[X.s[k]], far = k => X.f[k] || X.f[X.s[k]], card = k => N.x[k] || N.y[k] || N.z[k];
  const miss = want.filter(k => !own(k) && !far(k) && !card(k)), abroad = want.filter(k => !own(k) && far(k)), fund = want.filter(k => !own(k) && !far(k) && card(k));
  // 이미 알린 소식은 다시 담지 않습니다. 새로 넣은 종목의 14일보다 오래된 소식은 담지 않고 지난 일로 표시만 해 둡니다
  const now = Date.now(), cut = day_(Date.parse(M.asof) - SHOW * DAY), before = S.list ? S.list.split(",") : [];
  const untold = mine_(M).filter(x => !("s:" + x.id in S)), shown = x => x.day > cut || x.tk.some(k => before.includes(k)), items = untold.filter(shown);
  const lines = [t.watch(want)].concat(miss.length ? [t.miss(miss)] : [], abroad.length ? [t.abroad(abroad)] : [], fund.length ? [t.fund(fund)] : [], [before.length ? t.again(items.length, SHOW) : t.past(items.length, SHOW)]);
  send_("AFMX: " + t.on, lines, items, M);
  P.setProperties(Object.assign({ began: S.began || String(now), list: want.join(","), okAt: String(now), read: M.read, week: monday_(now), runs: "0", mails: "0" }, marks_(untold, now, "-"), marks_(items, now, "0")));
  clear_();
  ScriptApp.newTrigger("check").timeBased().everyHours(1).create();
  console.log(lines.join("\n"));
  console.log("켰습니다. 메일함에서 첫 메일을 확인해 주세요.");
}

// 멈추기
function stop() {
  clear_();
  const P = PropertiesService.getScriptProperties();
  ["began", "done"].forEach(k => P.deleteProperty(k)); // 다시 켜면 30일을 처음부터 셉니다. 보낸 표시는 남습니다
  console.log("멈췄습니다. 다시 켜려면 start를 실행하세요.");
}

// 한 시간마다 저절로 실행됩니다. 직접 실행하실 필요는 없습니다.
function check() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try { look_(); } finally { lock.releaseLock(); }
}

function look_() {
  const t = TEXT[LANG], P = PropertiesService.getScriptProperties(), S = P.getProperties(), now = Date.now(), hour = new Date(now + 9 * HOUR).getUTCHours();
  if (!S.began) return;
  const M = load_("e/mail.json"), fine = M && now - Date.parse(M.read) < 4 * DAY;
  if (fine) P.setProperties({ okAt: String(now), read: M.read, runs: String(+S.runs + 1) });
  if (hour < FROM || hour >= TO) return;
  // 자료가 하루 넘게 끊기면 한 번만 알립니다
  if (!fine && now - S.okAt > DAY && !S.sick) once_(P, { sick: "1" }, () => send_("AFMX: " + t.sick, [t.sickp(S.read)], [], null));
  if (fine && S.sick) P.deleteProperty("sick");
  if (!M) return;
  // 새 소식: 아직 보내지 않은 것만, 하루 한 통까지
  const fresh = mine_(M).filter(x => !("s:" + x.id in S));
  if (fresh.length && now - (S.last || 0) > 18 * HOUR) {
    once_(P, Object.assign({ last: String(now), mails: String(+S.mails + 1) }, marks_(fresh, now, "1")), () => send_("AFMX: " + subject_(fresh), [], fresh, M));
    S.mails = String(+S.mails + 1);
  }
  // 월요일마다 살아 있다는 메일 한 통
  if (S.week !== monday_(now) && hour > FROM) once_(P, { week: monday_(now), runs: "0", mails: "0" }, () => send_("AFMX: " + t.week, [t.weekp(+S.runs + 1, +S.mails, M.asof)], [], M));
  // 30일 보고서: 표시해 둔 것이 곧 보낸 것입니다
  if (!S.done && now - S.began > TRIAL * DAY) {
    const all = P.getProperties(), sent = Object.keys(all).filter(k => k.startsWith("s:")).map(k => all[k].split("|").concat(k.slice(2))).filter(v => v[0] >= day_(+S.began) && v[1] !== "-").sort();
    once_(P, { done: "1" }, () => send_("AFMX: " + t.done, [t.donep(sent.length)].concat(sent.map(v => v[0] + " " + (v[1] === "1" ? "" : "first ") + v[2])), [], M));
  }
  Object.keys(S).filter(k => k.startsWith("s:") && now - Date.parse(S[k].split("|")[0]) > 60 * DAY).forEach(k => P.deleteProperty(k));
}

// 보냈다는 표시를 먼저 적고 보냅니다. 보내지 못하면 표시를 되돌려서 다음 시간에 다시 보냅니다.
function once_(P, set, send) {
  const old = P.getProperties();
  P.setProperties(set);
  try { send(); } catch (e) {
    Object.keys(set).forEach(k => k in old ? P.setProperty(k, old[k]) : P.deleteProperty(k));
    throw e;
  }
}
// 표시 하나: 날 | 알림으로 보냄(1), 켤 때의 메일에 담음(0), 담지 않은 지난 일(-)
function marks_(items, now, how) {
  const o = {};
  items.forEach(x => { o["s:" + x.id] = day_(now) + "|" + how; });
  return o;
}
function day_(now) { return new Date(now + 9 * HOUR).toISOString().slice(0, 10); } // 한국 날짜
function monday_(now) { const d = new Date(now + 9 * HOUR); return day_(now - (d.getUTCDay() + 6) % 7 * DAY); }
function clear_() { ScriptApp.getProjectTriggers().forEach(x => ScriptApp.deleteTrigger(x)); }
function watched_() { return Array.from(new Set(TICKERS.toUpperCase().replace(/\./g, "-").split(/[\s,;]+/).filter(Boolean))); }
function mine_(M) { const w = watched_(); return M.ev.concat(M.cards).filter(x => x.tk.some(k => w.includes(k))); }

// 공개 파일 하나를 받습니다. 받지 못하면 null
function load_(file) {
  try {
    const r = UrlFetchApp.fetch(SITE + file + "?h=" + Math.floor(Date.now() / HOUR), { muteHttpExceptions: true });
    return r.getResponseCode() === 200 ? JSON.parse(r.getContentText("UTF-8")) : null;
  } catch (e) { return null; }
}

function names_(x) { const w = watched_(); return x.tk.filter(k => w.includes(k)); }
function subject_(items) {
  const t = TEXT[LANG], tk = Array.from(new Set(items.reduce((l, x) => l.concat(names_(x).slice(0, 1)), [])));
  return t.sub(tk.slice(0, 3).join(", ") + (tk.length > 3 ? t.more(tk.length - 3) : ""), items.length, items[0][LANG].h);
}

// 받는 사람은 언제나 이 스크립트를 돌리는 계정 자신입니다.
function send_(subject, lines, items, M) {
  const t = TEXT[LANG], text = [], html = [], said = {}, esc = s => String(s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
  const p = (s, css) => '<p style="margin:0 0 8px;' + (css || "") + '">' + s + "</p>", a = (u, s) => /^https:\/\//.test(u) ? '<a href="' + esc(u) + '">' + esc(s) + "</a>" : esc(s);
  lines.forEach(s => { text.push(s); html.push(p(esc(s))); });
  if (lines.length) text.push("");
  items.forEach(x => {
    const v = x[LANG], head = names_(x).slice(0, 5).join(", ") + " · " + (x.n || t.card), link = x.card ? x.v : x.u;
    text.push(head, x.day + "  " + v.h); html.push('<div style="border-top:1px solid #ccc;padding:12px 0 4px">' + p(esc(head), "color:#555") + p("<b>" + esc(v.h) + '</b> · <span style="white-space:nowrap">' + esc(x.day) + "</span>"));
    v.l.forEach(l => {
      const s = /\.\d\d@.*n$/.test(x.id) && said[l] ? t.same : l; // 판단하지 않은 공시(3.01, 4.02, 2.04)의 설명은 한 통에 한 번만
      said[l] = true;
      text.push(s); html.push(p(esc(s)));
    });
    if (x.q) { text.push('"' + x.q + '" ' + t.orig); html.push(p(esc('"' + x.q + '" ' + t.orig), "color:#555;border-left:3px solid #ccc;padding-left:10px")); }
    if (link) { text.push(v.s + ": " + link); html.push(p(a(link, v.s))); }
    if (x.card) { text.push(t.see + ": " + x.u); html.push(p(a(x.u, t.see))); }
    text.push(""); html.push("</div>");
  });
  if (M) { text.push(t.foot(M.asof), SITE); html.push(p(esc(t.foot(M.asof)) + " " + a(SITE, "AFMX"), "border-top:1px solid #ccc;padding-top:12px;font-size:13px;color:#555")); }
  MailApp.sendEmail({ to: Session.getEffectiveUser().getEmail(), name: "AFMX", subject: subject, body: text.join("\n"), htmlBody: '<div style="max-width:560px;font:15px/1.5 sans-serif;color:#111">' + html.join("") + "</div>" });
}
