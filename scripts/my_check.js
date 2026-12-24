#!/usr/bin/env node
// Checks the saved tickers (docs/my.js). Part of scripts/quality_check.js; on its own: node scripts/my_check.js
//
// 1. A replay of the events on the page: readers save every company once in each of four rounds, on some day of the last year, and come back
//    after 1 to 12 days, sometimes twice in one visit, sometimes for a moment only, sometimes without opening "N more". What comes up as new
//    has to be exactly what the page held and the reader had not been shown: nothing missed, nothing twice. The list of what was shown is
//    kept here, apart from the record the page keeps.
// 2. The page itself on a 375 x 812 phone, in English and in Korean.
// 3. The alert mails (scripts/mail_build.js) say of an event what the page says: every sentence, quote and link of a mail stands in its row.
const fs=require("fs"),path=require("path"),mail=require("./mail_build.js");
const VISIT=5*36e5;   // longer than the four hours after which a page load is a new visit

// runs in the page
const replay=async()=>{await loadMy();await myLoad();const bad=[],M=myM,H=36e5,end=Date.parse(M.asof+"T00:00:00Z")/864e5;let seed=20261223,shown=0,looks=0;
  const rnd=n=>{seed=(seed*1103515245+12345)%2147483648;return Math.floor(seed/2147483648*n)},copy=r=>JSON.parse(JSON.stringify(r));
  // the page as it stood at the end of day d
  const table=d=>({kinds:M.kinds,c:Object.fromEntries(Object.entries(M.c).map(([k,v])=>[k,v.filter(r=>r[1]<=d).map(r=>r.length>3&&r[3]>d?[r[0],r[1],"o"]:r)]))});
  const cards=d=>D.events.filter(e=>((e.forecasts||[])[0]||{}).written_on<=myDay(d)).map(e=>({...e,chg:(e.chg||[]).filter(c=>c[0]<=myDay(d))}));
  const key=x=>x.card?x.card+"#"+x.i:[x.cik,x.k,x.on,x.st].join(),ciks=Object.keys(M.c).map(Number),named=Object.keys(myN.x),readers=Math.ceil(ciks.length/27);
  for(let who=0;who<readers*4;who++){
    if(who%readers===0)for(let i=ciks.length-1;i>0;i--){const j=rnd(i+1);[ciks[i],ciks[j]]=[ciks[j],ciks[i]]}
    const all=ciks.slice(who%readers*27,who%readers*27+27).map(c=>["C"+c,c]);for(let i=0;i<3;i++)all.push([named[rnd(named.length)],0]);for(let i=all.length-1;i>0;i--){const j=rnd(i+1);[all[i],all[j]]=[all[j],all[i]]}
    // known: what earlier visits have shown, and what was old when its ticker was saved
    let d=end-20-rnd(300),r={t:{}};const known=new Set();
    const save=(list,ms)=>{const t=Object.fromEntries(list.filter(([k])=>!(k in r.t))),now=myNow(t,table(d),myN,cards(d)),v=r.b?myStep(r,ms):{day:""},cut=v.day?myBack(v.day,1):myBack(myDay(d),MYDAYS);
      const had=new Set(r.b?myNow(r.t,table(d),myN,cards(d)).items.map(key):[]);now.items.forEach(x=>{if(x.day<=cut&&!had.has(key(x)))known.add(key(x))});r=copy(myAdd(r,t,now,ms,myDay(d)))};
    const look=(ms,visit)=>{looks++;const now=myNow(r.t,table(d),myN,cards(d)),base=myStep(r,ms),fresh=myNew(now.items,base.s),rows=myRows(fresh),top=rnd(4)||rows.length<=MYROWS?rows.length:MYROWS-1;
      // of a card that is new to the reader, only the card itself
      const want=new Set(now.items.filter(x=>!known.has(key(x))&&!(x.card&&x.i>=0&&!known.has(x.card+"#-1"))).map(key)),got=new Set(fresh.map(key));
      want.forEach(k=>got.has(k)||bad.push("missed "+k+" on "+myDay(d)));got.forEach(k=>want.has(k)||bad.push("again "+k+" on "+myDay(d)));if(rows.reduce((s,x)=>s+x.n,0)!==fresh.length)bad.push("rows do not add up on "+myDay(d));
      if(rnd(10)<1)return;
      myHide(now.seen,rows.slice(top),fresh,r.b);r=copy(myDone(r,base,now.seen,ms,myDay(d)));const on=new Set(rows.slice(0,top).map(x=>x.k));
      fresh.filter(x=>on.has(x.card||x.cik)).forEach(x=>{visit.add(key(x));if(x.card&&x.i<0)now.items.filter(y=>y.card===x.card).forEach(y=>visit.add(key(y)))})};
    for(let ms=d*864e5+12*H,n=0;d<=end;n++){const visit=new Set();if(!n)save(all.slice(0,16),ms);look(ms,visit);if(rnd(3)<1)look(ms+H,visit);if(n===2){save(all.slice(16),ms+2*H);look(ms+2*H,visit)}
      shown+=visit.size;visit.forEach(k=>known.add(k));const gap=1+rnd(12);d+=gap;ms+=gap*24*H}}
  if(shown<1000)bad.push("the replay showed only "+shown+" events");return bad.length>3?[...bad.slice(0,3),(bad.length-3)+" more in the replay"]:bad};

// a record as the page keeps it, for ten tickers of which `n` have news since a visit six days ago: the newest event of each is taken out of the marks
const record=async n=>{await loadMy();await Promise.all([loadTk(),loadEi(),myLoad()]);const by=new Map(Object.entries(EI.c).map(([k,r])=>[r[1],k])),mine=[...Object.keys(myM.c).map(Number).filter(c=>by.has(c)).sort((a,b)=>myM.c[b].length-myM.c[a].length||a-b).slice(0,n),...["AAPL","KO","JPM","XOM","HD","WMT","BRK-B","COST","PG","CAT"].map(k=>EI.c[k][1])].slice(0,9);
  const t=Object.fromEntries(mine.map(c=>[by.get(c),c]));t[Object.keys(EI.f)[0]]=-1;const now=myNow(t,myM,myN,D.events),b=now.seen;mine.slice(0,n).forEach(c=>{b.c[c]=b.c[c].slice(1)});const nil={c:{},e:{}};
  return {t,a:nil,ad:"",b,bd:myBack(LD(),6),at:Date.now()-6*864e5}};

// the events of the mails beside their rows in the ticker box
const sameAsMail=async rows=>{await Promise.all([loadTk(),loadEi()]);const [RT,LO]=await Promise.all([eiJ("rates.json"),eiJ("late.json")]),bad=[];
  for(const x of rows){const cik=parseInt(x.id),e=(await eiJ("c/"+cik+".json")).ev.find(e=>cik+e.k+"@"+e.on+e.st[0]===x.id);if(!e){bad.push(x.id+" is not on the page");continue}
    openS.add("ev:"+cik+e.k+e.on);const d=evRow(e,cik,EI.c[x.tk[0]][3],RT,LO),says=d.textContent;
    [...x.h.split(" · "),...x.l,...(x.q?[x.q]:[])].filter(s=>!says.includes(s)).forEach(s=>bad.push(x.id+': only the mail says "'+s+'"'));if(![...d.querySelectorAll("a")].some(a=>a.href===x.u))bad.push(x.id+": the mail's link is not on the page")}
  return bad.length>3?[...bad.slice(0,3),(bad.length-3)+" more"]:bad};

async function savedTickers(browser,base){
  const events=mail.events(mail.load()).filter(x=>!/@\S+n$/.test(x.id));
  const bad=[];
  await Promise.all(["en-US","ko-KR"].map(async loc=>{
    const say=(where,l)=>bad.push(...l.map(x=>loc+" "+where+": "+x)),open=async(at="/",before)=>{const c=await browser.newContext({viewport:{width:375,height:812},locale:loc}),p=await c.newPage();p.seen=[];p.on("pageerror",e=>bad.push(loc+" script error: "+e.message.slice(0,80)));p.on("request",r=>p.seen.push(new URL(r.url()).pathname));
      if(before)await before(p,c);await p.goto(base+at);await p.waitForTimeout(700);return p},shut=p=>p.context().close();
    const small=()=>{const l=[...document.querySelectorAll("#my a,#my button,#tkr a,#tkr button")].filter(e=>e.getBoundingClientRect().height>0&&e.getBoundingClientRect().height<44);return [...(l.length?[l.length+" tap targets under 44px: "+l[0].textContent.slice(0,20)]:[]),...(document.documentElement.scrollWidth>375?["scrolls sideways"]:[])]};
    // a first visit loads none of it; several tickers typed at once are found by ticker or name, a word that is none is named; one tap saves them
    let p=await open();
    {const l=p.seen.filter(u=>/my\.js|events\.json|named\.json/.test(u));if(l.length)say("first visit",["loads "+l.join(", ")])}
    say("mails",await p.evaluate(sameAsMail,events.map(x=>({...x,...x[loc.slice(0,2)]}))));
    if(loc==="en-US"){say("replay",await p.evaluate(replay));say("texts",await p.evaluate(()=>{const f=o=>Object.keys(o).sort().join();return f(MYT.en)===f(MYT.ko)?[]:["English and Korean differ"]}))}
    await p.fill("#tkq","apple, DRVN; brk.b, nvda tsm, zzzz");await p.click("#tkf button");await p.waitForSelector(".myb").catch(()=>{});
    say("list",await p.evaluate(()=>{const k=[...document.querySelectorAll("#tkr .myr b")].map(x=>x.textContent).join();return [...(k==="AAPL,DRVN,BRK-B,NVDA,TSM"?[]:["rows are "+k]),...(/zzzz/i.test((document.querySelector("#tkr .say")||{}).textContent)?[]:["the word that is no ticker is not named"])]}));say("list",await p.evaluate(small));
    await p.click(".myb");await p.waitForSelector("#my .myc button");
    say("saved",await p.evaluate(()=>{const b=[...document.querySelectorAll("#my .myc button")],r=JSON.parse(localStorage.getItem("my")||"{}"),y=e=>e.getBoundingClientRect().top;return [...(b.length===5&&Object.keys(r.t||{}).length===5?[]:["5 tickers saved, "+b.length+" shown"]),...(b.some(x=>x.textContent.includes(MYT[lang].off)&&x.textContent.startsWith("TSM"))?[]:["the foreign filer is not marked as not checked"]),...(y(document.getElementById("my"))<y(document.getElementById("tkf"))?[]:["the saved tickers are not on top"]),
      // an open event of the company and a risk card that names it are counted apart, the same as in the rows below
      ...[...document.querySelectorAll("#tkr .myr")].flatMap(e=>{const t=MYT[lang],k=e.querySelector("b").textContent,row=e.querySelector("small").textContent.split(" · "),chip=((b.find(x=>x.firstChild.textContent===k)||e).querySelector("small")||{textContent:""}).textContent.split(" · ").filter(Boolean),
        num=(f,l)=>[...Array(99).keys()].find(n=>n&&l.includes(f(n)))||0;return num(t.ev,row)===num(t.open,chip)&&num(t.cards,row)===num(t.onc,chip)?[]:[k+' says "'+chip.join(" · ")+'" on top and "'+row.join(" · ")+'" below']})]}));
    // the button beside one ticker's name takes it out again; without tickers the page is the ordinary one
    say("take out",await p.evaluate(async()=>{const w=ms=>new Promise(r=>setTimeout(r,ms)),l=[];for(const k of ["AAPL","DRVN","BRK-B","NVDA","TSM"]){tkGo(k);for(let i=0;i<40&&!document.querySelector("#tkr .mys");i++)await w(50);const b=document.querySelector("#tkr .mys");if(!b||b.getAttribute("aria-pressed")!=="true"){l.push(k+" has no button that says saved");continue}b.click();if(b.getAttribute("aria-pressed")!=="false")l.push(k+" stays saved after a tap")}
      if(!document.getElementById("my").hidden||document.getElementById("hh").textContent!==T[lang].h1||!document.querySelector(".tkc").getBoundingClientRect().height)l.push("the page does not go back to the ordinary one");
      document.querySelector("#tkr .mys").click();for(let i=0;i<40&&document.getElementById("my").hidden;i++)await w(50);if(document.getElementById("my").hidden)l.push("a tap on the button does not save");return l}));await shut(p);
    // back after six days: what is new comes first, home stays within two screens, a row opens the company, and four seconds later it counts as shown
    for(const n of [0,3,5]){p=await open();const r=await p.evaluate(record,n);await shut(p);
      p=await open("/",async(q,c)=>c.addInitScript(r=>{if(!localStorage.getItem("my"))localStorage.setItem("my",r)},JSON.stringify(r)));await p.waitForSelector("#my .myc button").catch(()=>{});await p.waitForTimeout(300);
      say(n+" new",await p.evaluate(n=>{const l=[],h=document.getElementById("hh").textContent,rows=document.querySelectorAll("#my .myr").length,sc=document.documentElement.scrollHeight/812,want=n>3?2:n,m=document.querySelector("#my .morebtn");
        if(!h.startsWith(MYT[lang].new(n)))l.push('the heading says "'+h+'"');if(rows!==want)l.push(rows+" rows, not "+want);if(!!m!==n>3||m&&!m.textContent.includes(String(n-2)))l.push("the rest is not counted");if(sc>2)l.push("home is "+sc.toFixed(2)+" screens");return l},n));say(n+" new",await p.evaluate(small));
      if(n===3)say("row",await p.evaluate(async()=>{const a=document.querySelector("#my .myr"),k=a.querySelector("b").textContent.split(",")[0];a.click();for(let i=0;i<40&&!document.querySelector("#tkr .evs");i++)await new Promise(r=>setTimeout(r,50));return (document.querySelector("#tkr h2")||{textContent:""}).textContent.startsWith(k)?[]:[k+": its row does not open the company"]}));
      if(n){await p.waitForTimeout(4300);const left=await p.evaluate(async ms=>{const r=JSON.parse(localStorage.getItem("my"));r.at-=ms;localStorage.setItem("my",JSON.stringify(r));return r.at},VISIT);
        await p.reload();await p.waitForTimeout(1200);const h=await p.evaluate(()=>document.getElementById("hh").textContent),want=await p.evaluate(n=>MYT[lang].new(n),n>3?n-2:0);if(!left||!h.startsWith(want))say(n+" new, next visit",['the heading says "'+h+'", not "'+want+'"'])}
      if(n===3){// the list's own link on another device, and the waitlist form filled in from the list
        const u=await p.evaluate(()=>{document.querySelector("#my .myl button").click();return document.querySelector("#my code").textContent});const q=await open("/"+u.slice(u.indexOf("#")));await q.waitForSelector(".myb").catch(()=>{});say("link",await q.evaluate(()=>{const k=document.querySelectorAll("#tkr .myr").length;return k===10?[]:["the link gives "+k+" tickers, not 10"]}));await shut(q);
        await p.goto(base+"/alerts.html?my=1");await p.waitForTimeout(400);say("waitlist",await p.evaluate(()=>{const v=document.getElementById("tk").value.split(", ").length;return v===10&&document.getElementById("pick").open?[]:["the form holds "+v+" of the 10 tickers"+(document.getElementById("pick").open?"":", folded away")]}))}
      await shut(p);
      // when the events cannot be loaded the page says so, and does not say that nothing is new
      if(!n){p=await open("/",async(q,c)=>{await c.addInitScript(r=>localStorage.setItem("my",r),JSON.stringify(r));await q.route("**/e/events.json*",x=>x.abort())});await p.waitForTimeout(500);say("no events file",await p.evaluate(()=>document.getElementById("hh").textContent===MYT[lang].h&&document.querySelector("#my .stale")?[]:["the page does not say that something may be missing"]));await shut(p)}}
    // a browser that keeps nothing: the reader is told
    p=await open("/",async(q,c)=>c.addInitScript(()=>{Storage.prototype.setItem=()=>{throw new Error("full")}}));await p.evaluate(()=>tkGo("DRVN"));await p.waitForSelector("#tkr .mys");await p.click("#tkr .mys");await p.waitForTimeout(500);say("no storage",await p.evaluate(()=>document.querySelector("#tkr").textContent.includes(MYT[lang].no)?[]:["the reader is not told that the list will be lost"]));await shut(p)}));
  return bad}
module.exports={savedTickers};

if(require.main===module)(async()=>{
  const {chromium}=require("playwright"),http=require("http"),DOCS=path.resolve(__dirname,"../docs"),type={".html":"text/html; charset=utf-8",".js":"text/javascript",".json":"application/json"};
  const srv=http.createServer((q,r)=>{let f=path.join(DOCS,path.normalize(decodeURIComponent(q.url.split("?")[0])));if(fs.existsSync(f)&&fs.statSync(f).isDirectory())f=path.join(f,"index.html");if(!fs.existsSync(f)){r.writeHead(404);return r.end()}r.writeHead(200,{"content-type":type[path.extname(f)]||"text/plain"});fs.createReadStream(f).pipe(r)});
  await new Promise(r=>srv.listen(0,"127.0.0.1",r));const b=await chromium.launch(),bad=await savedTickers(b,"http://127.0.0.1:"+srv.address().port).finally(()=>{b.close();srv.close()});
  bad.forEach(x=>console.log("  "+x));console.log(bad.length?bad.length+" problems with the saved tickers":"saved tickers check passed");process.exitCode=bad.length?1:0})();
