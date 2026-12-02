#!/usr/bin/env node
// Draws the risk map's world outline once: aids/world_map.json (one SVG path per region from aids/map_regions.json).
// scripts/build_site.py publishes it as docs/tabs/world.json, fetched only when the Risks tab is opened.
// Country shapes: Natural Earth 1:110m (public domain) via the world-atlas npm package. Not part of the record.
// Run from a folder that has the packages (they are not kept in this repository):
//   npm i world-atlas@2.0.2 topojson-client@3.1.0 topojson-simplify@3.0.3 d3-geo@3.1.0 d3-geo-projection@4.0.0 i18n-iso-countries@7.11.3
//   NODE_PATH=<that folder>/node_modules node scripts/world_map.js
const fs=require("fs"),path=require("path"),ROOT=path.resolve(__dirname,"..");
const topo=require("topojson-client"),simp=require("topojson-simplify"),d3=require("d3-geo"),proj=require("d3-geo-projection"),iso=require("i18n-iso-countries");
const W=require("world-atlas/countries-110m.json"),R=JSON.parse(fs.readFileSync(path.join(ROOT,"aids/map_regions.json"),"utf8"));
const NAMES={"N. Cyprus":"CY",Kosovo:"XK",Somaliland:"SO"};
const regionOf=a2=>Object.keys(R).find(k=>k!=="note"&&R[k].includes(a2))||"XX";
const SIMP=+(process.env.SIMP||0.6),MINA=+(process.env.MINA||2.5);
const t=simp.simplify(simp.presimplify(W),SIMP);
const WIDTH=360,TOP=80,BOTTOM=-56;
const p=proj.geoMiller().rotate([-10,0]).fitWidth(WIDTH,{type:"Sphere"});
const y0=p([0,TOP])[1],y1=p([0,BOTTOM])[1];p.translate([p.translate()[0],p.translate()[1]-y0]);
const H=Math.round(y1-y0),gp=d3.geoPath(p).digits(0),out={},area=d3.geoPath(p);
// merge each region's countries so inner borders are not drawn (smaller file); drop overseas parts far from the region
// (French Guiana stays out of Europe) and specks too small to see, except small places that carry cards
const groups={};for(const g of t.objects.countries.geometries){const a2=NAMES[g.properties.name]||iso.numericToAlpha2(g.id),rg=a2?regionOf(a2):"XX";if(rg!=="none")(groups[rg]=groups[rg]||[]).push(g)}
const FAR={EU:c=>c[0]<-30||c[1]<30};
const KEEP=g=>g.some(x=>["JP","TW","SG","LK","CY","PR"].includes(NAMES[x.properties.name]||iso.numericToAlpha2(x.id)));
for(const [rg,gs] of Object.entries(groups)){const m=topo.merge(t,gs);
  const polys=m.coordinates.filter(c=>{const q={type:"Polygon",coordinates:c};if(FAR[rg]&&FAR[rg](d3.geoCentroid(q)))return false;return area.area(q)>=MINA||rg==="JP"});
  out[rg]=rel(gp({type:"MultiPolygon",coordinates:polys}))}
// where each region's button sits on the map, as [longitude, latitude]; placed in open space so 48px buttons do not overlap
const PIN={US:[-102,42],AM:[-62,-12],EU:[12,50],XX:[22,8],CN:[100,34],JP:[152,44],AP:[118,-18]};
// absolute integer path -> relative, with repeated points removed (about half the size)
function rel(d){return d.split("Z").filter(Boolean).map(r=>{const pts=r.replace(/^M/,"").split("L").map(x=>x.split(",").map(Number)),o=[];let px=null,py=null,sx,sy;
  for(const [x,y] of pts){if(px===null){o.push("M"+x+" "+y);sx=x;sy=y}else if(x!==px||y!==py)o.push((o.length===1?"l":"")+(x-px)+" "+(y-py));px=x;py=y}
  return o.length>2?o[0]+o.slice(1).join(" ").replace(/ -/g,"-")+"z":""}).join("")}
const pins=Object.fromEntries(Object.entries(PIN).map(([k,v])=>{const [x,y]=p(v);return [k,[+(x/WIDTH*100).toFixed(1),+(y/H*100).toFixed(1)]]}));
const res={w:WIDTH,h:H,src:"Natural Earth 1:110m, public domain",paths:out,pins};
fs.writeFileSync(path.join(ROOT,"aids/world_map.json"),JSON.stringify(res)+"\n");
console.log("aids/world_map.json",JSON.stringify(res).length,"bytes",Object.fromEntries(Object.entries(out).map(([k,v])=>[k,v.length])),"h",H);
