// Your tickers: the tickers a reader saves. They are kept in this browser only (localStorage "my") and sent nowhere. index.html loads this
// file when some are saved or a ticker is typed, so a first visit does not pay for it. On a later visit the home page starts with what is
// new at them since the visit before: the companies' events (e/events.json, every company in one file, so that the host cannot tell which
// ones are looked up) and the changes on the risk cards that name them (data.json "chg", tabs/named.json).
// Nothing is judged here. "New" means: not on the page at the visit before. A visit ends four hours after its last page load, and what
// was new is counted as shown only after it has been on the screen for four seconds.
const MYMAX=30,MYDAYS=7,MYGAP=4*36e5,MYREAD=4e3,MYROWS=3,MYCHIPS=8;
const MYT={
en:{h:"Your tickers",new:n=>n?`${n} new`:"No new events",quiet:d=>`Checked through ${d}: the kinds of SEC filing we follow, and our risk cards. Not executive changes, news or prices.`,since:d=>d?`at your tickers since ${d}`:"at your tickers in 7 days",off:"events not checked",
  more:n=>`${n} more`,rest:n=>`${n} more`,open:n=>`${n} open`,onc:n=>`${n} ${n===1?"card":"cards"}`,card:"new risk card",fact:"new fact",met:"a condition for its end was met",reached:"a sign of worsening appeared",moved:"a condition changed",
  save:"Save",saved:"Saved",drop:k=>`${k} is saved. Tap to take it out`,add:k=>`Save ${k}`,note:"Saved in this browser only. What is new shows on top here when you come back.",
  full:`${MYMAX} tickers at most. Take one out first.`,no:"This browser does not let the page keep anything, so the list is lost when you close it.",bad:"Could not be saved just now. Try again in a moment.",
  many:n=>`${n} tickers`,all:n=>`Save these ${n}`,had:"All of these are saved.",miss:x=>`Not found: ${x}`,ev:n=>`${n} open ${n===1?"event":"events"}`,past:n=>`${n} ${n===1?"event":"events"} in 12 months, none open`,none:"none of the kinds we check in 12 months",
  cards:n=>`named on ${n} risk ${n===1?"card":"cards"}`,abroad:"foreign filer, events not checked",fund:"fund",
  mail:"By email (waitlist)",keep:"Keep this list",keepp:"Your list is kept in this browser only. Safari can erase it after 7 days without a visit. This link opens the list again, on another device too: bookmark it or send it to yourself.",copy:"Copy link",copied:"Copied",
  fail:"Not everything could be loaded just now, so something new may be missing here."},
ko:{h:"내 종목",new:n=>n?`새 소식 ${n}건`:"새 사건 없음",quiet:d=>`${d}까지 나온 SEC 공시 중 정해 둔 종류와 리스크 카드만 확인했습니다. 경영진 교체, 뉴스, 주가는 보지 않습니다.`,since:d=>d?`내 종목, ${d} 뒤`:"내 종목, 최근 7일",off:"사건 확인 못 함",
  more:n=>`${n}건 더`,rest:n=>`${n}개 더`,open:n=>`열림 ${n}`,onc:n=>`카드 ${n}`,card:"새 리스크 카드",fact:"새 사실",met:"해소 조건 하나를 채움",reached:"악화 신호가 나타남",moved:"조건 하나가 바뀜",
  save:"저장",saved:"저장됨",drop:k=>`${k} 저장됨. 누르면 뺍니다`,add:k=>`${k} 저장`,note:"이 브라우저에만 저장됩니다. 다시 오시면 새 소식이 여기 맨 위에 나옵니다.",
  full:`${MYMAX}개까지 저장합니다. 하나를 먼저 빼 주세요.`,no:"이 브라우저가 저장을 막고 있어서, 창을 닫으면 목록이 사라집니다.",bad:"지금은 저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.",
  many:n=>`종목 ${n}개`,all:n=>`${n}개 모두 저장`,had:"모두 저장돼 있습니다.",miss:x=>`찾지 못함: ${x}`,ev:n=>`열린 사건 ${n}건`,past:n=>`12개월 사건 ${n}건, 열린 것 없음`,none:"확인하는 종류의 사건, 12개월 동안 없음",
  cards:n=>`이름이 적힌 리스크 카드 ${n}장`,abroad:"해외 회사라 사건은 확인 못 함",fund:"펀드",
  mail:"메일로 받기 (대기 명단)",keep:"목록 지키기",keepp:"목록은 이 브라우저에만 있습니다. 사파리는 7일 동안 들르지 않으면 지울 수 있습니다. 이 링크를 열면 목록이 다시 나오고, 다른 기기에서도 됩니다. 즐겨찾기에 넣거나 나에게 보내 두세요.",copy:"링크 복사",copied:"복사됨",
  fail:"지금은 일부를 불러오지 못해 새 소식이 빠졌을 수 있습니다."}};
{const s=document.createElement("style");s.textContent=`#my{margin:0 0 12px}#my .su{margin:0 0 10px}.hasmy #hh{margin-bottom:8px}#hh small{font-size:15px;font-weight:400;color:var(--muted);margin-left:4px}
#my .myr,#tkr .myr{display:grid;grid-template-columns:minmax(54px,auto) 1fr auto;gap:0 12px;align-items:center;min-height:46px;padding:6px 0;border-top:1px solid var(--line);color:var(--fg);text-decoration:none;font-size:15px;line-height:1.3}.myr small{font-size:13px;color:var(--muted);white-space:nowrap}.myr span small{display:block;white-space:normal}
#my .myc{display:flex;flex-wrap:wrap;gap:6px}.myr+.myc{margin-top:4px}.myc button{width:auto;min-height:44px;padding:0 10px;text-align:left;border:1px solid var(--line2);background:transparent;color:var(--fg);font:inherit;font-size:14px;font-weight:700;cursor:pointer}.myc button[aria-pressed=true]{border-color:var(--fg)}.myc small{margin-left:6px;font-weight:400;font-size:13px;color:var(--muted)}
#my .myl{display:flex;justify-content:space-between;align-items:center;gap:12px}.myl a,.myl button{width:auto;display:inline-flex;align-items:center;min-height:44px;padding:0;border:0;background:none;color:var(--link);font:inherit;font-size:14px;text-decoration:underline;text-underline-offset:3px;cursor:pointer}
.myk{border:1px solid var(--line);padding:10px 12px;margin:0 0 8px;font-size:14px;line-height:1.5}.myk code{display:block;margin:6px 0;overflow-wrap:anywhere;font-size:13px;color:var(--muted)}
.tkc[hidden],.myb[hidden]{display:none}.tkh{display:flex;justify-content:space-between;align-items:center;gap:12px}.tkh h2{min-width:0;overflow-wrap:anywhere}.mys{width:auto;flex:none;min-height:44px;padding:0 14px;border:1px solid var(--fg);background:transparent;color:var(--fg);font:inherit;font-size:14px;font-weight:700;cursor:pointer}.mys[aria-pressed=true]{border-color:var(--line2);color:var(--muted);font-weight:400}`;document.head.append(s)}

const myDay=n=>new Date(n*864e5).toISOString().slice(0,10),myBack=(day,n)=>myDay(Date.parse(day+"T00:00:00Z")/864e5-n);
let myMem=null,myM=null,myN=null,myAsk=null,myBad=false,myAll=false,myKeep=false,myTick=0;
const myGet=()=>{const ok=r=>r&&r.t&&[r.a,r.b].every(s=>s&&s.c&&s.e);try{const r=JSON.parse(localStorage.getItem("my")||"null");if(ok(r))return r}catch(e){}return ok(myMem)?myMem:{t:{}}};
const mySet=r=>{myMem=r;try{localStorage.setItem("my",JSON.stringify(r));return true}catch(e){return false}};

// What the page holds now for tickers {ticker: cik}: the items, and the marks by which the next visit knows them again. M is
// e/events.json (null when it could not be loaded), N tabs/named.json, cards the list of data.json.
function myNow(t,M,N,cards){const by=new Map(),c={},e={},put=(k,tk,x)=>{const y=by.get(k);if(!y)by.set(k,{tk:[tk],...x});else if(!y.tk.includes(tk))y.tk.push(tk)};
  Object.entries(t).forEach(([tk,cik])=>{
    if(cik>0&&M)c[cik]=(M.c[cik]||[]).map(([k,d,st,off])=>{const id=M.kinds[k]+"@"+d+st;put(cik+id,tk,{cik,id,k:M.kinds[k],o:k,st,day:myDay(off||d),on:myDay(d)});return id});
    new Set([...(N.x[N.z[tk]||tk]||[]),...(N.y[tk]||[])]).forEach(id=>{const x=cards.find(y=>y.id===id);if(!x)return;const g=x.chg||[];e[id]=g.length;
      put(id,tk,{card:id,i:-1,day:((x.forecasts||[])[0]||{}).written_on||x.last_date,live:x.status!=="resolved"});g.forEach((h,i)=>put(id+"#"+i,tk,{card:id,i,day:h[0],h}))})});
  return {items:[...by.values()],seen:{c,e}}}
// The items that were not there at the visit before, the latest first. A card that is new to the reader is one item, whatever happened on it.
const myNew=(items,s)=>items.filter(x=>x.card?(x.card in s.e?x.i>=s.e[x.card]:x.i<0):!(s.c[x.cik]||[]).includes(x.id)).sort((a,b)=>b.day.localeCompare(a.day)||!!a.card-!!b.card||(a.o||0)-(b.o||0));
// One row for each company and for each card: what our rules judged goes before a filing that is only named, then the latest first.
const myRows=fresh=>{const m=new Map();fresh.forEach(x=>{const k=x.card||x.cik,y=m.get(k);if(!y)m.set(k,{k,x,n:1});else{y.n++;if(y.x.st==="n"&&x.st!=="n")y.x=x}});return [...m.values()].sort((a,b)=>b.x.day.localeCompare(a.x.day))};
// What is behind "N more" has not been shown: its marks stay as the last page load left them, so that it comes up again at the next visit.
const myHide=(seen,rows,fresh,last)=>rows.forEach(({k,x})=>{if(!x.card)seen.c[k]=seen.c[k].filter(id=>(last.c[k]||[]).includes(id)||!fresh.some(y=>y.cik===k&&y.id===id));else if(k in last.e)seen.e[k]=last.e[k];else delete seen.e[k]});
// The marks of the items up to a day.
const myOld=(now,day)=>({c:Object.fromEntries(Object.keys(now.seen.c).map(k=>[k,now.items.filter(x=>x.cik===+k&&x.day<=day).map(x=>x.id)])),
  e:Object.fromEntries(Object.keys(now.seen.e).map(k=>[k,now.items.filter(x=>x.card===k&&x.i>=0&&x.day<=day).length]).filter(([k,n])=>n||now.items.some(x=>x.card===k&&x.i<0&&x.day<=day)))});
// Which visit this one is compared with. The record: a = the marks of the visit before (made on day ad, "" if there was none), b = those of
// the last page load (day bd, time at). Within four hours of it the visit is still the same one.
const myStep=(r,ms)=>ms>=r.at&&ms-r.at<MYGAP?{s:r.a,day:r.ad}:{s:r.b,day:r.bd};
const myDone=(r,base,seen,ms,day)=>({...r,a:base.s,ad:base.day,b:seen,bd:day,at:ms});
// The record with tickers t added: what is older than the visit before (or than a week, if there was none) counts as shown, the rest is new.
function myAdd(r,t,now,ms,today){const nil=()=>({c:{},e:{}}),x=r.b?{...r,t:{...r.t,...t}}:{t,a:nil(),ad:"",b:nil(),bd:today,at:ms},v=myStep(x,ms),old=myOld(now,v.day?myBack(v.day,1):myBack(today,MYDAYS)),fill=(s,n)=>({c:{...n.c,...s.c},e:{...n.e,...s.e}});
  return {...x,a:fill(x.a,old),b:fill(x.b,old)}}

// the events are asked for at once, the cards' tickers when data.json is there (it holds their mark); what failed is asked for again next time
let myEv=null;const myEvs=()=>myEv||(myEv=fetch("e/events.json?h="+new Date().toISOString().slice(0,13)).then(r=>{if(!r.ok)throw 0;return r.json()}).catch(()=>{myEv=null;return null}));
const myLoad=()=>myAsk||(myAsk=Promise.all([myEvs(),get("tabs/named.json").catch(()=>null)]).then(([m,n])=>{myM=m;myBad=!m||!n;myN=n||{x:{},y:{},z:{}};if(myBad)myAsk=null}));
const myLeft=()=>MYMAX-Object.keys(myGet().t).length;
// Saves tickers {ticker: myCik}: "ok", "no" when the browser keeps nothing, "bad" when what is known about them now could not be loaded
function mySave(add){return myLoad().then(()=>{if(myBad)return "bad";
  const r=myGet(),t=Object.fromEntries(Object.entries(add).filter(([k])=>!(k in r.t)).slice(0,myLeft())),ok=mySet(myAdd(r,t,myNow(t,myM,myN,D.events),Date.now(),LD()));rMy();return ok?"ok":"no"})}
function myDrop(k){const r=myGet();delete r.t[k];mySet(Object.keys(r.t).length?r:{t:{}});rMy()}

function rMy(){if(!D||!T[lang])return;const box=document.getElementById("my"),hh=document.getElementById("hh"),r=myGet(),t=MYT[lang],co=T[lang].co,ks=Object.keys(r.t);
  document.documentElement.classList.toggle("hasmy",!!ks.length);box.hidden=!ks.length;box.replaceChildren();if(!ks.length){hh.textContent=T[lang].h1;return}
  if(!myN)myLoad().then(rMy);
  const now=myN?myNow(r.t,myM,myN,D.events):{items:[],seen:{c:{},e:{}}},base=myStep(r,Date.now()),fresh=myN?myNew(now.items,base.s):[],SH=D.aids.short||{};
  if(myBad&&myN)box.append($("p","stale",t.fail));else if(myM&&tdays(myM.asof,nyDate(Date.now()))>2)box.append($("p","stale",co.stale(fmt(myM.asof))));
  const rows=myRows(fresh),top=myAll||rows.length<=MYROWS?rows.length:MYROWS-1;
  // when a part is missing, the page does not say "nothing new"
  const sure=myN&&!myBad;hh.replaceChildren(sure?t.new(rows.length):t.h);if(sure)hh.append(" ",$("small",null,t.since(base.day&&fmtS(base.day))));
  // "no new events" says what was looked at
  if(sure&&!rows.length)box.append($("p","su",t.quiet(fmt(myM.asof))));
  const say=x=>{if(!x.card)return x.st==="n"?co.ss[x.k]+" · "+co.sn:co.t[x.k]+(x.st==="c"?" · "+T[lang].cl.closed(dayN(x.on,x.day)):"");
    const e=D.events.find(y=>y.id===x.card),c=x.h,w=x.i<0?t.card:c[1]!==c[2]?T[lang].status[c[2]]||c[2]:c[3]>=0?t[c[5]]||t.moved:t.fact;return ((SH[x.card]||{})[lang]||(SH[x.card]||{}).en||e.title)+": "+w};
  rows.slice(0,top).forEach(({x,n})=>{const a=$("a","myr"),tk=x.tk.slice(0,2).join(", ")+(x.tk.length>2?" +"+(x.tk.length-2):"");a.href=x.card?"#ev-"+x.card:"./";
    a.append($("b",null,tk),$("span",null,say(x)+(n>1?", "+t.more(n-1):"")),$("small",null,fmtS(x.day)));if(!x.card)a.addEventListener("click",ev=>{ev.preventDefault();myOpen(x.tk[0])});box.append(a)});
  if(rows.length>top){const b=$("button","morebtn",t.more(rows.length-top));b.type="button";b.addEventListener("click",()=>{myAll=true;rMy();const y=box.querySelectorAll(".myr")[top];if(y)y.focus({preventScroll:true})});box.append(b)}
  if(r.b)myHide(now.seen,rows.slice(top),fresh,r.b);
  // the tickers themselves, the ones with something open first
  // (an open event of the company itself, before a risk card that names it: the two are counted apart)
  const of=(k,f)=>now.items.filter(x=>x.tk.includes(k)&&f(x)).length,c=$("div","myc"),L=ks.map((k,i)=>[k,of(k,x=>x.st==="o"),of(k,x=>x.card&&x.i<0&&x.live),i]).sort((a,b)=>b[1]-a[1]||b[2]-a[2]||a[3]-b[3]),few=!myAll&&L.length>MYCHIPS+1;
  c.setAttribute("role","group");c.setAttribute("aria-label",t.h);L.slice(0,few?MYCHIPS:MYMAX).forEach(([k,n,m])=>{const b=$("button",null,k),say=[n?t.open(n):"",m?t.onc(m):"",r.t[k]<0?t.off:""].filter(Boolean).join(" · ");b.type="button";if(say)b.append($("small",null,say));b.setAttribute("aria-pressed",String(tkSel===k));b.addEventListener("click",()=>myOpen(k));c.append(b)});
  box.append(c);
  if(few){const b=$("button"),n=()=>L.length-c.children.length+1,say=()=>{b.textContent="+"+n();b.setAttribute("aria-label",t.rest(n()))};b.type="button";c.append(b);say();
    // two lines of tickers at most: long ones give way
    while(c.offsetHeight>100&&c.children.length>2){b.previousSibling.remove();say()}
    const at=c.children.length-1;b.addEventListener("click",()=>{myAll=true;rMy();const y=box.querySelectorAll(".myc button")[at];if(y)y.focus({preventScroll:true})})}
  const l=$("div","myl"),m=$("a",null,t.mail),k=$("button",null,t.keep);m.href="alerts.html?my=1";k.type="button";k.setAttribute("aria-expanded",String(myKeep));k.addEventListener("click",()=>{myKeep=!myKeep;rMy();document.querySelector("#my .myl button").focus({preventScroll:true})});l.append(m,k);box.append(l);
  if(myKeep){const p=$("div","myk"),u=location.origin+location.pathname+"#my="+ks.join(","),b=$("button","mys",t.copy);b.type="button";b.addEventListener("click",()=>{(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(()=>{b.textContent=t.copied},()=>{const s=getSelection();s.removeAllRanges();s.selectAllChildren(p.querySelector("code"))})});p.append(t.keepp,$("code",null,u),b);box.append(p)}
  // counted as shown once it has been in front of the reader for a moment
  const wait=()=>{myTick=setTimeout(()=>{if(document.visibilityState==="visible"&&tab==="home")mySet(myDone(myGet(),myStep(myGet(),Date.now()),now.seen,Date.now(),LD()));else wait()},MYREAD)};clearTimeout(myTick);if(myN&&!myBad)wait()}
function myOpen(k){document.getElementById("tkq").value=k;tkGo(k);rMy();document.getElementById("tkr").scrollIntoView({block:"nearest"})}

// what is kept for a ticker, from its row in e/index.json: the company's number at the SEC, 0 for a fund, -1 for a foreign filer (no events)
const myCik=r=>r?r.length>3?r[1]:-1:0;
// the button beside a ticker's name, and what it says after a tap
function myBtn(host,k,cik){const b=$("button","mys");b.type="button";const say=()=>{const on=k in myGet().t,t=MYT[lang];b.textContent=on?t.saved:t.save;b.setAttribute("aria-label",on?t.drop(k):t.add(k));b.setAttribute("aria-pressed",String(on))};
  const tell=x=>{const o=host.nextElementSibling;if(o&&o.classList.contains("myn"))o.remove();if(x){const p=$("p","su myn",x);p.setAttribute("role","status");host.after(p)}};
  b.addEventListener("click",()=>{const t=MYT[lang];if(k in myGet().t){myDrop(k);say();tell("");return}if(myLeft()<1){tell(t.full);return}b.disabled=true;mySave({[k]:cik}).then(x=>{b.disabled=false;say();tell(x==="ok"?t.note:t[x])})});say();host.append(b)}
// several tickers typed at once: where each one stands, and one button to save them all. keys: [[ticker, name, its row in e/index.json]]
function myMany(box,keys,miss,cards){const t=MYT[lang];box.append($("h2",null,t.many(keys.length)));if(miss.length)box.append($("p","say",t.miss(miss.join(", "))));
  const own=r=>r&&r.length>3,go=$("div");keys.forEach(([k,name,r])=>{const a=$("a","myr"),s=$("span",null,name),n=cards(k);a.href="./";
    s.append($("small",null,[own(r)?r[10]?t.ev(r[10]):r[11]+r[12]?t.past(r[11]+r[12]):t.none:r?t.abroad:t.fund,n?t.cards(n):""].filter(Boolean).join(" · ")));a.append($("b",null,k),s);a.addEventListener("click",ev=>{ev.preventDefault();myOpen(k)});go.append(a)});
  const b=$("button","tkcta myb"),say=x=>{const q=box.querySelector(".myn");if(q)q.remove();const p=$("p","su myn",x);p.setAttribute("role","status");b.after(p)},left=()=>keys.filter(([k])=>!(k in myGet().t));b.type="button";
  if(left().length){b.textContent=t.all(left().length);b.addEventListener("click",()=>{const x=left();if(x.length>myLeft()){say(t.full);return}b.disabled=true;mySave(Object.fromEntries(x.map(([k,,r])=>[k,myCik(r)]))).then(x=>{say(x==="ok"?t.note:t[x]);b.disabled=false;b.hidden=x!=="bad";if(x!=="bad")document.getElementById("hh").scrollIntoView({block:"nearest"})})});box.append(b)}
  else box.append($("p","su myn",t.had));box.append(go)}
// a reader who comes back to a tab left open: what is new is looked up again, after four hours with a fresh copy of the page
{const born=Date.now();document.addEventListener("visibilitychange",()=>{if(document.visibilityState!=="visible"||!Object.keys(myGet().t).length)return;const x=document.activeElement;if(Date.now()-born>MYGAP&&!(x&&x.tagName==="INPUT"&&x.value))location.reload();else rMy()})}
if(Object.keys(myGet().t).length)myEvs();
