#!/usr/bin/env node
// Measures the content and screen quality bars. Run from the repository root: node scripts/quality_check.js
// Needs Playwright and python3 (to serve docs/). Writes quality/report.json. Reading aid for the maintainer, not part of the record.
const fs=require("fs"),path=require("path"),{spawn}=require("child_process"),{chromium}=require("playwright"),{savedTickers}=require("./my_check.js");
// The page reads its data in pieces (card details and two tabs are fetched when opened); build_site.py --full puts them back together.
const ROOT=path.resolve(__dirname,".."),D=JSON.parse(require("child_process").execFileSync("python3",[path.join(ROOT,"scripts/build_site.py"),"--full"],{maxBuffer:64<<20,encoding:"utf8"}));
const out=[],add=(area,id,pass,now,bar)=>out.push({area,id,pass,now,bar});
const ev=D.events,live=ev.filter(e=>e.status!=="resolved"),day=864e5,today=Date.now();
// content
const twoSrc=ev.filter(e=>e.sources.length>=2).length;
add("content","sources_per_card",twoSrc===ev.length,`${twoSrc}/${ev.length} cards have 2+ sources`,"every card has 2 or more sources");
// source tiers (owner's rule, 2026-11-26): primary = government, central bank, regulator, statute, company filings and IR;
// allowed secondary = major wires and financial papers; everything else does not count as support.
const host=u=>new URL(u).hostname.replace(/^www\./,"");
const PRIMARY=/(\.gov$|\.gov\.[a-z]{2}$|^gov\.uk$|federalreserve\.gov|stlouisfed\.org|federalreservehistory\.org|newyorkfed\.org|ecb\.europa\.eu|europa\.eu$|boj\.or\.jp|mof\.go\.jp|bankofengland\.co\.uk|imf\.org|bis\.org|stats\.gov\.cn|pbc\.gov\.cn|cao\.go\.jp|snb\.ch|finma\.ch|bok\.or\.kr|rbi\.org\.in|bankofcanada\.ca|bi\.go\.id|resbank\.co\.za|banxico\.org\.mx|cbr\.ru|bundesbank\.de|bancaditalia\.it|obr\.uk|bde\.es|banque-france\.fr|hcfp\.fr|assemblee-nationale\.fr|gouv\.fr$|kremlin\.ru$|mofa\.go\.jp$|statcan\.gc\.ca$|^korea\.kr$)/;
const EXTRA=new Set((D.aids.primary_hosts||[]));  // company investor-relations hosts, listed by hand in aids/reading.json
const SECOND=/(^|\.)(reuters\.com|bloomberg\.com|ft\.com|wsj\.com|apnews\.com|nikkei\.com)$/;
const tier=u=>{const h=host(u);return PRIMARY.test(h)||EXTRA.has(h)?1:SECOND.test(h)?2:3};
const allSrc=[...ev.map(e=>[e.id,e.sources]),...(D.hindsight.cases||[]).map(c=>["case:"+c.id,c.sources])];
const noPrim=allSrc.filter(([,s])=>!s.some(u=>tier(u)===1)).length,weak=allSrc.flatMap(([,s])=>s).filter(u=>tier(u)===3);
// risk map notes (coverage/g20.json) are shown on the page with their link, so they meet the same bar; a "rule" cell links to our own criteria
const cov=JSON.parse(fs.readFileSync(path.join(ROOT,"coverage/g20.json"),"utf8")),covWeak=[...cov.cells,...(cov.rules||[]).map(x=>({...x,kind:"rule"}))].filter(x=>x.kind!=="rule"&&tier(x.url)!==1);
add("content","map_notes_primary",covWeak.length===0,`${covWeak.length} map notes without a primary source${covWeak.length?": "+covWeak.slice(0,3).map(x=>x.market+" "+host(x.url)).join(", "):""}`,"every note on the risk map links to a primary source");
// every market on a card has a place on the world map: listed in aids/map_regions.json, or a known member of "Other" (Russia, Middle East, Africa, Central Asia)
const MR=JSON.parse(fs.readFileSync(path.join(ROOT,"aids/map_regions.json"),"utf8")),OTHER="RU SA AE QA KW IQ IR IL TR EG ZA NG KZ AU_UNION".split(" "),known=new Set([...Object.entries(MR).filter(([k])=>k!=="note").flatMap(([k,v])=>[k,...v]),...OTHER]);
const unplaced=[...new Set(ev.flatMap(e=>e.markets))].filter(m=>!known.has(m));
add("content","map_regions",unplaced.length===0,`${unplaced.length} card markets with no map region${unplaced.length?": "+unplaced.join(", "):""}`,"every card market is placed on the world map (aids/map_regions.json)");
// the share preview and the first paint describe the event record, not the retired market-state score; data-dependent home parts start hidden
{const H=fs.readFileSync(path.join(ROOT,"docs/index.html"),"utf8"),meta=[...H.matchAll(/<meta (?:name|property)="(?:description|og:description|twitter:description)" content="([^"]*)"/g)].map(x=>x[1]),bad=meta.filter(x=>/risk states|Calm|Stress/.test(x)),pre=["mapsec"].filter(id=>!new RegExp(`id="${id}"[^>]*\\shidden`).test(H));
 add("content","share_text",meta.length===3&&!bad.length&&!pre.length,`${meta.length} descriptions, ${bad.length} still about market states; ${pre.length?"not hidden before data: "+pre.join(", "):"map starts hidden"}`,"page descriptions match the event-risk home; the map and the chip fold stay hidden until data arrive");}
add("content","primary_source_per_card",noPrim===0,`${allSrc.length-noPrim}/${allSrc.length} cards and cases have a primary source`,"every card and case has at least one primary source");
add("content","no_weak_sources",weak.length===0,`${weak.length} links from sources below the bar (${[...new Set(weak.map(host))].join(", ")})`,"0 (no Wikipedia, blogs, newsletters or fund commentary)");
const facts=ev.flatMap(e=>e.sourced_facts),linked=facts.filter(f=>typeof f==="object"&&f.url).length;
add("content","fact_links",linked===facts.length,`${linked}/${facts.length} facts carry their own link`,"every fact links to its article");
const fresh=live.filter(e=>(today-new Date(e.history[e.history.length-1].date+"T00:00:00Z"))/day<=8).length;
add("content","freshness",fresh===live.length,`${fresh}/${live.length} open cards reviewed in the last 7 days`,"all open cards");
// the data-delay warning on the home page skips NYSE holidays only as far as its list goes (NYSE_LAST in docs/index.html)
{const m=fs.readFileSync(path.join(ROOT,"docs/index.html"),"utf8").match(/NYSE_LAST=(\d{4})/),y=new Date().getUTCFullYear(),last=m?+m[1]:0;
 add("content","holiday_list",last>=y+(new Date().getUTCMonth()>=10?1:0),`NYSE holidays listed through ${last||"(not found)"}`,"this year, and next year from November on (docs/index.html NYSE_OFF)")}
const L=Object.values(D.aids.links||{}).flatMap(o=>Object.values(o)),unc=L.filter(l=>l.level==="unconfirmed").length;
add("content","judgment_only_share",unc/L.length<0.3,`${unc}/${L.length} (${Math.round(100*unc/L.length)}%)`,"under 30%");
const cs=(D.hindsight.cases||[]),ok=cs.filter(c=>c.outcome==="ok").length;
add("content","hindsight_cases",cs.length>=8&&ok>=2,`${cs.length} cases, ${ok} counter-examples`,"8 cases, 2 counter-examples");
const ko=ev.filter(e=>D.ko[e.id]).length;
add("content","korean_cards",ko===ev.length,`${ko}/${ev.length}`,"all cards translated");
const watch=ev.filter(e=>(e.resolution_conditions.resolved_when_all||[]).length&&(e.resolution_conditions.worsened_when_any||[]).length).length;
add("content","conditions_present",watch===ev.length,`${watch}/${ev.length} cards have both resolution and worsening conditions`,"all cards");
const gl=Object.keys((D.aids.glossary)||{}).length;
add("content","glossary",gl>=8,`${gl} terms explained`,"8 or more terms");
// values the owners' terms do not let us republish (rights/withhold.json): not in the record shown, the market check, or a card's latest reading
const WH=JSON.parse(fs.readFileSync(path.join(ROOT,"rights/withhold.json"),"utf8"));
const whLeak=[...Object.entries((D.latest||{}).components||{}).filter(([k,c])=>WH.components.includes(k)&&c.value!=null).map(([k])=>"record "+k),
  ...Object.entries((D.aids.market||{}).cards||{}).flatMap(([id,m])=>[...(m.readings||[]),...(m.top?[m.top]:[])].filter(r=>r.steps!=null&&r.value!=null).map(()=>"market "+id)),
  ...ev.flatMap(e=>((e.numeric_criteria||{}).items||[]).filter(c=>WH.series.includes(c.series)&&/\d[\d,]*\.\d+(?!\d|%)/.test(String(c.latest||"").replace(/\d{4}-\d{2}-\d{2}/g,""))).map(()=>"card "+e.id))];
add("content","withheld_values",whLeak.length===0,`${whLeak.length} withheld values shown${whLeak.length?": "+whLeak.slice(0,4).join(", "):""}`,"0 (VIX, NFCI, S&P 500, ICE, Nasdaq, Nikkei values stay off the page)");
// wording: phrases that read as advice, unless negated in the same sentence
const BAD=[/\b(you should|we recommend|strong buy|buy now|sell now|time to (buy|sell)|price target)\b/i,/(매수하세요|매도하세요|사세요|파세요|사야 합니다|팔아야 합니다|매수 추천|매도 추천|목표가)/];
const texts=[];const walk=(v)=>{if(typeof v==="string")texts.push(v);else if(v&&typeof v==="object")Object.values(v).forEach(walk)};walk(D.events);walk(D.ko);walk(D.hindsight);walk(D.aids.history||[]);
texts.push(fs.readFileSync(path.join(ROOT,"docs/odds.html"),"utf8").replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<[^>]+>/g," "));
for(const f of ["selection.html","alerts.html","privacy.html"])texts.push(fs.readFileSync(path.join(ROOT,"docs",f),"utf8").replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<[^>]+>/g," "));
for(const f of fs.readdirSync(path.join(ROOT,"docs/weekly")))texts.push(fs.readFileSync(path.join(ROOT,"docs/weekly",f),"utf8").replace(/<[^>]+>/g," "));
const hits=texts.flatMap(t=>t.split(/(?<=[.!?。])\s+/)).filter(s=>BAD.some(r=>r.test(s))&&!/\b(not|no|never)\b|아닙니다|않습니다|금지/.test(s));
// standing rule: the 200-day trend stays off public pages (AFMX-rules, "추세(200일선)는 공개 페이지에 넣지 않는다").
// Market breadth is still recorded in shadow/breadth.csv; it is not shown (2026-12-23). Day counts ("200일째", "200 days") are fine.
{const TR=/\b200[- ]?day (moving )?average|\b200-?DMA\b|200\s?일\s?(이동\s?)?(평균|선)|\bmarket breadth\b|시장 폭/i,seen=[];
 const walkd=d=>{for(const f of fs.readdirSync(d,{withFileTypes:true})){const q=path.join(d,f.name);if(f.isDirectory())walkd(q);else if(/\.(html|js|json)$/.test(f.name))seen.push(q)}};walkd(path.join(ROOT,"docs"));
 const bad=seen.filter(q=>TR.test(fs.readFileSync(q,"utf8"))).map(q=>path.relative(ROOT,q));
 add("content","no_trend",bad.length===0,`${bad.length} public files mention the 200-day trend${bad.length?": "+bad.slice(0,4).join(", "):""}`,"0 (the 200-day trend and market breadth stay off public pages)")}
// the odds page reads like the main site (2026-12-17): scores to 3 decimals (0.432, 0.250, 1.000), dates as "Dec 12, 2026" / "2026.12.12"
{const o=fs.readFileSync(path.join(ROOT,"docs/odds.html"),"utf8").replace(/<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<[^>]+>/g," ");
 const bad=[...(o.match(/\b20\d\d-\d\d-\d\d\b/g)||[]).map(x=>"date "+x),...(o.match(/(?<![\d.])[01]\.(\d{1,2}|\d{4,})(?![\d%])/g)||[]).map(x=>"score "+x)];
 add("content","odds_formats",bad.length===0,`${bad.length} odd formats${bad.length?": "+[...new Set(bad)].slice(0,4).join(", "):""}`,"0 (odds page: scores to 3 decimals, no ISO dates in the text)")}
add("content","advice_wording",hits.length===0,`${hits.length} sentences flagged${hits.length?": "+hits.slice(0,3).join(" | ").slice(0,300):""}`,"0 sentences");
// screen
(async()=>{
  const srv=spawn("python3",["-m","http.server","8791"],{cwd:path.join(ROOT,"docs"),stdio:"ignore"});await new Promise(r=>setTimeout(r,900));
  const b=await chromium.launch();let errs=0,scroll=0,missing=[],broken=[],lowc=[],kbd=[],home=["home entrance not checked"],coev=[],odds=[],colist=[],list=[],card=[],sign=[],tabs5=[],hist=[],mine=["saved tickers not checked"];
  try{
    mine=await savedTickers(b,"http://localhost:8791");
    for(const [w,loc] of [[390,"ko-KR"],[390,"en-US"],[1200,"en-US"]]){
      const c=await b.newContext({viewport:{width:w,height:900},locale:loc});const p=await c.newPage();p.on("pageerror",()=>errs++);
      for(const u of ["/","/#risks","/#sectors","/#past","/#record","/#method","/#weekly","/weekly/1.html","/weekly/1.ko.html","/odds.html","/selection.html","/alerts.html","/privacy.html"]){await p.goto("http://localhost:8791"+u);await p.waitForTimeout(500);
        if(u==="/#sectors")await p.evaluate(()=>document.querySelector("#secs button")?.click());
        // the world risk map sits on the home page (2026-12-02): region buttons, badges and lists against the cards
        if(u==="/"&&w===390){const m=await p.evaluate(async()=>{const R=["US","EU","CN","JP","AP","AM","XX"],g=document.querySelectorAll("#mreg button");if(g.length!==8)return ["map has "+g.length+" region buttons, not 8"];const bad=[];
            for(let i=0;i<30&&!document.querySelector("#wmap svg path");i++)await new Promise(r=>setTimeout(r,100));if(document.querySelectorAll("#wmap svg path").length!==7)bad.push("world map outline did not draw 7 regions");
            const col=x=>R.includes(x)?x:(D.aids.map.g[x]||"XX"),live=D.events.filter(e=>e.status!=="resolved"&&e.category),rs=e=>new Set(e.markets.map(col)),n={ALL:live.filter(e=>rs(e).size>1).length};
            live.forEach(e=>rs(e).forEach(c=>{n[c]=(n[c]||0)+1}));
            // resolved cards are listed after the open ones, in full (one more row each)
            const gone=D.events.filter(e=>e.status==="resolved"&&e.category),gn={ALL:gone.filter(e=>rs(e).size>1).length};gone.forEach(e=>rs(e).forEach(c=>{gn[c]=(gn[c]||0)+1}));
            g.forEach(b=>{const k=b.dataset.k,v=+b.querySelector("b").textContent;if(v!==(n[k]||0))bad.push("map region "+k+" shows "+v+", cards "+(n[k]||0));
              const w=document.querySelector('#wmap .wb[data-k="'+k+'"]');if(k!=="ALL"&&w&&+w.textContent!==v)bad.push("map badge "+k+" shows "+w.textContent+", button "+v)});
            for(const b of g){b.click();const k=b.dataset.k,rows=document.querySelectorAll("#mlist .mit,#mlist .hr").length;const want=Math.min(n[k]||0,5)+(gn[k]||0);if(rows!==want)bad.push("map region "+k+" lists "+rows+" cards, not "+want)}
            const c=[...g].find(b=>b.dataset.k!=="ALL"&&Object.keys(D.aids.map.k).some(x=>x.endsWith("|"+b.dataset.k)));if(c){c.click();const d=document.querySelector("#mlist details.mcov");if(!d)bad.push("map region without its reading fold");else{d.open=true;d.dispatchEvent(new Event("toggle"));
              for(let i=0;i<20&&!d.querySelector(".md a");i++)await new Promise(r=>setTimeout(r,100));if(!d.querySelector(".md a"))bad.push("map note did not open with its source")}}
            document.querySelector('#mreg button[data-k="ALL"]').click();
            return bad});kbd.push(...m)}
        // the home entrance (design of 2026-12-02): ticker box on the first screen, one email field, the page within two phone screens,
        // every ticker a card names gives its cards, and NVDA gives the three cards that name it
        if(u==="/"&&w===390&&loc==="en-US"){const q=await b.newContext({viewport:{width:375,height:812},locale:loc}),h=await q.newPage();await h.goto("http://localhost:8791/");await h.waitForTimeout(700);
          home=await h.evaluate(async()=>{const bad=[],vis=e=>e.getBoundingClientRect().height>0&&!e.closest(".hp"),sc=document.documentElement.scrollHeight/812;if(sc>2)bad.push("home is "+sc.toFixed(2)+" screens");
            if(document.querySelector(".tkc").getBoundingClientRect().bottom>812)bad.push("ticker box below the first screen");
            const f=[...document.querySelectorAll("main input,main select")].filter(vis);if(f.length!==2)bad.push(f.length+" fields on home, not 2 (ticker, email)");
            const sm=[...document.querySelectorAll("a,button,input,summary")].filter(vis).filter(e=>e.getBoundingClientRect().height<44);if(sm.length)bad.push(sm.length+" tap targets under 44px: "+sm[0].textContent.slice(0,20));
            await Promise.all([loadTk(),loadEi()]);if(!EI)bad.push("the company table (e/index.json) did not load");const rows=k=>{tkGo(k);return document.querySelectorAll("#tkr .hr").length};for(const k of Object.keys(TK.x))if(!rows(k))bad.push("no card for "+k);for(const [k,[n,as]] of Object.entries(TK.z))if(rows(k)!==rows(as)||!rows(as)||(rows(k),!document.querySelector("#tkr .say").textContent.includes(as)))bad.push(k+": not the cards of "+as)
            for(const [n,k] of Object.entries(TKA)){tkGo(n);const h=document.querySelector("#tkr h2");if(!h||!h.textContent.startsWith(k+" "))bad.push(n+" does not open "+k)}
            tkGo("NVDA");const h3=document.querySelector("#tkr h3"),n=[...document.querySelectorAll("#tkr h3 ~ *")];let d=0;for(const e of n){if(e.tagName==="H3")break;if(e.classList.contains("hr"))d++}if(d!==3)bad.push("NVDA names "+d+" cards, not 3");
            // the filings fold opened (CME is one of the 300 covered companies, so the fold is always there): its links are tap targets too
            tkGo("CME");let fd=null;for(let i=0;i<40&&!(fd=document.querySelector("#tkr details.fil"));i++)await new Promise(r=>setTimeout(r,100));
            if(!fd)bad.push("no filings fold for CME");else{fd.open=true;const s2=[...document.querySelectorAll("#tkr a,#tkr button,#tkr summary")].filter(vis).filter(e=>e.getBoundingClientRect().height<44);if(s2.length)bad.push(s2.length+" tap targets under 44px in the open filings fold: "+s2[0].textContent.slice(0,20));fd.open=false}
            tkGo("zzzz");if(!document.querySelector("#tkr h2"))bad.push("unknown ticker shows nothing");tkGo("");return bad});await q.close()}
        // the company's own events in the ticker box (scripts/company_events.py), both languages: 100 covered tickers drawn by a fixed seed
        // (research/company/preregistration2.json, "tickers") each give a fact about the company itself, with the rows and the open count the
        // index promises; an opened row has its sentence or SEC link and no small tap target; a foreign filer is named as not covered; and one company
        // whose 8-K was amended later shows the day of the 8-K/A in the row and its link in the opened row
        if(u==="/"&&w===390){const q=await b.newContext({viewport:{width:375,height:812},locale:loc}),h=await q.newPage();h.on("pageerror",()=>errs++);await h.goto("http://localhost:8791/");await h.waitForTimeout(700);
          const amd=fs.readdirSync(path.join(ROOT,"docs/e/c")).map(f=>[+f.slice(0,-5),JSON.parse(fs.readFileSync(path.join(ROOT,"docs/e/c",f),"utf8")).ev.flatMap(e=>e.am||[])]).find(x=>x[1].length)||[0,[]];
          amd.push(fs.readdirSync(path.join(ROOT,"docs/e/c")).filter(f=>JSON.parse(fs.readFileSync(path.join(ROOT,"docs/e/c",f),"utf8")).ev.some(e=>e.st==="dated")).slice(0,3).map(f=>+f.slice(0,-5)));
          coev.push(...(await h.evaluate(async([amc,aml,dtc])=>{const bad=[],box=document.getElementById("tkr"),t=T[document.documentElement.lang]||T.en;await Promise.all([loadTk(),loadEi()]);if(!EI)return ["the company table did not load"];
            const ks=Object.keys(EI.c).sort(),pick=new Set();let s=20261223;while(pick.size<Math.min(100,ks.length)){s=(s*48271)%2147483647;pick.add(ks[s%ks.length])}
            const vis=e=>e.getBoundingClientRect().height>0,until=async f=>{for(let i=0;i<80&&!f();i++)await new Promise(r=>setTimeout(r,50));return f()};let opened=0;
            const busy=[11,12].flatMap(i=>ks.filter(k=>EI.c[k][i]).sort((a,b)=>EI.c[b][i]-EI.c[a][i]).slice(0,3)),amk=ks.filter(k=>EI.c[k][1]===amc||dtc.includes(EI.c[k][1]));let dated=0;
            for(const k of [...amk,...pick,...busy]){const r=EI.c[k];tkGo(k);if(!box.textContent.includes(k)){bad.push(k+" shows nothing");continue}
              if(r[11]&&!await until(()=>box.querySelector(".evr"))){bad.push(k+": no event rows, index says "+r[11]);continue}
              const n=box.querySelectorAll(".evr").length,say=(box.querySelector(".evs>.say")||{}).textContent||"",dt=(box.querySelector(".evn span:last-child")||{}).textContent||"";
              if(n!==r[11])bad.push(k+": "+n+" event rows, index says "+r[11]);if(!/\d/.test(say)||r[10]&&!say.includes(String(r[10])))bad.push(k+": first line lacks the open count or the date");if(!/\d/.test(dt))bad.push(k+": no report date");if(r[12]&&!await until(()=>box.querySelector(".evq"))){bad.push(k+": the filings that are not judged are missing");continue}
              const g=box.querySelector(".evu .evg"),u=[...box.querySelectorAll(".evq")];if(!g||g.textContent!==(r[12]?t.co.gapn:t.co.gap)||u.length!==r[12]||(r[12]?u.some(d=>!d.querySelector('a[href^="https://www.sec.gov/Archives/edgar/data/'+r[1]+'/"]')||!d.textContent.includes(t.co.sn)):!box.querySelector('.evu a[href*="CIK='+String(r[1]).padStart(10,"0")+'&type=8-K"]')))bad.push(k+": the filings that are not judged are not named as such, or without a link");
              if(n&&opened<12){opened++;box.querySelectorAll(".evs details").forEach(d=>d.open=true);await new Promise(r=>setTimeout(r,60));box.querySelectorAll(".evr").forEach(d=>{if(!d.querySelector('a[href^="https://www.sec.gov/Archives/edgar/data/"]'))bad.push(k+": an event without its SEC link");if(d.querySelector(".evt")&&(d.querySelectorAll('.evf a[href^="https://www.sec.gov/Archives/edgar/data/"]').length!==5||!d.querySelector('a[href*="/research/company/cases/"]')))bad.push(k+": past cases without five of them by name, or without the list of all")});
                for(const e of (await eiJ("c/"+r[1]+".json")).ev.filter(e=>e.st==="dated"&&++dated))if(![...box.querySelectorAll(".evr .hm")].some(m=>m.textContent.includes(fmt(e.on))&&m.textContent.endsWith(t.co.ago(Math.max(0,dayN(e.on,LD()))))))bad.push(k+": the days since "+e.on+" are not counted from the reader's date");
                if(r[1]===amc&&aml.some(([d,a])=>!box.querySelector('.evr a[href$="/'+a+'"]')||![...box.querySelectorAll(".evr summary")].some(x=>x.textContent.includes("8-K/A")&&x.textContent.includes(fmt(d)))))bad.push(k+": an amended 8-K is not named or not linked");
                const sm=[...box.querySelectorAll(".evs a,.evs summary,.evs button")].filter(vis).filter(e=>e.getBoundingClientRect().height<44);if(sm.length)bad.push(k+": "+sm.length+" tap targets under 44px: "+sm[0].textContent.slice(0,24));
                if(document.documentElement.scrollWidth>375)bad.push(k+": scrolls sideways");openS.clear()}}
            const f=Object.keys(EI.f)[0];if(f){tkGo(f);if(!box.textContent.includes(t.co.abroad))bad.push(f+": a foreign filer is not named as not covered")}
            if(dtc.length&&!dated)bad.push("no event with a day count was looked at");tkGo("");return bad},amd)).map(x=>loc+" "+x));await q.close()}
        // the odds of late reports (scripts/company_odds.py), both languages, on made-up rows served in place of e/late.json and e/list.json, so that the
        // check does not wait for a real one: an open late report says both odds with their dates and the day they were written, the opened row how they were
        // counted and how the test came out; one whose dates have passed says for each what came; one without odds says why; the list says the next date's
        // odds, how the odds have done so far and how many notices got none
        if(u==="/"&&w===390){const q=await b.newContext({viewport:{width:375,height:812},locale:loc}),h=await q.newPage();h.on("pageerror",()=>errs++);
          const rd=f=>JSON.parse(fs.readFileSync(path.join(ROOT,"docs/e",f),"utf8")),X=rd("index.json"),li=rd("list.json"),cik=new Set(Object.values(X.c).map(r=>r[1])),late=fs.readdirSync(path.join(ROOT,"docs/e/c")).map(f=>+f.slice(0,-5)).filter(c=>cik.has(c)).map(c=>[c,rd("c/"+c+".json").ev.filter(e=>e.k.startsWith("late"))]),
            only=(s,not)=>late.find(([c,ev])=>ev.length===1&&ev[0].st===s&&c!==not),two=[only("open"),only("closed")],none=two[0]&&only("open",two[0][0]),D=s=>Date.parse(s)/864e5,far="2099-01-04",acc=x=>x[1][0].a.split("/")[0];
          if(!two[0]||!two[1]||!none)odds.push("no late report to try the odds on");else{
            const O={read:X.read,asof:X.asof,test:{n:1234,ext:[51.5,52.5],long:[81.5,82.5]},rows:2,none:0,void:0,from:"2026-12-24",score:{},odds:{[acc(two[0])]:["2026-12-24",["2099-01-02",61,63,412],[far,87,88,409]],[acc(two[1])]:["2026-01-06",["2026-01-07",33,33,55,0],["2026-04-04",71,70,54,1]]}};
            li.late={rows:2,none:37,void:29,n:0,said:null,came:null,test:[1234,51.5,52.5]};li.ev.filter(r=>r[0]===two[0][0]&&li.kinds[r[1]].startsWith("late")).forEach(r=>r[5]=[D("2099-01-02")-D(li.base),61]);
            await q.route(/\/e\/late\.json/,r=>r.fulfill({json:O}));await q.route(/\/e\/list\.json/,r=>r.fulfill({json:li}));await h.goto("http://localhost:8791/");await h.waitForTimeout(500);
            odds.push(...(await h.evaluate(async([a,z,n,O,ka,kz])=>{const bad=[],t=T[document.documentElement.lang]||T.en,c=t.co,box=document.getElementById("tkr"),wait=async f=>{for(let i=0;i<80&&!f();i++)await new Promise(r=>setTimeout(r,50));return f()};await Promise.all([loadTk(),loadEi()]);
              const tk=k=>Object.keys(EI.c).find(x=>EI.c[x][1]===k),open=async([k,[e]])=>{tkGo(tk(k));const f=()=>[...box.querySelectorAll(".evr")].find(x=>x.textContent.includes(c.t[e.k])&&x.textContent.includes(fmt(e.on)));if(!await wait(f))return ["",""];const d=f(),s=d.querySelector("summary").textContent;d.open=true;await new Promise(r=>setTimeout(r,60));return [s,d.textContent]},say=(o,w)=>c.odd(fmt(o[0]),o.slice(1).map(x=>[fmt(x[0]),x[1],x[4]])).join("");
              for(const [x,o] of [[a,O.odds[ka]],[z,O.odds[kz]]]){const [s,all]=await open(x),[,p,u,m]=o[1],k=x[0];if(!s.includes(say(o)))bad.push(tk(k)+": the row does not say its odds");if(!all.includes(c.odw(String(m),u,Math.sign(p-u)))||!all.includes(c.odt("1,234",51.5,52.5)))bad.push(tk(k)+": the opened row does not say how the odds were counted and tested")}
              {const s=(await open(n))[1];if(!s||s.includes(c.odt("1,234",51.5,52.5)))bad.push(tk(n[0])+": not shown, or odds where none were written");const e=n[1][0];if(e.on>=O.from||!s.includes(c.od0(fmt(O.from)))||s.includes(c.odx)||!evRow(e,n[0],"S",null,{...O,from:e.on}).textContent.includes(c.odx))bad.push(tk(n[0])+": does not say why it has no odds")}
              location.hash="companies";const l=document.getElementById("lcos");await wait(()=>l.querySelector("a.hr"));l.querySelectorAll(".lsc")[0].querySelectorAll("button")[2].click();let m;for(let i=0;i<80&&(m=l.querySelector(".morebtn"));i++)m.click();
              const r=[...l.querySelectorAll("a.hr")],h=t.cl.od(fmt("2099-01-02"),61),w=r.filter(x=>x.textContent.includes(h));if(w.length!==1||!w[0].textContent.startsWith(tk(a[0])))bad.push("the list does not say the odds beside "+tk(a[0]));if(!l.textContent.includes(t.cl.odn(CL.late))||!l.querySelector('a[href$="late_forecasts.csv"]'))bad.push("the list does not say how the odds have done");const o=[...l.querySelectorAll("p")].find(x=>x.textContent.includes("1,234"));if(!o||!/\b37/.test(o.textContent)||!/\b29/.test(o.textContent))bad.push("the list does not say how many notices got no odds, or were void");
              if(document.documentElement.scrollWidth>375)bad.push("scrolls sideways");return bad},[two[0],two[1],none,O,acc(two[0]),acc(two[1])])).map(x=>loc+" "+x))}
          await q.close()}
        // the companies view of the Risks tab (scripts/company_feed.py), both languages: within four phone screens before "show more", the counts on
        // the chips and in week.json agree with the rows, every filter gives only what it names, a row opens that company in the ticker box
        if(u==="/"&&w===390){const q=await b.newContext({viewport:{width:375,height:812},locale:loc}),h=await q.newPage();h.on("pageerror",()=>errs++);await h.goto("http://localhost:8791/");await h.waitForTimeout(700);
          colist.push(...(await h.evaluate(async()=>{const bad=[],W=await (await fetch("e/week.json")).json(),L=await (await fetch("e/list.json")).json(),box=document.getElementById("lcos"),vis=e=>e.getBoundingClientRect().height>0,wait=ms=>new Promise(r=>setTimeout(r,ms)),num=e=>+e.querySelector("small").textContent;
            const line=document.getElementById("wkl");if(W.top?!vis(line)||!line.textContent.includes(clName(W.top[1]))||[W.new-W.named-1,W.named].some(n=>n&&!line.textContent.includes(String(n))):vis(line))bad.push("the home line does not name the newest company event and count the others");if(document.documentElement.scrollHeight>812*2)bad.push("home over 2 screens with the companies line");
            location.hash="companies";for(let i=0;i<60&&!box.querySelector("a.hr");i++)await wait(100);await wait(100);const rows=()=>[...box.querySelectorAll("a.hr")],chip=(g,i)=>box.querySelectorAll(".lsc")[g].querySelectorAll("button")[i];
            if(!rows().length)return [...bad,"no company rows"];if(W.top&&rows()[0].querySelector(".hm span").textContent.split(" · ")[0]!==W.top[0]||num(chip(0,0))!==W.new)bad.push("the home line and the first row or the count of the list differ");const H=document.documentElement.scrollHeight/812;if(H>4)bad.push("list "+H.toFixed(2)+" screens before show more");
            if(num(document.querySelectorAll("#lcv button")[1])!==W.open)bad.push("the switch and week.json count different companies");
            const all=()=>{let b;for(let i=0;i<80&&(b=box.querySelector(".morebtn"));i++)b.click();return rows()};
            {const op=L.ev.filter(e=>e[3]==="o"),lt=new Set(op.filter(e=>L.kinds[e[1]].startsWith("late")).map(e=>e[0])).size;if(box.querySelector("h2+p").textContent!==T[lang].cl.p(W.open,lt,fmt(L.asof)))bad.push("the first line counts open late reports and new auditors differently")}
            {const nj=T[lang].co.sn,only=a=>[...a.querySelectorAll(".evc")].every(e=>e.textContent.includes(nj)),R=(await (await fetch("e/rates.json")).json()).next,r=all(),f=box.querySelector(".cln");if(r.some(only)&&!r.every(only)&&!f)bad.push("no fold for the filings that are only named");
              if(f&&(f.open||r.some(a=>only(a)!==f.contains(a))))bad.push("the fold holds something else than the companies with nothing judged, or starts open");
              const say=[...box.querySelectorAll(".evp")].map(e=>e.textContent),kinds=new Set(L.ev.filter(e=>R[L.kinds[e[1]]]&&e[3]!=="c"&&dayN(L.base,L.asof)-e[2]<L.days).map(e=>L.kinds[e[1]]));if(new Set(say).size!==say.length||say.length<kinds.size)bad.push(`${say.length} lines about past cases for ${kinds.size} kinds, or one twice`)}
            for(const g of [0,1,2])for(const z of [0,1,2,3]){chip(0,g).click();chip(1,z).click();const n=num(chip(1,z)),r=all();if(r.length!==n)bad.push(`filter ${g}/${z}: ${r.length} rows, chip says ${n}`);
              const sz=["","L","M","S"][z],by=new Map(Object.values(L.co).map(c=>[c[0],c[2]]));if(sz&&r.some(a=>by.get(a.querySelector(".hm span").textContent.split(" · ")[0])!==sz))bad.push(`filter ${g}/${z}: a company of another size`)}
            chip(0,2).click();chip(1,0).click();const sel=box.querySelector("select");for(const o of [...sel.options].map(o=>[o.value,+o.textContent.split("· ").pop()])){const s2=box.querySelector("select");s2.value=o[0];s2.dispatchEvent(new Event("change"));if(all().length!==o[1])bad.push("kind "+o[0]+": "+rows().length+" rows, the menu says "+o[1])}
            {const s2=box.querySelector("select");s2.value="";s2.dispatchEvent(new Event("change"))}
            const sm=[...document.querySelectorAll("#lcv button,#lcos a,#lcos button,#lcos select")].filter(vis).filter(e=>e.getBoundingClientRect().height<44);if(sm.length)bad.push(sm.length+" tap targets under 44px: "+sm[0].textContent.slice(0,24));if(document.documentElement.scrollWidth>375)bad.push("scrolls sideways");
            const a=rows()[0],tk=a.querySelector(".hm span").textContent.split(" · ")[0];a.click();for(let i=0;i<60&&!document.querySelector("#tkr .evr");i++)await wait(100);if(location.hash.length>1||!document.querySelector("#tkr h2")||!document.querySelector("#tkr h2").textContent.startsWith(tk)||!document.querySelector("#tkr .evr"))bad.push(tk+": its row does not open the company");
            tkGo("");return bad})).map(x=>loc+" "+x));await q.close()}
        // the Risks list (stage 2 of the design of 2026-12-02), in both languages: the first view within four phone screens, eight rows until
        // "show all", cards already worsened first and then the nearest deadline, every open row with its deadline and both odds by name, no percentage standing alone;
        // the card score line shows only once a card question is scored, with the score and a link to the odds page;
        // and the home page still within two screens, with its tap targets, on a day both update notices show (the clock moved 8 days on)
        if(u==="/"&&w===390){const q=await b.newContext({viewport:{width:375,height:812},locale:loc}),h=await q.newPage();await h.goto("http://localhost:8791/#risks");await h.waitForTimeout(700);
          list.push(...(await h.evaluate(()=>{const bad=[],vis=e=>e.getBoundingClientRect().height>0,rows=()=>[...document.querySelectorAll("#events>button.hr")].filter(vis),sc=document.documentElement.scrollHeight/812;if(sc>4)bad.push("list is "+sc.toFixed(2)+" screens");
            const live=D.events.filter(e=>e.status!=="resolved"&&e.status!=="worsened").length,wn=D.events.filter(e=>e.status==="worsened").length,r=rows();if(r.length!==Math.min(8,D.events.length))bad.push(r.length+" rows at first, not 8");
            const ev=x=>D.events.find(e=>"ev-"+e.id===x.nextElementSibling.id),dl=e=>e.status==="resolved"?"9999":e.status==="worsened"?"0000":((e.forecasts||[]).slice(-1)[0]||{}).deadline||"9999";
            r.forEach((x,i)=>{const e=ev(x);if(e.status!=="resolved"&&(x.querySelectorAll(".hn b").length!==2||!x.querySelector(".hm span:last-child").textContent.trim()||x.querySelectorAll(".hn span").length<3))bad.push("row without deadline, both odds and conditions met: "+e.id);if(i&&dl(ev(r[i-1]))>dl(e))bad.push("not in deadline order at "+e.id);if(i<Math.min(wn,8)&&e.status!=="worsened")bad.push("a worsened card is not at the top; row "+(i+1)+" is "+e.id)});
            const T0=T[document.documentElement.lang]||T.en;[...document.querySelectorAll("main *")].filter(e=>!e.children.length&&vis(e)&&/^\d+(\.\d+)?%$/.test(e.textContent.trim())).forEach(e=>{const s=e.parentElement.textContent;if(!(s.startsWith(T0.pres)||s.startsWith(T0.pwor)))bad.push("a percentage without its name: "+s.slice(0,30))});
            if(!document.getElementById("lsum").textContent.includes(String(live)))bad.push("top line lacks the open count");if(wn&&!document.getElementById("lsum").textContent.includes(String(wn)))bad.push("top line lacks the worsened count");
            const F=(D.aids||{}).forecast_score||{},lc=document.getElementById("lcs");if(!!F.settled===lc.hidden)bad.push("card score line "+(lc.hidden?"missing after scoring":"shown before any scoring"));
            if(F.settled){if(!lc.textContent.includes(F.brier.toFixed(3))||!lc.querySelector('a[href="odds.html"]'))bad.push("card score line lacks the score or the odds link");if(!(F.cards_settled>=Math.ceil(F.settled/2)&&F.cards_settled<=F.settled))bad.push("card count does not fit the questions scored")}
            if(/not checked against prices|가격 대조 안 함/.test(document.getElementById("events").textContent))bad.push("a row says prices were not checked");
            const sm=[...document.querySelectorAll("main a,main button,main summary")].filter(vis).filter(e=>!(e.tagName==="A"&&getComputedStyle(e).display==="inline")&&e.getBoundingClientRect().height<44);if(sm.length)bad.push(sm.length+" tap targets under 44px: "+sm[0].textContent.slice(0,20));
            const mb=document.querySelector("#events .morebtn");if(D.events.length>8){if(!mb)bad.push("no show-all button");else{mb.click();if(rows().length!==D.events.length)bad.push("show all lists "+rows().length+" of "+D.events.length)}}
            if(document.getElementById("lsc").getBoundingClientRect().height>60)bad.push("chips wrap to a second row");document.querySelectorAll("#lsc button")[1].click();if(rows().some(x=>!ev(x).markets.includes("US")))bad.push("US chip lists a card outside the US");return bad})).map(x=>loc+" "+x));
          // the opened card (stage 3 of the design): every card, folds closed, within 2.5 phone screens; the three numbers and, where a card
          // has one, the alert link within one screen of the row; no more than six folds; ticker chips lead to that ticker on the home page
          // a settled card, resolved or not, keeps its result, what AFMX said and its own score; its row says what was written; a worsened card's worsening odds are labeled as what AFMX said
          await h.goto("http://localhost:8791/#risks");await h.reload();await h.waitForTimeout(600);
          await h.evaluate(()=>{document.querySelector("#events .morebtn")?.click();document.querySelector("#lsc button").click();document.querySelector("#events .morebtn")?.click();document.querySelectorAll("#events>button.hr").forEach(r=>r.click())});
          await h.waitForLoadState("networkidle").catch(()=>{});await h.waitForTimeout(500);
          card.push(...(await h.evaluate(()=>{const bad=[],vis=e=>e.getBoundingClientRect().height>0;
            document.querySelectorAll("#events>.det").forEach(d=>{const id=d.id.slice(3),e=D.events.find(x=>x.id===id),r=d.previousElementSibling,top=r.getBoundingClientRect().top,sc=d.getBoundingClientRect().height/812;
              if(!d.querySelector(":scope>.closebtn")){bad.push("did not open: "+id);return}if(sc>2.5)bad.push(id+" is "+sc.toFixed(2)+" screens");
              const g=d.querySelector(":scope>.c3"),c=d.querySelector(":scope>.cta2"),f=d.querySelectorAll(":scope>details").length;
              if(e.status!=="resolved"&&(e.forecasts||[]).length&&(!g||g.querySelectorAll("b").length!==3||g.getBoundingClientRect().bottom-top>812))bad.push(id+" lacks the three numbers on its first screen");
              {const oc=((e.forecasts||[]).slice(-1)[0]||{}).outcome||{},CS=(((D.aids||{}).forecast_score||{}).cards||{})[id];if(oc.resolved!=null&&oc.worsened!=null){if(!g||!g.querySelector(".c3set"))bad.push(id+" is settled but its opened card lacks the result");if(CS&&!(d.querySelector(".c1n")||{}).textContent?.includes(CS.afmx.toFixed(3)))bad.push(id+" is scored but its opened card lacks its own score");
                if(e.status==="resolved"&&!(r.querySelector(".hw")||{}).textContent?.includes(Math.round(e.forecasts.slice(-1)[0].p_resolved*100)+"%"))bad.push(id+" is settled but its row does not say what AFMX had written")}
                const T0=T[document.documentElement.lang]||T.en;if((e.status==="worsened"||oc.worsened!=null)&&g&&g.querySelector(":scope>div:last-child span")?.textContent!==T0.c3w[1])bad.push(id+" has worsened but its worsening odds read as live")}
              if(c&&c.getBoundingClientRect().bottom-top>812)bad.push(id+" alert link is below the first screen");if(f>6||f<4)bad.push(id+" has "+f+" folds");
              if(d.querySelectorAll(":scope>details[open]").length)bad.push(id+" opens with a fold open");
              const sm=[...d.querySelectorAll("a,button,summary")].filter(vis).filter(x=>!(x.tagName==="A"&&getComputedStyle(x).display==="inline")&&x.getBoundingClientRect().height<44);if(sm.length)bad.push(id+": "+sm.length+" tap targets under 44px: "+sm[0].textContent.slice(0,20))});
            const a=document.querySelector("#events .tkl a");if(!a)bad.push("no ticker chip on any card");else{const k=a.textContent;a.click();if(document.getElementById("tkq").value!==k)bad.push("ticker chip did not carry "+k+" to the home box");tkGo("")}return bad})).map(x=>loc+" "+x));
          await h.clock.setFixedTime(new Date(Date.now()+8*864e5));await h.goto("http://localhost:8791/");await h.reload();await h.waitForTimeout(700);
          list.push(...(await h.evaluate(()=>{const bad=[],vis=e=>e.getBoundingClientRect().height>0&&!e.closest(".hp"),sc=document.documentElement.scrollHeight/812,st=document.getElementById("stale");if(st.hidden)bad.push("no update notice 8 days on");if(sc>2)bad.push("home with update notices is "+sc.toFixed(2)+" screens");
            if(document.querySelector(".stale+.mbtn"))bad.push("update notice is cut short");
            const sm=[...document.querySelectorAll("a,button,input,summary")].filter(vis).filter(e=>e.getBoundingClientRect().height<44);if(sm.length)bad.push(sm.length+" tap targets under 44px on a notice day: "+sm[0].textContent.slice(0,20));
            const x=document.querySelector(".upx");if(x){const n=document.querySelectorAll("#upcoming a").length;x.click();if(document.querySelectorAll("#upcoming a").length<=n)bad.push("the more-dates button shows no more dates")}return bad})).map(x=>loc+" "+x));await q.close()}
        // day counts follow the reader's own calendar: for a date with no date the day before, half an hour past midnight in Seoul it
        // reads "today", and at 8 pm in New York the evening before it reads "in 1 day"
        if(u==="/"&&w===390)for(const [tz,off,back,want] of [["Asia/Seoul","+09:00",0,"today"],["America/New_York","-05:00",1,"in1"]]){const q=await b.newContext({viewport:{width:390,height:844},locale:loc,timezoneId:tz}),h=await q.newPage();
          const ds=[...new Set((D.aids.dates||[]).map(x=>x.date))].filter(d=>d>new Date(Date.now()+2*864e5).toISOString().slice(0,10)).sort(),prev=d=>new Date(Date.parse(d+"T12:00:00Z")-864e5).toISOString().slice(0,10),every=(D.aids.dates||[]).map(x=>x.date),first=ds.find(d=>!every.includes(prev(d)));
          if(!first){await q.close();continue}const at=new Date(first+(back?"T20:00:00":"T00:30:00")+off);if(back)at.setUTCDate(at.getUTCDate()-1);
          await h.clock.install({time:at});await h.goto("http://localhost:8791/");await h.waitForTimeout(600);
          list.push(...(await h.evaluate(([first,want])=>{const T0=T[document.documentElement.lang]||T.en,lab=want==="today"?T0.today:T0.ind(1);
            const all=[...document.querySelectorAll("#upcoming a.cd .w")].map(x=>x.textContent);return all.length&&all[0].endsWith(lab)?[]:["first date "+first+" does not read '"+lab+"' on the reader's clock: "+(all[0]||"none")]},[first,want])).map(x=>loc+" "+tz+" "+x));await q.close()}
        if(u==="/#risks"&&w===390){await p.evaluate(()=>{document.querySelector("#events .morebtn")?.click();document.querySelectorAll("#events button.hr").forEach(r=>r.click())});await p.waitForLoadState("networkidle").catch(()=>{});await p.waitForTimeout(300);  // card details arrive when opened
          const empty=await p.evaluate(()=>[...document.querySelectorAll("#events .det")].filter(d=>!d.querySelector(".closebtn")).length);if(empty)kbd.push(empty+" cards did not open");
          }
        if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))scroll++;
        if(w===390){const r=await p.evaluate(()=>{document.querySelectorAll(".det").forEach(d=>d.hidden=false);document.querySelectorAll("details").forEach(d=>d.open=true);
          const P=s=>s.match(/[\d.]+/g).map(Number),L=c=>{const a=c.map(v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*a[0]+.7152*a[1]+.0722*a[2]};
          const root=P(getComputedStyle(document.body).backgroundColor).slice(0,3);
          const bgOf=el=>{for(let e=el;e;e=e.parentElement){const c=P(getComputedStyle(e).backgroundColor);if(c.length<4||c[3]>.99)return c.slice(0,3);if(c[3]>0)return c.slice(0,3).map((v,i)=>v*c[3]+root[i]*(1-c[3]))}return root};
          const low=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
          while(n=w.nextNode()){const t=n.textContent.trim(),el=n.parentElement;if(!t||!el.offsetParent)continue;const cs=getComputedStyle(el),bg=bgOf(el);let fg=P(cs.color);if(fg.length>3&&fg[3]<1)fg=fg.slice(0,3).map((v,i)=>v*fg[3]+bg[i]*(1-fg[3]));fg=fg.slice(0,3);
            const a=L(fg),b=L(bg),cr=(Math.max(a,b)+.05)/(Math.min(a,b)+.05),sz=parseFloat(cs.fontSize),big=sz>=24||(sz>=18.66&&+cs.fontWeight>=700);if(cr<(big?3:4.5))low.push(cr.toFixed(2)+" "+t.slice(0,24))}
          const kb=[];document.querySelectorAll("[aria-expanded]").forEach(e=>{if(e.tabIndex<0)kb.push("row not focusable")});
          document.querySelectorAll("input,select").forEach(i=>{if(!(i.labels&&i.labels.length)&&!i.getAttribute("aria-label"))kb.push("no label: "+i.id)});
          document.querySelectorAll("button").forEach(x=>{if(!x.textContent.trim()&&!x.getAttribute("aria-label"))kb.push("unnamed button")});
          document.querySelectorAll("img:not([alt])").forEach(()=>kb.push("image without alt"));document.querySelectorAll("#tabs a").forEach(x=>{if(x.getBoundingClientRect().height<44)kb.push("tab too small to tap")});if(document.querySelector("#tabs")&&document.querySelectorAll("#tabs a[aria-current=page]").length!==(location.hash==="#method"?0:1))kb.push("current tab not marked");if(!document.documentElement.lang)kb.push("no page language");if(document.querySelector("#tabs")){const h1=[...document.querySelectorAll("h1")].filter(h=>h.getClientRects().length&&h.textContent.trim()).length;if(h1!==1)kb.push(h1+" page headings (h1)");if(!document.querySelector("a.skip"))kb.push("no skip link");[...document.querySelectorAll("main a,main button,main select,main input,main summary,.bar a,.lang button")].filter(e=>e.getClientRects().length&&!(e.tagName==="A"&&getComputedStyle(e).display==="inline")&&e.getBoundingClientRect().height<44).forEach(e=>kb.push("small tap target: "+(e.textContent||e.id).trim().slice(0,20)))}
          return {low,kb}});lowc.push(...r.low.map(x=>u+" "+x));kbd.push(...r.kb.map(x=>u+" "+x))}
        for(const h of await p.evaluate(()=>[...document.querySelectorAll("a[href]")].map(a=>a.getAttribute("href")).filter(h=>!/^(https?:|mailto:|#)/.test(h)))){
          const r=await p.request.get(new URL(h,"http://localhost:8791"+u).href);if(!r.ok())broken.push(u+" -> "+h)}}
      if(w===390&&loc==="ko-KR"){await p.goto("http://localhost:8791/");await p.waitForTimeout(400);
        missing=await p.evaluate(async()=>{await Promise.all([loadT("en"),loadT("ko")]);const f=(o,pre="")=>Object.entries(o).flatMap(([k,v])=>v&&typeof v==="object"&&!Array.isArray(v)?f(v,pre+k+"."):[pre+k]);const a=new Set(f(T.en)),k=new Set(f(T.ko));return [...a].filter(x=>!k.has(x)).map(x=>"ko:"+x).concat([...k].filter(x=>!a.has(x)&&!x.startsWith("comp.")).map(x=>"en:"+x))}).catch(()=>["could not read strings"]);
      }
      // the signup page and the common frame (stage 4 of the design of 2026-12-02), on a 375 x 812 phone in this language: the email field,
      // the button and the "not built yet, no payment" line on the first screen; two required fields; the page within two screens with its
      // folds closed; no tap target under 44px with every fold open; a ticker from the home page arrives filled in; the six menu items fit
      // without sideways scrolling; the footer within 160px (the FRED notice stays unfolded on every tab, as its terms ask), its other
      // data sources folded except on the Market tab
      if(w===390){const sc=await b.newContext({viewport:{width:375,height:812},locale:loc}),s=await sc.newPage();s.on("pageerror",()=>errs++);
        await s.goto("http://localhost:8791/alerts.html?tk=NVDA");await s.waitForLoadState("networkidle").catch(()=>{});await s.waitForTimeout(400);
        sign.push(...(await s.evaluate(()=>{const bad=[],bot=e=>e?e.getBoundingClientRect().bottom+scrollY:1e9;
          for(const [k,e] of [["email field",document.getElementById("em")],["button",document.querySelector("#wf .btn")],["no-payment line",document.querySelector("#wf .nb")]])if(bot(e)>812)bad.push(k+" below the first screen ("+Math.round(bot(e))+"px)");
          const rq=document.querySelectorAll("#wf [required]").length;if(rq!==2)bad.push(rq+" required fields, not 2");
          const sh=document.documentElement.scrollHeight/812;if(sh>2)bad.push("page is "+sh.toFixed(2)+" screens with folds closed");
          if(document.getElementById("tk").value!=="NVDA"||!document.getElementById("pkn").textContent)bad.push("ticker from the home page not carried over");
          document.querySelectorAll("main details").forEach(d=>{d.hidden=false;d.open=true});
          const vis=e=>{const r=e.getBoundingClientRect();return r.height>0&&r.width>0};
          const sm=[...document.querySelectorAll("main a,main button,main summary,main select,main input")].filter(vis).filter(e=>!(e.tagName==="A"&&getComputedStyle(e).display==="inline")&&!e.closest(".hp")&&!(e.tagName==="INPUT"&&e.closest("label")&&e.closest("label").getBoundingClientRect().height>=44)).filter(e=>e.getBoundingClientRect().height<44);
          if(sm.length)bad.push(sm.length+" tap targets under 44px with folds open: "+(sm[0].textContent||sm[0].id).trim().slice(0,20));return bad})).map(x=>loc+" signup: "+x));
        for(const h of ["/","/#record"]){await s.goto("http://localhost:8791"+h);await s.reload();await s.waitForTimeout(600);
          sign.push(...(await s.evaluate(rec=>{const bad=[],n=document.querySelector("#tabs .wrap"),f=document.querySelector("footer"),d=document.getElementById("footd");
            if(n.scrollWidth>n.clientWidth)bad.push("menu scrolls sideways");if(!rec&&f.getBoundingClientRect().height>160)bad.push("footer "+Math.round(f.getBoundingClientRect().height)+"px");const f1=f.querySelector(".f1");if(!f1||!/FRED/.test(f1.textContent)||f1.closest("details"))bad.push("FRED notice not on the unfolded footer line");
            if(!d||d.open!==rec)bad.push("data sources "+(rec?"folded on the Market tab":"open off the Market tab"));return bad},h==="/#record")).map(x=>loc+" "+h+": "+x))}
        // the other tabs (stage 5): text in a grey colour at most 40% of what shows, and the tab's content (above the footer, whose notices
        // are fixed) within 2.5 phone screens; Method is a reference page and is left out of the length bar
        for(const h of ["risks","sectors","past","record","method"]){await s.goto("http://localhost:8791/#"+h);await s.reload();await s.waitForLoadState("networkidle").catch(()=>{});await s.waitForTimeout(500);
          tabs5.push(...(await s.evaluate(h=>{const bad=[],main=document.querySelector("main"),fg=getComputedStyle(document.body).color;let all=0,grey=0;const w=document.createTreeWalker(main,NodeFilter.SHOW_TEXT);let n;
            while(n=w.nextNode()){const x=n.textContent.trim(),el=n.parentElement;if(!x||!el.offsetParent||!el.getBoundingClientRect().height)continue;all+=x.length;if(getComputedStyle(el).color!==fg&&!el.closest("a"))grey+=x.length}
            const g=Math.round(100*grey/Math.max(1,all)),sc=(main.getBoundingClientRect().bottom+scrollY)/812;if(g>40)bad.push(g+"% grey text");if(h!=="method"&&sc>2.5)bad.push(sc.toFixed(2)+" screens");return bad},h)).map(x=>loc+" #"+h+": "+x))
          // the Market tab's history (2026-12-16): a level reads against the cells of the rule the record was made under, as the live
          // card does (v4: 2, not 3); every record names its score with its rule; a record whose state stayed up although that day's
          // score pointed lower says why
          if(h==="record")hist.push(...(await s.evaluate(([A,R,lg])=>{const bad=[],t=T[lg],L=["Low","Moderate","High","Extreme"],rows=[...document.querySelectorAll("#alerts .row")];
            if(rows.length!==A.length)bad.push(rows.length+" rows for "+A.length+" records");
            if(!R.cells||A.some(a=>!R.cells[a.rule_version]))bad.push("a record's rule has no cell counts");if(R.cells&&R.cells[R.version]&&Object.keys(R.cuts).some(k=>R.cells[R.version][k]!==R.cuts[k].length))bad.push("cell counts of rule "+R.version+" differ from its cuts");
            const su=rows.map(r=>[...r.querySelectorAll(".su")].map(e=>e.textContent));const ti=rows.map(r=>(r.querySelector(".ti")||{}).textContent||"");let held=0;
            A.forEach(a=>{const cur=a.rule_version===R.version,line=t.hsc(a.score,a.rule_version);
              if(!ti.some(x=>x.endsWith(line)))bad.push("no score with its rule for the record of "+a.issued_at_utc.slice(0,10));
              if(cur){let k=-1;R.states.forEach((x,i)=>{if(a.score>=x.min_score)k=i});if(k>=0&&k<R.states.findIndex(x=>x.name===a.state))held++;
                a.changes.filter(c=>R.cuts[c.what]).forEach(c=>{const n=R.cells[a.rule_version][c.what],w=t.stepn(L.indexOf(c.from),n)+" → "+t.stepn(L.indexOf(c.to),n);if(!su.some(x=>x.some(y=>y.includes(w))))bad.push("level change of "+a.issued_at_utc.slice(0,10)+" not read as "+w)})}});
            const hl=document.querySelectorAll("#alerts .hsc").length;if(hl!==held)bad.push(hl+" step-down lines, expected "+held);return bad},[D.alerts,D.rule,loc.slice(0,2)])).map(x=>loc+" #record history: "+x))}
        await sc.close()}
      await c.close()}
  }finally{await b.close();srv.kill()}
  add("screen","no_script_errors",errs===0,`${errs} errors`,"0");
  add("screen","risk_list",list.length===0,`${list.length} problems${list.length?": "+list.slice(0,3).join("; "):""}`,"0 (Risks list within 4 phone screens, 8 rows first, worsened cards then deadline order, both odds named on every row; home within 2 screens on a notice day)");
  add("screen","open_card",card.length===0,`${card.length} problems${card.length?": "+card.slice(0,3).join("; "):""}`,"0 (every opened card within 2.5 phone screens with folds closed; numbers and alert link on its first screen; six folds at most)");
  add("screen","other_tabs",tabs5.length===0,`${tabs5.length} problems${tabs5.length?": "+tabs5.slice(0,3).join("; "):""}`,"0 (Risks, Sectors, Cases, Market and Method: grey text 40% or less of what shows; each tab but Method within 2.5 phone screens above the footer, 375 x 812)");
  add("screen","market_history",hist.length===0,`${hist.length} problems${hist.length?": "+hist.slice(0,3).join("; "):""}`,"0 (each Market history record: levels read against the cells of the rule it was made under, its score named with its rule, and why the state stayed up when that day's score pointed lower)");
  add("screen","signup_and_frame",sign.length===0,`${sign.length} problems${sign.length?": "+sign.slice(0,3).join("; "):""}`,"0 (signup: email field, button and no-payment line on the first 375 x 812 screen, 2 required fields, within 2 screens with folds closed, no tap target under 44px; menu fits; footer within 160px with the FRED notice unfolded, data sources open only on Market)");
  add("screen","home_entrance",home.length===0,`${home.length} problems${home.length?": "+home.slice(0,3).join("; "):""}`,"0 (ticker box on the first phone screen, home within 2 screens, one email field, every named ticker gives its cards, the opened filings fold has 44px tap targets)");
  add("screen","company_events",coev.length===0,`${coev.length} problems${coev.length?": "+coev.slice(0,3).join("; "):""}`,"0 (100 covered tickers by a fixed seed and the 3 with most events, English and Korean: a dated fact about the company itself, as many event rows as the index says, an SEC link in every opened row, 44px tap targets; a later amended 8-K named by day and linked; the three kinds that failed the reading test named as not checked, with the SEC's own list; a foreign filer named as not covered)");
  add("screen","late_odds",odds.length===0,`${odds.length} problems${odds.length?": "+odds.slice(0,3).join("; "):""}`,"0 (on made-up rows, English and Korean: a late report says the odds we wrote, with their dates and the day of writing, how they were counted and tested, and what came once a date has passed; none where none were written; the list says them too, and how they have done so far)");
  add("screen","companies_list",colist.length===0,`${colist.length} problems${colist.length?": "+colist.slice(0,3).join("; "):""}`,"0 (companies on the Risks tab within 4 phone screens before show more; companies with nothing judged only in their fold; what followed past cases once for each kind and size; rows, chips, menu and week.json agree for every time, size and kind; a row opens the company; the home line names the first row and counts the others, and home stays within 2 screens)");
  add("screen","saved_tickers",mine.length===0,`${mine.length} problems${mine.length?": "+mine.slice(0,3).join("; "):""}`,"0 (scripts/my_check.js: a year of visits replayed over every company, each event new exactly once; several tickers typed at once; what is new on top, home within 2 screens with 10 saved tickers; nothing of it loaded on a first visit; the alert mails say what the page says)");
  add("screen","no_sideways_scroll",scroll===0,`${scroll} pages scroll sideways`,"0");
  add("screen","internal_links",broken.length===0,`${broken.length} broken${broken.length?": "+[...new Set(broken)].slice(0,3).join(", "):""}`,"0 (links inside the site; outside links are not checked)");
  add("screen","text_contrast",lowc.length===0,`${lowc.length} texts below the AA contrast ratio${lowc.length?": "+[...new Set(lowc)].slice(0,3).join("; "):""}`,"0 (4.5:1 for normal text, 3:1 for large)");
  add("screen","keyboard_and_labels",kbd.length===0,`${kbd.length} problems${kbd.length?": "+[...new Set(kbd)].slice(0,3).join("; "):""}`,"0 (every card opens by keyboard; inputs, buttons and images are named)");
  add("screen","two_languages_match",missing.length===0,`${missing.length} strings missing${missing.length?": "+missing.slice(0,5).join(", "):""}`,"0");
  const size=f=>fs.statSync(path.join(ROOT,"docs",f)).size,sum=fs_=>Math.round(fs_.reduce((a,f)=>a+size(f),0)/1024),ls=d=>fs.readdirSync(path.join(ROOT,"docs",d)).map(f=>d+"/"+f);
  const kb=sum(["index.html","t.en.js","data.json"]),kbKo=sum(["index.html","t.ko.js","data.json","ko.json"]),en=f=>!/\.ko\.json$/.test(f);
  const allEn=sum(["index.html","t.en.js","data.json",...ls("cards").filter(en),...ls("tabs").filter(en)]),allKo=sum(["index.html","t.ko.js","data.json","ko.json",...ls("cards"),...ls("tabs").filter(f=>!en(f))]);
  add("screen","page_weight",kb<=300&&kbKo<=300,`first screen ${kb} KB in English, ${kbKo} KB in Korean; with every card and tab opened ${allEn} KB and ${allKo} KB`,"300 KB or less on the first screen, in both languages");
  const rep={checked_at_utc:new Date().toISOString().slice(0,16)+"Z",passed:out.filter(x=>x.pass).length,total:out.length,checks:out,
    not_automated:["numbers on cards checked against sources","each resolution condition decidable by one public fact","accessibility contrast and keyboard","friends' feedback bars"]};
  fs.mkdirSync(path.join(ROOT,"quality"),{recursive:true});fs.writeFileSync(path.join(ROOT,"quality/report.json"),JSON.stringify(rep,null,1)+"\n");
  for(const x of out)console.log((x.pass?"PASS ":"FAIL ")+x.area+"/"+x.id+": "+x.now+"  [bar: "+x.bar+"]");
  console.log(`${rep.passed}/${rep.total} automated checks pass`);
})();
