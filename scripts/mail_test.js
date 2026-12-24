#!/usr/bin/env node
// Checks the script that sends the alert mails (mail/Code.gs) before anyone turns it on. Google's services are played by stand-ins here.
//
//   node scripts/mail_test.js           # 40 made-up readers over a year, about 10 seconds; part of guard.yml
//   node scripts/mail_test.js --full    # 200 readers, in five processes, about 30 seconds
//
// Every reader watches 30 tickers and turns the alerts on on some day. The script then runs every hour, while things go wrong as they do:
// the file of the day is hours late or does not come, one event in seven comes into the files 1 to 30 days late, the site does not answer, Google
// refuses to send, the script stands still for days, a reader changes the tickers and turns the alerts on once more. What must come out: at the first run that may send (by day, 18 hours after the last alert) the reader has every
// event of the file, each once; not more than one alert a day, none at night, and nothing to any other address. An event that opens and closes
// before any run may send is told once, as closed; the test counts these. What should have been sent is taken from docs/e/events.json and
// docs/data.json, not from the rows the script reads.
const fs=require("fs"),path=require("path"),vm=require("vm"),B=require("./mail_build.js");
const ROOT=path.resolve(__dirname,".."),SRC=fs.readFileSync(path.join(ROOT,"mail/Code.gs"),"utf8"),H=36e5,DAY=24*H,KST=9*H,WINDOW=45,bad=[];
const iso=ms=>new Date(ms).toISOString().slice(0,10),say=x=>{if(bad.length<200)bad.push(x)},seoul=ms=>ms+KST;

// one Google account: its clock, its properties, its triggers and the mails it sent
function account(world,rnd,faults=0){const A={me:"reader@example.com",now:0,props:{},triggers:[],mails:[],log:[],tickers:"",lang:"ko"};
  const P={getProperties:()=>({...A.props}),getProperty:k=>k in A.props?A.props[k]:null,setProperty:(k,v)=>P.setProperties({[k]:v}),deleteProperty:k=>{delete A.props[k]},
    setProperties:o=>{for(const [k,v] of Object.entries(o)){if(typeof v!=="string")throw Error("property "+k+" is no text");if(Buffer.byteLength(v)>9000||k.length>400)throw Error("property too large");A.props[k]=v}
      if(Buffer.byteLength(JSON.stringify(A.props))>5e5)throw Error("properties too large")}};
  A.load=()=>{const box={PropertiesService:{getScriptProperties:()=>P},LockService:{getScriptLock:()=>({tryLock:()=>true,waitLock(){},releaseLock(){}})},console:{log:x=>A.log.push(x)},
      Session:{getEffectiveUser:()=>({getEmail:()=>A.me})},
      ScriptApp:{getProjectTriggers:()=>[...A.triggers],deleteTrigger:t=>{A.triggers=A.triggers.filter(x=>x!==t)},newTrigger:fn=>({timeBased:()=>({everyHours:n=>({create:()=>{A.triggers.push({fn,n})}})})})},
      UrlFetchApp:{fetch:u=>{const f=u.replace(/^https:\/\/ksjaj-hub\.github\.io\/risk-ledger\//,"").replace(/\?.*/,"");if(f===u.replace(/\?.*/,""))throw Error("asks for another site: "+u);
        const r=rnd();if(r<faults/2)throw Error("Address unavailable");if(r<faults)return {getResponseCode:()=>503,getContentText:()=>""};if(r<faults*1.3)return {getResponseCode:()=>200,getContentText:()=>"<html>"};
        const x=world(f,A.now);if(!x)return {getResponseCode:()=>404,getContentText:()=>""};if(f==="e/mail.json")A.read=x;return {getResponseCode:()=>200,getContentText:()=>({parsed:x})}}},
      MailApp:{sendEmail:m=>{if(rnd()<faults)throw Error("Service invoked too many times");if(Buffer.byteLength(m.htmlBody)>2e5)throw Error("mail too large");A.mails.push({...m,at:A.now})}}};
    vm.createContext(box);
    // the clock of the account; and a file parsed once is not parsed again (a year of hours reads it a hundred thousand times)
    vm.runInContext("Date.now=()=>now_();{const f=JSON.parse;JSON.parse=s=>s&&s.parsed||f(s)}",Object.assign(box,{now_:()=>A.now}));
    const set=(s,re,v)=>{if(!re.test(s))throw Error("mail/Code.gs has no "+re);return s.replace(re,v)};
    vm.runInContext(set(set(SRC,/const TICKERS = "[^"]*"/,`const TICKERS = ${JSON.stringify(A.tickers)}`),/const LANG = "[^"]*"/,`const LANG = "${A.lang}"`),box);A.box=box};
  A.run=fn=>vm.runInContext(fn+"()",A.box);return A}

// the rows of a mail, by their text: name, day, title, lines and link
const rowKey=(x,l)=>[x.n||"",x.day,x[l].h,...x[l].l,...(x.q?['"'+x.q+'"']:[]),(x.card?x.v:x.u)||""].join("\n");
const rowsOf=(m,l,T)=>m.body.split("\n\n").map(b=>b.split("\n")).filter(b=>/^\d{4}-\d\d-\d\d  /.test(b[1]||"")).map(b=>{const n=b[0].replace(/^.*? · /,""),u=b.find(s=>/: https:\/\//.test(s)&&!s.startsWith(T[l].see))||"";
  return [n===T[l].card?"":n,b[1].slice(0,10),b[1].slice(12),...b.slice(2).filter(s=>!/^[^"].*: https:\/\//.test(s)).map(s=>s===T[l].same?T[l].gapn:s[0]==='"'?s.slice(0,s.lastIndexOf('"')+1):s),u.replace(/^.*?: (?=https:)/,"")].join("\n")});

function year(readers,seed=20261225){let s=seed;const rnd=()=>{s=(s*1103515245+12345)%2147483648;return s/2147483648},pick=n=>Math.floor(rnd()*n);
  const W=B.load(),V=JSON.parse(fs.readFileSync(path.join(ROOT,"docs/e/events.json"),"utf8")),end=Date.parse(V.asof),first=end-364*DAY,N=W.N,X=W.X;
  const cut=d=>({...W,D:{...W.D,events:W.D.events.filter(e=>((e.forecasts||[])[0]||{}).written_on<=d).map(e=>({...e,chg:(e.chg||[]).filter(c=>c[0]<=d)}))}});
  // which events come into the files late, and by how much
  const late=new Set(),there=(k,x,asof)=>{let h=0;for(const c of k)h=(h*31+c.charCodeAt(0))%100003;const lag=h%7?0:1+h%30;if(lag&&x<=asof)late.add(k);return iso(Date.parse(x)+lag*DAY)<=asof};
  // the files as they came out: one a day, read at 06:06 UTC of the next day, on the site 1 to 14 hours later, now and then not at all
  const out=[],id={en:new Map(),ko:new Map()};for(let d=first;d<=end+4*DAY;d+=DAY){if(d<end&&rnd()<.04)continue;const day=iso(Math.min(d,end)),C=cut(day),M={asof:day,read:iso(d+DAY)+"T06:06Z",ev:B.events(C,day).filter(x=>there(x.id,x.day,day)),cards:B.cards(C,day).filter(x=>there(x.id,x.day,day))};
    [...M.ev,...M.cards].forEach(x=>["en","ko"].forEach(l=>{const k=rowKey(x,l);if(id[l].has(k)&&id[l].get(k)!==x.id)say("two rows that read the same: "+x.id+" and "+id[l].get(k));id[l].set(k,x.id)}));out.push([d+DAY+6*H+(1+pick(14))*H,M])}
  const latest=t=>{let a=0,b=out.length;while(a<b){const m=(a+b)>>1;out[m][0]<=t?a=m+1:b=m}return a?out[a-1][1]:null},world=(f,t)=>f==="e/mail.json"?latest(t):f==="e/index.json"?X:f==="tabs/named.json"?N:null;
  // what a file of a day should hold for a list of tickers, from the table behind the saved tickers and from the cards
  const day=n=>iso(n*864e5),dayOf=new Map(),memo=new Map(),keep=(asof,l)=>l.filter(([k,x])=>{dayOf.set(k,x);return x>B.back(asof,WINDOW)&&there(k,x,asof)}).map(([k])=>k);
  const table=(asof,cik)=>{const k=asof+cik;if(!memo.has(k))memo.set(k,keep(asof,(V.c[cik]||[]).filter(r=>day(r[1])<=asof).map(r=>r.length>3&&day(r[3])>asof?[r[0],r[1],"o"]:r).map(r=>[cik+V.kinds[r[0]]+"@"+day(r[1])+r[2],day(r.length>3?r[3]:r[1])])));return memo.get(k)};
  const named=new Map(),cards=(asof,k)=>{const m=asof+k;if(!named.has(m)){const l=new Set([...(N.x[N.z[k]||k]||[]),...(N.y[k]||[])]);named.set(m,W.D.events.filter(e=>l.has(e.id)).flatMap(e=>{const w=((e.forecasts||[])[0]||{}).written_on,name=c=>[c[0],c[1],c[2],c[3],c[5]].join("|");
      return w>asof?[]:keep(asof,[[e.id+"#new",w],...(e.chg||[]).filter(c=>c[0]<=asof).map((c,i,all)=>{const n=all.slice(0,i+1).filter(x=>name(x)===name(c)).length;return [e.id+"#"+name(c)+(n>1?"~"+n:""),c[0]]})])}))}return named.get(m)};
  const holds=(M,l)=>l.flatMap(k=>[...(X.c[X.s[k]||k]?table(M.asof,X.c[X.s[k]||k][1]):[]),...cards(M.asof,k)]);
  const own=Object.keys(X.c).filter(k=>V.c[X.c[k][1]]),rest=[...Object.keys(X.c),...Object.keys(X.s)],far=Object.keys(X.f),nm=[...Object.keys(N.x),...Object.keys(N.z)],T=vm.runInNewContext(SRC+";TEXT");["en","ko"].forEach(l=>{T[l].gapn=W.T[l].co.gapn});
  const list=()=>[...Array(16)].map(()=>own[pick(own.length)]).concat([...Array(8)].map(()=>rest[pick(rest.length)]),[...Array(2)].map(()=>far[pick(far.length)]),[...Array(4)].map(()=>nm[pick(nm.length)]));
  let alerts=0,sent=0,brief=0,wait=[];
  for(let who=0;who<readers;who++){const A=account(world,rnd,who%4?.03:0),l0=x=>"reader "+who+" "+x,want=new Map(),told=new Set(),quiet=new Set(),got=new Map();A.lang=who%2?"en":"ko";let l=list(),from=first+(16+pick(60))*DAY+pick(24)*H,change=who%5===0?from+(40+pick(150))*DAY:Infinity,still=0,weeks=0,last=0,good=0;
    const ids=m=>rowsOf(m,A.lang,T).map(k=>id[A.lang].get(k)||l0("got a row that no file held: "+k.slice(0,80))),count=m=>ids(m).forEach(k=>{if(told.has(k))say(l0("was told again of "+k));if(quiet.has(k))say(l0("got "+k+", which was old when its ticker came on the list"));told.add(k);got.set(k,(got.get(k)||0)+1)});
    // turned on, or turned on again with other tickers: the mail holds what the reader has not been told, of a new ticker only the last 14 days
    const start=old=>{A.tickers=l.join(who%3?", ":" ").replace(/-/g,who%2?".":"-");A.load();for(let i=0;;i++){const n=A.mails.length;try{A.run("start")}catch(e){if(i>40)throw e;A.now+=6e4;continue}
        const m=A.mails.at(-1),before=new Set(told),was=new Set(old?holds(A.read,old):[]);m.start=1;good=A.now;if(A.mails.length!==n+1)say("start sent "+(A.mails.length-n)+" mails");count(m);
        holds(A.read,l).forEach(k=>{if(!want.has(k))want.set(k,A.now);if(before.has(k)||told.has(k)||quiet.has(k))return;if(dayOf.get(k)>B.back(A.read.asof,14)||was.has(k))say(l0("does not find "+k+" in the mail of the start"));quiet.add(k)});break}};
    A.now=from;start();
    for(let t=from+H;t<=end+5*DAY;t+=H){A.now=t+pick(50)*6e4;if(t>change){change=Infinity;const old=l;l=[...l.slice(0,20),...list().slice(0,10)];start(old)}
      if(who%4&&!still&&t<end-DAY&&rnd()<1/(24*60))still=t+(1+pick(9))*DAY;if(still){if(t<still)continue;still=0}
      A.read=null;let fine=1;const n=A.mails.length,h=new Date(seoul(A.now)).getUTCHours(),may=h>=8&&h<23&&A.now-last>18*H;try{A.run("check")}catch(e){fine=0;if(!/too many times/.test(e.message))say("the script failed: "+e.message)}
      A.mails.slice(n).forEach(m=>{const k=ids(m);if(k.length){if(A.now-last<18*H)say("two alerts within "+((A.now-last)/H).toFixed(1)+" hours");last=A.now;alerts++;sent+=k.length;count(m);k.forEach(k=>{if(want.has(k))wait.push((A.now-want.get(k))/H)})}
        if(h<8||h>=23)say("a mail at "+h+" o'clock");if(m.subject.includes(T[A.lang].week))weeks++;
        if(m.subject.includes(T[A.lang].done)){const r=[...m.body.matchAll(/^\d{4}-\d\d-\d\d (?:first )?(.+)$/gm)].map(x=>x[1]);if(r.length!==told.size||r.some(k=>!told.has(k)))say(l0("reads "+r.length+" events in the report of the 30 days, and was told of "+told.size))}
        if(m.subject.includes(T[A.lang].sick)&&A.now-good<DAY)say(l0("reads that the alerts are stuck, "+((A.now-good)/H).toFixed(0)+" hours after good data"))});
      if(A.read)good=A.now;if(A.triggers.length!==1||A.triggers[0].fn!=="check"||A.triggers[0].n!==1)say("not one trigger an hour");
      if(A.read)holds(A.read,l).forEach(k=>{if(!want.has(k))want.set(k,A.now);if(may&&fine&&!told.has(k)&&!quiet.has(k))say(l0("has not been told of "+k+" by a run that could"))})}
    for(const m of A.mails)if(m.to!=="reader@example.com"||m.cc||m.bcc)say("a mail to "+m.to);else if(/undefined|NaN|\[object/.test(m.subject+m.body+m.htmlBody))say("a mail with a hole: "+m.subject);
    want.forEach((at,k)=>{if(told.has(k)||quiet.has(k))return;if(k.endsWith("o")&&["c","d"].some(x=>told.has(k.slice(0,-1)+x)))brief++;else say(l0("missed "+k))});got.forEach((n,k)=>{if(n>1)say(l0("got "+k+" "+n+" times"));if(!want.has(k))say(l0("got "+k+", which is not theirs"))});
    const N30=A.mails.filter(m=>m.subject.includes(T[A.lang].done)).length;if(N30!==1)say(l0("got "+N30+" reports of the 30 days"));if(!(who%4)&&Math.abs(weeks-(end+5*DAY-from)/(7*DAY))>1.5)say(l0("got "+weeks+" weekly mails"))}
  if(sent<readers*10)say("only "+sent+" events were sent: the year shows nothing");wait.sort((a,b)=>a-b);
  return {readers,alerts,sent,brief,late:late.size,wait}}

// single cases
function cases(){const rnd=()=>.5,x=(id,day,tk,h,more={})=>({id,day,tk,n:"Tom & <b>Jerry</b>",ko:{h,l:["줄 1"],s:"SEC 원문"},en:{h,l:["line 1"],s:"8-K"},u:"https://www.sec.gov/a?b=1&c=\"2\"",...more}),t0=Date.parse("2026-12-28T00:30:00Z");// a Monday, 09:30 in Seoul
  let M={asof:"2026-12-24",read:"2026-12-28T00:06Z",ev:[x("1a@2026-12-24o","2026-12-24",["AA"],"하나",{q:"<script>alert(1)</script>"}),x("2a@2026-12-24o","2026-12-24",["ZZ"],"남의 일")],cards:[]};
  const X={c:{AA:["A",1,0,"L"],"BB-B":["B",2,0,"S"]},f:{TT:["T",3,0]},s:{}},N={x:{SPY:["k"]},y:{},z:{}},A=account(f=>f==="e/mail.json"?M:f==="e/index.json"?X:N,rnd);
  const go=(ms,m)=>{A.now=ms;if(m)M={...M,...m,read:new Date(ms-6*H).toISOString().slice(0,16)+"Z"};const n=A.mails.length;A.run("check");return A.mails.slice(n)};
  A.tickers="aa, bb.b; TT spy QQQQQ";A.load();if(go(t0-DAY).length)say("sends before start");A.now=t0;A.run("start");const m=A.mails[0];
  if(A.mails.length!==1||!m.body.includes("찾지 못한 종목: QQQQQ")||!/사건은 못 보고.*: TT/.test(m.body)||!/펀드라.*: SPY/.test(m.body)||!m.body.includes("하나")||m.body.includes("남의 일"))say("the first mail does not say what is watched");
  if(/<script|<b>Jerry|c="2"/.test(m.htmlBody))say("text of a filing gets into the mail as markup");
  if(go(t0+H).length)say("sends again what the first mail said");
  const two=[x("1b@2026-12-28o","2026-12-28",["AA"],"둘"),x("2b@2026-12-28d","2026-12-28",["BB","BB-B"],"셋"),...M.ev];
  if(go(t0+14*H,{ev:two}).length)say("sends at night");let r=go(t0+24*H,{ev:two});if(r.length!==1||r[0].subject!=="AFMX: AA, BB-B 새 소식 2건")say("one mail for two events, named by the tickers watched: "+(r[0]||{}).subject);
  if(go(t0+30*H,{ev:[x("1c@2026-12-29d","2026-12-29",["AA"],"넷"),...two]}).length)say("two alerts on one day");r=go(t0+48*H);if(r.length!==1||r[0].subject!=="AFMX: AA: 넷")say("the next day's mail: "+(r[0]||{}).subject);
  // the site stands still for a week: one word about it, then what was missed
  let n=0;for(let i=1;i<=7*24;i++)n+=go(t0+48*H+i*H).filter(m=>m.subject.includes("멈춰")).length;if(n!==1)say(n+" mails about a stop of a week");r=go(t0+10*DAY,{ev:[x("1d@2027-01-05d","2027-01-05",["AA"],"다섯"),...two]});if(r.length!==1||!r[0].body.includes("다섯")||"sick" in A.props)say("does not send what was missed after a stop");
  // a change that is 20 days old when it comes into the file is told as well; other tickers and a new start: only what the reader has not been told
  r=go(t0+12*DAY,{asof:"2027-01-08",ev:[x("1e@2026-12-19o","2026-12-19",["AA"],"늦은 소식"),x("2e@2026-12-01o","2026-12-01",["ZZ"],"옛일"),...M.ev]});if(r.length!==1||!r[0].body.includes("늦은 소식"))say("does not send what comes into the file 20 days late");
  A.tickers="aa, zz";A.load();A.now+=H;M={...M,ev:[x("1f@2026-12-20o","2026-12-20",["AA"],"막 들어온 옛 소식"),...M.ev]};A.run("start");{const b=A.mails.at(-1).body;if(/하나|둘|넷|다섯|늦은 소식/.test(b)||b.includes("옛일")||!b.includes("막 들어온 옛 소식")||!/목록을 새로 맞췄습니다/.test(b))say("a new start tells again what was told, or what is old: "+b.slice(0,300))}
  if(go(A.now+30*H,{}).some(m=>/옛일|하나|늦은/.test(m.body)))say("sends what was old at the new start");
  // an account whose address cannot be read is not turned on
  {const C=account(f=>f==="e/mail.json"?M:f==="e/index.json"?X:N,rnd);C.me="";C.tickers="AA";C.load();C.now=A.now;let no=0;try{C.run("start")}catch(e){no=1}if(!no||C.triggers.length||C.mails.length)say("starts without an address")}
  A.run("stop");if(A.triggers.length)say("stop leaves a trigger");
  // started again, the 30 days count from the new start, and nothing told before comes as new
  const b=A.now+=DAY;A.run("start");const f=A.mails.length;for(let t=b;t<b+31*DAY;t+=H){A.now=t;M={...M,read:new Date(t-6*H).toISOString().slice(0,16)+"Z"};A.run("check")}
  const o=A.mails.slice(f).filter(m=>!m.subject.includes("이번 주 확인"));if(o.length!==1||!o[0].subject.includes("30일")||!/ 0건/.test(o[0].body)||o[0].at<b+30*DAY)say("after a new start: "+o.map(m=>m.subject));A.run("stop");
  A.tickers="";A.load();try{A.run("start");say("starts without tickers")}catch(e){}
  // the note about filings that are not judged stands once in a mail; other lines that two events share stay in full
  {const C=account(f=>f==="e/mail.json"?{...M,asof:"2026-12-24",ev:["3.01","4.02","25","25"].map((k,i)=>x(i+k+"@2026-12-24n","2026-12-24",["AA"],"제목"+i,{ko:{h:"제목"+i,l:[k==="25"?"거래소":"판단"],s:"SEC"}}))}:f==="e/index.json"?X:N,rnd);C.tickers="AA";C.load();C.now=t0;C.run("start");const l=C.mails[0].body.split("\n"),n=s=>l.filter(x=>x===s).length;if(n("판단")!==1||n("거래소")!==2||n("위와 같은 까닭으로 판단 안 함.")!==1)say("the note about filings not judged: "+[n("판단"),n("거래소")])}
  // it can only write to its own account, and reads nothing but the site
  const code=SRC.replace(/^\s*\/\/.*$/gm,"");if((code.match(/sendEmail/g)||[]).length!==1||!code.includes("to: Session.getEffectiveUser().getEmail()")||/GmailApp|DriveApp|SpreadsheetApp|\bcc\b|bcc|eval\(|new Function/.test(code)||(code.match(/UrlFetchApp/g)||[]).length!==1||!code.includes("UrlFetchApp.fetch(SITE + file"))say("mail/Code.gs can do more than write to its own account");
  if(/[\w.+-]+@[\w-]+\.\w/.test(SRC))say("an address stands in mail/Code.gs")}

module.exports={account,year,cases,bad};
if(require.main===module){const [,,arg,seed]=process.argv,t=Date.now();if(arg==="--full"){// five processes with 40 readers each, drawn anew
    const {spawn}=require("child_process"),kids=[1,2,3,4,5].map(i=>new Promise(ok=>{const c=spawn(process.execPath,[__filename,"--seed",String(20261225+i)],{stdio:"inherit"});c.on("close",ok)}));
    Promise.all(kids).then(x=>process.exit(x.some(Boolean)?1:0));return}
  cases();const r=year(40,arg==="--seed"?+seed:undefined),q=p=>r.wait[Math.floor(p*(r.wait.length-1))].toFixed(0);
  if(bad.length){console.error(bad.slice(0,12).join("\n")+(bad.length>12?`\n${bad.length-12} more`:""));process.exit(1)}
  console.log(`mail test passed: ${r.readers} readers over a year, ${r.alerts} alert mails with ${r.sent} events, none missed, none twice, with ${r.late} events that came into the files 1 to 30 days late${r.brief?`, ${r.brief} opened and closed before a mail could go and told once, as closed`:""}; from the file to the mail ${q(.5)} hours in the middle case, ${q(.95)} in 95 of 100 (${Math.round((Date.now()-t)/1000)} s)`)}
