#!/usr/bin/env node
// The texts of the alert mails: docs/e/mail.json, what was new in the last 45 days at every company and on every risk card that names a
// ticker, in English and in Korean. mail/Code.gs, which runs in a reader's own Google account, picks the rows of the tickers it watches and
// sends them. So the words live and are tested here, and the script that sends has nothing to judge.
//
//   node scripts/mail_build.js            # docs/e, docs/data.json, docs/cards, docs/t.*.js -> docs/e/mail.json
//   node scripts/mail_build.js --check    # the events in mail.json are those of docs/e (its words and cards may be some hours old, see below)
//
// Nothing is judged here either: open, closed and dated facts come from scripts/company_events.py, the sentences from the ticker box
// (docs/t.en.js, t.ko.js), so that a mail says what the page says. scripts/my_check.js compares the two.
// 45 days, because a change on a card was up to 11 days old when it came into docs/data.json (December 2026), and more when the checks stand
// still. The script knows by id what it has sent, so a row may come late but not twice.
// An event is one row: open, and later, under another id, closed. The id holds what the row says, so a mail about it goes out once.
// .github/workflows/company.yml writes the file every few hours. A change on a card, or in the words of the page, waits for the next run.
const fs=require("fs"),path=require("path");
const ROOT=path.resolve(__dirname,".."),DOCS=path.join(ROOT,"docs"),OUT=path.join(DOCS,"e/mail.json"),DAYS=45,LANGS=["en","ko"];
const SITE="https://ksjaj-hub.github.io/risk-ledger/",SEC="https://www.sec.gov/Archives/edgar/data/";
// what only a mail says
const OWN={en:{card:"new risk card",met:"a condition for its end was met",reached:"a sign of worsening appeared",moved:"a condition changed"},
  ko:{card:"새 리스크 카드",met:"해소 조건 하나를 채움",reached:"악화 신호가 나타남",moved:"조건 하나가 바뀜"}};
const read=f=>JSON.parse(fs.readFileSync(path.join(DOCS,f),"utf8")),has=f=>fs.existsSync(path.join(DOCS,f));
const back=(day,n)=>new Date(Date.parse(day+"T00:00:00Z")-n*864e5).toISOString().slice(0,10),dayN=(a,b)=>Math.round((Date.parse(b)-Date.parse(a))/864e5);

function load(){
// the texts are written for the page: a name they take from it (STATES, REPO) is of no use here and may stay undefined, check() finds "undefined" in a row
  const T={},box=new Proxy({T},{has:(o,k)=>k in o||!(k in globalThis),get:(o,k)=>o[k]});for(const l of LANGS)new Function("box","with(box){"+fs.readFileSync(path.join(DOCS,`t.${l}.js`),"utf8")+"\n}")(box);
  const X=read("e/index.json"),tk={},co={};
  for(const [k,r] of Object.entries(X.c)){(tk[r[1]]=tk[r[1]]||[]).push(k);co[r[1]]=co[r[1]]||{name:r[0].replace(/\s*\/[A-Z]{2,4}\/?\s*$/,""),size:r[3]}}
  for(const [k,main] of Object.entries(X.s||{}))if(X.c[main])tk[X.c[main][1]].push(k);
  return {T,X,tk,co,D:read("data.json"),N:read("tabs/named.json"),RT:read("e/rates.json"),LO:has("e/late.json")?read("e/late.json"):null,
    files:fs.readdirSync(path.join(DOCS,"e/c")).map(f=>[+f.slice(0,-5),read("e/c/"+f)]).filter(([cik])=>co[cik]).sort((a,b)=>a[0]-b[0])};
}
const en={},dates=T=>({ko:d=>d.replaceAll("-","."),en:d=>en[d]=en[d]||new Date(d+"T00:00:00Z").toLocaleDateString(T.en.loc,{year:"numeric",month:"short",day:"numeric",timeZone:"UTC"})});

// an event as it stood at the end of a day
const at=(e,day)=>{if(e.off&&e.off>day){const {off,by,c,...o}=e;return {...o,st:"open"}}return e};
// the lines of the ticker box for an event (evRow in docs/index.html): what closes it or what closed it, our odds, what followed past cases
function eventLines(W,l,e,size,asof){const c=W.T[l].co,f=dates(W.T)[l],late=e.k.startsWith("late"),RT=W.RT,LO=W.LO,out=[];
  const od=late&&LO&&LO.odds[e.a.split("/")[0]],asks=od?od.slice(1).filter(Boolean):[],ext=asks.length&&od[1]?od[1][0]:e.ext;
  if(e.st==="closed")out.push(c.end(f(e.off),e.by,dayN(e.on,e.off)));
  else if(e.st==="open")out.push(late?c.c.late(e.k==="late_10k"?"10-K":"10-Q",e.per?f(e.per):"")+(ext?c.c.ext(e.k==="late_10k"?15:5,f(ext),ext<asof):""):c.c[e.k]);
  if(late&&LO&&e.st==="open"&&!asks.length)out.push(e.on<LO.from?c.od0(f(LO.from)):c.odx);
  if(asks.length)out.push(c.odd(f(od[0]),asks.map(a=>[f(a[0]),a[1],a[4]])).join(""));
  const R=RT.next[e.k],z=R&&(R[size]?size:R.all?"all":"");
  if(z&&e.st!=="closed")out.push(c.next(c.z[z],R[z][1],c.x[R.to==="late"&&late?"again":R.to],R[z][0].toLocaleString("en-US"),R[z][2]).join(""));
  return out;
}
function events(W,asof=W.X.asof){const from=back(asof,DAYS),rows=[],new_=d=>d>from&&d<=asof;
  for(const [cik,o] of W.files){const {name,size}=W.co[cik],tk=W.tk[cik],each=fn=>Object.fromEntries(LANGS.map(l=>[l,fn(W.T[l],l)]));
    for(const e0 of o.ev){if(e0.on>asof)continue;const e=at(e0,asof),day=e.off||e.on;if(!new_(day))continue;const late=e.k.startsWith("late"),shut=e.st==="closed",form=shut?e.by:late?"NT "+(e.k==="late_10k"?"10-K":"10-Q"):"8-K";
      rows.push({id:cik+e.k+"@"+e.on+e.st[0],day,tk,n:name,...each((t,l)=>({h:t.co.t[e.k]+(shut?" · "+t.co.shut:""),l:eventLines(W,l,e,size,asof),s:t.fisec(form)})),...(shut||!e.q?{}:{q:e.q}),u:SEC+cik+"/"+(shut?e.c:e.a)})}
    for(const [k,on,a,,form,ex] of o.sec)if(new_(on))rows.push({id:cik+k+"@"+on+"n",day:on,tk,n:name,...each(t=>({h:t.co.ss[k],l:[k==="25"?t.co.ex(ex):t.co.gapn],s:t.fisec(form)})),u:SEC+cik+"/"+a})}
  return rows.sort((a,b)=>b.day.localeCompare(a.day)||a.id.localeCompare(b.id));
}
// the changes on the risk cards that name a ticker, in the words of the page's "Emails you would have had" (rMl in docs/index.html)
function cards(W,asof=W.X.asof){const {D,N,T}=W,by={},rows=[],SH=D.aids.short||{},put=(id,k)=>{(by[id]=by[id]||new Set()).add(k)};
  for(const [k,l] of [...Object.entries(N.x),...Object.entries(N.y)])l.forEach(id=>put(id,k));for(const [k,as] of Object.entries(N.z))(N.x[as]||[]).forEach(id=>put(id,k));
  // cards are written on days after the last filing day as well, so the window has no end here
  // two changes of a card on one day that read the same (two new facts, say) are told apart by their order, which never changes
  const from=back(asof,DAYS),used={},one=id=>{used[id]=(used[id]||0)+1;return used[id]>1?id+"~"+used[id]:id};
  for(const e of D.events){if(!by[e.id])continue;const tk=[...by[e.id]].sort(),name=l=>(SH[e.id]||{})[l]||(SH[e.id]||{}).en||e.title,url=SITE+"#ev-"+e.id,first=((e.forecasts||[])[0]||{}).written_on,add=(id,day,x)=>rows.push({id:e.id+"#"+id,day,tk,card:1,...x,u:url});
    if(first>from)add("new",first,Object.fromEntries(LANGS.map(l=>[l,{h:name(l)+": "+OWN[l].card,l:[],s:""}])));
    const chg=(e.chg||[]).filter(c=>c[0]>from);if(!chg.length)continue;
    const f=has(`cards/${e.id}.json`)?read(`cards/${e.id}.json`):{},ko=has(`cards/${e.id}.ko.json`)?read(`cards/${e.id}.ko.json`):{},its=((f.event||{}).numeric_criteria||{}).items||[];
    chg.forEach(c=>{const x={};for(const l of LANGS){const t=T[l],m=(l==="ko"&&(ko.numeric||[])[c[3]]||{}).m||(its[c[3]]||{}).measure||"",side=(its[c[3]]||{}).side,L=[];
        if(c[1]!==c[2])L.push((t.status[c[1]]||c[1])+" → "+(t.status[c[2]]||c[2]));
        if(c[3]>=0)L.push(t.mlm+": "+m+" ("+(t.mlst[c[4]]||c[4])+" → "+(t.mlst[c[5]]||c[5])+")"+(side&&/^(met|reached)$/.test(c[5])?". "+t.mlsd[side]:""));
        x[l]={h:name(l)+": "+(c[3]===-2?t.mlnf:c[1]!==c[2]?t.status[c[2]]||c[2]:OWN[l][c[5]]||OWN[l].moved),l:L,s:/^https:\/\//.test(c[6]||"")?t.mlsrc+": "+new URL(c[6]).hostname.replace(/^www\./,""):""}}
      add(one(e.id+"#"+[c[0],c[1],c[2],c[3],c[5]].join("|")).slice(e.id.length+1),c[0],{...x,...(c[3]===-2&&c[7]?{q:c[7]}:{}),...(/^https:\/\//.test(c[6]||"")?{v:c[6]}:{})})})}
  return rows.sort((a,b)=>b.day.localeCompare(a.day)||a.id.localeCompare(b.id));
}
const line=l=>l.length?"\n"+l.map(x=>JSON.stringify(x)).join(",\n")+"\n":"";
const text=(W,ev,cd)=>`{"asof":${JSON.stringify(W.X.asof)},"read":${JSON.stringify(W.X.read)},"days":${DAYS},"ev":[${line(ev)}],"cards":[${line(cd)}]}\n`;

function check(W){
  if(!fs.existsSync(OUT))throw Error("docs/e/mail.json is missing: run node scripts/mail_build.js");
  const now=JSON.parse(fs.readFileSync(OUT,"utf8")),ev=events(W),bad=[];
  const facts=l=>JSON.stringify(l.map(x=>[x.id,x.day,x.tk,x.u]));
  if(now.asof!==W.X.asof||now.read!==W.X.read||facts(now.ev)!==facts(ev))bad.push("the events in docs/e/mail.json are not those of docs/e: run node scripts/mail_build.js");
  // counted once more, from the table behind the saved tickers (docs/e/events.json, scripts/company_feed.py); a filing read after the
  // as-of day can be dated after it, and the mails leave it for the next day, as events() does (2026-12-29: two such rows)
  const V=read("e/events.json"),day=n=>new Date(n*864e5).toISOString().slice(0,10),want=new Set(Object.entries(V.c).flatMap(([cik,l])=>l.filter(r=>day(r[1])<=V.asof&&day(r[3]||r[1])>back(V.asof,DAYS)).map(r=>cik+V.kinds[r[0]]+"@"+day(r[1])+r[2]))),got=new Set(now.ev.map(x=>x.id));
  if([...want].some(k=>!got.has(k))||[...got].some(k=>!want.has(k)))bad.push("the events are not those of docs/e/events.json");
  for(const x of [...now.ev,...now.cards])if(!x.tk.length||!x.day||!/^https:\/\//.test(x.u)||LANGS.some(l=>!x[l].h||x[l].l.some(s=>!s||/undefined|NaN|\[object/.test(s))||/undefined/.test(x[l].h)))bad.push("a row that cannot be sent: "+x.id);
  const all=[...now.ev,...now.cards].map(x=>x.id);if(new Set(all).size!==all.length)bad.push("two rows with one id");
  if(bad.length)throw Error(bad.slice(0,3).join("\n"));
}
if(require.main===module){try{const W=load();
  if(process.argv.includes("--check")){check(W);console.log("mail texts check passed")}
  else{const ev=events(W),cd=cards(W);fs.writeFileSync(OUT,text(W,ev,cd));console.log(`mail texts: ${ev.length} rows at companies and ${cd.length} on cards in ${DAYS} days, ${Math.round(fs.statSync(OUT).size/1024)} KB`)}
}catch(e){console.error(e.message);process.exit(1)}}
module.exports={load,events,cards,back};
