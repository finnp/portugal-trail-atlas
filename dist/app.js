'use strict';

const $ = id => document.getElementById(id);
const el = (tag, cls, content) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (content !== undefined) node.textContent = content;
  return node;
};
const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const byName = (a,b) => a.localeCompare(b, 'pt', {numeric:true, sensitivity:'base'});
const bins = [
  {min:0,label:'0',color:'#e4e3d6'},
  {min:1,label:'1–3',color:'#cedaa4'},
  {min:4,label:'4–7',color:'#a1bc86'},
  {min:8,label:'8–14',color:'#719976'},
  {min:15,label:'15+',color:'#3e7055'}
];
const tint = count => bins.findLast(bin => count >= bin.min).color;
const features = ATLAS.features;
const places = features.map(f => f.properties);
const byId = new Map(places.map(p => [p.id, p]));
const counts = new Map();
const circularOnly = $('circular-only');
const formatCount = n => n.toLocaleString('en-GB');
const plural = n => n === 1 ? 'trail' : 'trails';
const mobile = window.matchMedia('(max-width:740px)');
let selected = null;
let hover = null;
let returnTo = null;

function matchingTrails(place) {
  return circularOnly.checked ? place.trails.filter(t=>t.form==='Circular') : place.trails;
}
function trailCountLabel(n) {
  return n+' '+(circularOnly.checked ? 'circular ' : '')+plural(n);
}
function refreshCounts() {
  const nationalRoutes=new Set();
  for (const p of places) {
    const active=matchingTrails(p).filter(t=>t.status==='listed');
    counts.set(p.id,active.length);
    // Shared routes count once nationally and once in each participating municipality.
    for (const t of active) {
      nationalRoutes.add(t.relation ? 'relation:'+t.relation : [normalize(t.code),normalize(t.name),t.form || ''].join('|'));
    }
  }
  $('active-total').textContent=formatCount(nationalRoutes.size);
  $('area-total').textContent=formatCount(places.filter(p=>counts.get(p.id)>0).length);
  $('active-caption').textContent=circularOnly.checked ? 'Circular trails' : 'Trails in the atlas';
  $('legend-title').textContent=circularOnly.checked ? 'Circular trails per municipality' : 'Trails per municipality';
}
refreshCounts();
$('wiki-source').href = ATLAS.wiki;
$('snapshot').dateTime = ATLAS.date;
$('snapshot').textContent = new Intl.DateTimeFormat('en-GB',{dateStyle:'long',timeZone:'UTC'}).format(new Date(ATLAS.date));
for (const bin of bins) {
  const item = el('div','legend-bin');
  const swatch = el('i');
  swatch.style.backgroundColor = bin.color;
  item.append(swatch,document.createTextNode(bin.label));
  $('legend-scale').append(item);
}

const map = L.map('map', {
  zoomControl:false, attributionControl:false, zoomSnap:.05, zoomDelta:.75,
  minZoom:5,maxZoom:12, maxBounds:[[30,-20],[48,4]], maxBoundsViscosity:.85,
  scrollWheelZoom:!mobile.matches
});
function pane(name,z) {
  const p = map.createPane(name);
  p.style.zIndex = z;
  p.style.pointerEvents = 'none';
}
pane('land',205);
pane('grid',210);
pane('relief',430);
pane('labels',450);
L.geoJSON(ATLAS.land.map(geometry=>({type:'Feature',geometry})),{
  pane:'land',interactive:false,style:{stroke:true,color:'#b7baa4',weight:.65,fill:true,fillColor:'#e9e9d9',fillOpacity:1}
}).addTo(map);
L.imageOverlay('relief.webp',[[34.307143856288036,-14.0625],[47.04018214480666,0]],{pane:'relief',interactive:false,opacity:.83}).addTo(map);
for (let lng=-15;lng<=0;lng++) L.polyline([[32,lng],[48,lng]],{pane:'grid',interactive:false,color:'#77948f',opacity:.21,weight:.6,dashArray:'2 4'}).addTo(map);
for (let lat=32;lat<=48;lat++) L.polyline([[lat,-17],[lat,2]],{pane:'grid',interactive:false,color:'#77948f',opacity:.21,weight:.6,dashArray:'2 4'}).addTo(map);

const layers = new Map();
function style(place) {
  const picked = place.id===selected, over = place.id===hover;
  return {
    color:picked?'#93472d':over?'#293e2a':'#738671',
    weight:picked?3:over?2:1,opacity:picked || over?1:.86,
    fillColor:picked?'#e7b779':tint(counts.get(place.id)),fillOpacity:1
  };
}
function restyle(id) {
  if (layers.has(id)) layers.get(id).setStyle(style(byId.get(id)));
}
const municipalities = L.geoJSON(features,{
  style:f=>style(f.properties),
  onEachFeature(f,layer) {
    const p=f.properties;
    layers.set(p.id,layer);
    layer.bindTooltip(()=>{
      const tip=el('div',null,p.name), n=counts.get(p.id);
      const empty=circularOnly.checked ? 'No circular trails listed' : 'No PR trails counted';
      tip.append(el('span',null,n ? trailCountLabel(n) : empty));
      return tip;
    },{className:'trail-tip',sticky:true,direction:'top',opacity:1});
    layer.on({
      mouseover() { hover=p.id;restyle(p.id);if(!selected)layer.bringToFront(); },
      mouseout() { hover=null;restyle(p.id); },
      click() { selectPlace(p.id,{scroll:true}); }
    });
  }
}).addTo(map);
L.control.scale({position:'bottomright',imperial:false,maxWidth:78}).addTo(map);
const labelLayer=L.layerGroup().addTo(map);
const placesOnMap=[
  ['Porto',41.15,-8.61,0],['Lisboa',38.72,-9.14,0],['Faro',37.02,-7.93,0],
  ['Braga',41.55,-8.43,6.6],['Coimbra',40.21,-8.43,0],['Évora',38.57,-7.91,0],
  ['Bragança',41.81,-6.76,0],['Vila Real',41.3,-7.74,7.35],['Guarda',40.54,-7.27,7],
  ['Castelo Branco',39.82,-7.49,7],['Viseu',40.66,-7.91,7.35],['Beja',38.02,-7.86,7.25],['Leiria',39.74,-8.81,7.25]
];
function label(latlng,text,cls,anchor,width) {
  const tag=el('span',cls,text);
  return L.marker(latlng,{pane:'labels',interactive:false,keyboard:false,
    icon:L.divIcon({className:'map-label',html:tag,iconSize:[width,20],iconAnchor:anchor})
  }).addTo(labelLayer);
}
function redrawLabels() {
  labelLayer.clearLayers();
  const zoom=map.getZoom();
  if (zoom<8.5) {
    for (const [name,lat,lng,min] of placesOnMap) if (zoom>=min) label([lat,lng],name,'city-label',[5,8],name.length*7+18);
    if (!mobile.matches) label([39.3,-10.63],'Atlantic Ocean','sea-label',[58,6],122);
    label([40.05,-5.7],'SPAIN','land-label',[33,5],72);
  } else {
    const bounds=map.getBounds();
    for (const [id,layer] of layers) {
      const count=counts.get(id);
      if (count===0) continue;
      const centre=layer.getCenter();
      if (!bounds.contains(centre)) continue;
      const rect=layer.getBounds();
      const span=map.latLngToLayerPoint(rect.getNorthEast()).subtract(map.latLngToLayerPoint(rect.getSouthWest()));
      if (Math.abs(span.x)<18 || Math.abs(span.y)<15) continue;
      label(centre,String(count),'count-label',[10,10],20);
    }
  }
  $('zoom-in').disabled=zoom>=map.getMaxZoom();
  $('zoom-out').disabled=zoom<=map.getMinZoom();
}
function home() {
  const pad=mobile.matches ? [9,20] : [32,28];
  map.fitBounds([[36.96,-9.52],[42.155,-6.17]],{padding:pad,animate:false});
}
map.on('moveend',redrawLabels);
home();
$('zoom-in').onclick=()=>map.zoomIn();
$('zoom-out').onclick=()=>map.zoomOut();
$('fit').onclick=home;
new ResizeObserver(()=>{
  map.invalidateSize();
  if (!selected) home();
}).observe($('map'));

function renderDirectory() {
  const term=normalize($('query').value.trim());
  const filtered=places.filter(p=>(!circularOnly.checked || counts.get(p.id)>0) && normalize(p.name+' '+p.district).includes(term));
  const order=$('sort').value;
  filtered.sort((a,b)=>(order==='count' ? counts.get(b.id)-counts.get(a.id) : 0) || byName(a.name,b.name));
  const fragment=document.createDocumentFragment();
  for (const p of filtered) {
    const n=counts.get(p.id);
    const row=el('button','muni');
    row.dataset.id=p.id;
    row.setAttribute('aria-label',p.name+', '+p.district+', '+trailCountLabel(n));
    const swatch=el('span','key-swatch');
    swatch.style.setProperty('--tint',tint(n));
    const words=el('span');
    words.append(el('span','muni-name',p.name),el('span','district',p.district+' district'));
    row.append(swatch,words,el('span','counter',n));
    fragment.append(row);
  }
  if (!filtered.length) fragment.append(el('p','empty','No matching municipality or district.'));
  $('places').replaceChildren(fragment);
  $('places').scrollTop=0;
}
$('places').onclick=event=>{
  const row=event.target.closest('button[data-id]');
  if (row) selectPlace(row.dataset.id,{zoom:true,focus:true});
};
$('query').oninput=renderDirectory;
$('sort').onchange=renderDirectory;
circularOnly.onchange=()=>{
  refreshCounts();
  municipalities.setStyle(f=>style(f.properties));
  if (hover) layers.get(hover).getTooltip().update();
  redrawLabels();
  renderDirectory();
  if (selected) renderDetail(byId.get(selected));
};
renderDirectory();

const wikiRatings={
  '1':{face:'🙁',description:'Most of the route still needs mapping'},
  '2':{face:'😐',description:'Significant sections still need mapping'},
  '3':{face:'🙂',description:'One mapper reports completion, possibly with minor gaps'},
  '4':{face:'😄',description:'Two mappers have verified completion'}
};
for (const [score,rating] of Object.entries(wikiRatings)) {
  const item=el('li');
  const face=el('span','rating-face',rating.face);
  face.setAttribute('aria-hidden','true');
  item.append(face,score+'/4 · '+rating.description);
  $('mapping-legend').append(item);
}
function osmIndicator(trail) {
  const score=trail.wikiRating;
  const rating=wikiRatings[score];
  let status='No wiki mapping rating available';
  if (rating) status='Wiki mapping '+score+'/4 · '+rating.description;
  else if (score==='0') status='Wiki mapping 0/4 · No route relation recorded';
  else if (score==='X') status='Wiki status X · Route flagged as unavailable';

  const indicator=el(trail.relation ? 'a' : 'span','osm-indicator');
  const face=el('span','rating-face',rating?.face ?? '?');
  face.setAttribute('aria-hidden','true');
  indicator.append(face,el('span','osm-label','OSM'));
  if (trail.relation) {
    indicator.href='https://www.openstreetmap.org/relation/'+trail.relation;
    indicator.target='_blank';indicator.rel='noopener';
    indicator.title='View '+trail.name+' on OpenStreetMap. '+status;
  } else {
    indicator.setAttribute('role','img');
    indicator.title='No OpenStreetMap link available. '+status;
  }
  indicator.setAttribute('aria-label',indicator.title);
  return indicator;
}

function guideDetails(details,officialUrl) {
  const list=el('dl','guide-facts');
  for (const [label,value,source] of [
    ['Walking time',details.duration,details.source],
    ['Difficulty',details.difficulty,details.difficultySource || details.source]
  ]) {
    if (!value) continue;
    const item=el('div');
    const description=el('dd');
    if (source && source!==officialUrl) {
      const link=el('a',null,value);
      link.href=source;link.target='_blank';link.rel='noopener';
      description.append(link);
    } else {
      description.textContent=value;
    }
    item.append(el('dt',null,label),description);
    list.append(item);
  }
  return list;
}

function trailList(trails) {
  const list=el('ul','detail-list');
  for (const t of [...trails].sort((a,b)=>byName(a.code,b.code)||byName(a.name,b.name))) {
    const row=el('li','trail-row');
    const heading=el('div','trail-heading');
    heading.append(el('span','trail-code',t.code),osmIndicator(t));
    const name=el(t.officialUrl ? 'a' : 'span','trail-name',t.name);
    name.lang='pt';
    if (t.officialUrl) {
      name.href=t.officialUrl;name.target='_blank';name.rel='noopener';
    }
    row.append(heading,name);
    const facts=[];
    if (t.distance) facts.push(t.distance+' km');
    if (t.form) facts.push(t.form);
    if (t.status==='closed') facts.push('Flagged unavailable');
    if (facts.length) row.append(el('span','trail-meta',facts.join(' · ')));
    if (t.guideDetails) row.append(guideDetails(t.guideDetails,t.officialUrl));
    list.append(row);
  }
  return list;
}
function renderDetail(p) {
  const matching=matchingTrails(p);
  const active=matching.filter(t=>t.status==='listed');
  const closed=matching.filter(t=>t.status==='closed');
  const intro=el('div','detail-intro');
  const title=el('h2','detail-title',p.name);
  title.setAttribute('tabindex','-1');title.lang='pt';
  intro.append(el('div','eyebrow',p.district+' district'),title,el('p','detail-meta',trailCountLabel(active.length)));
  if (p.guide) {
    const guide=el('a','municipal-guide',p.guide.label || 'Municipal trail guide');
    if (/\.pdf(?:$|[?#])/i.test(p.guide.url)) guide.append(' (PDF)');
    guide.href=p.guide.url;
    guide.target='_blank';
    guide.rel='noopener';
    intro.append(guide);
  }
  const content=$('detail-content');
  content.replaceChildren(intro);
  if (active.length) content.append(trailList(active));
  else {
    let message='The atlas has no PR routes listed for this municipality.';
    if (circularOnly.checked) message='No trails in this count are marked circular.';
    else if (closed.length) message='Every listed PR route here is flagged unavailable.';
    content.append(el('p','empty no-trails',message));
  }
  if (closed.length) {
    const inactive=el('details','inactive');
    inactive.append(el('summary',null,closed.length+' unavailable '+plural(closed.length)),trailList(closed));
    content.append(inactive);
  }
  content.scrollTop=0;
  return title;
}
function selectPlace(id,{zoom=false,scroll=false,focus=false,history=true}={}) {
  if (!byId.has(id)) return;
  const previous=selected;
  selected=id;
  returnTo=id;
  restyle(previous);restyle(id);
  const layer=layers.get(id);
  layer.bringToFront();
  layer.closeTooltip();
  $('detail-filter').append($('route-filter'));
  $('browse').hidden=true;$('detail').hidden=false;
  const title=renderDetail(byId.get(id));
  if (zoom) map.fitBounds(layer.getBounds(),{padding:[50,55],maxZoom:10,animate:false});
  if (history && location.hash!=='#'+id) window.history.pushState(null,'','#'+id);
  if (focus) title.focus({preventScroll:true});
  if (scroll && mobile.matches) $('sidebar').scrollIntoView({block:'start'});
}
function overview({focus=false}={}) {
  const previous=selected;selected=null;restyle(previous);
  $('browse-filter').append($('route-filter'));
  $('browse').hidden=false;$('detail').hidden=true;home();
  if (focus) ($('places').querySelector('[data-id="'+returnTo+'"]') || $('query')).focus({preventScroll:true});
}
$('back').onclick=()=>{
  window.history.pushState(null,'',location.pathname+location.search);
  overview({focus:true});
};
$('view-map').onclick=()=>$('map').scrollIntoView({block:'start'});
function restoreLocation() {
  const id=location.hash.slice(1);
  if(byId.has(id)) selectPlace(id,{zoom:true,history:false});
  else overview();
}
window.addEventListener('popstate',restoreLocation);
if (location.hash) restoreLocation();

const dialog=$('data-dialog');
$('about').onclick=()=>dialog.showModal();
$('close-dialog').onclick=()=>dialog.close();
dialog.addEventListener('click',event=>{if(event.target===dialog){
  const b=dialog.getBoundingClientRect();
  if(event.clientX<b.left||event.clientX>b.right||event.clientY<b.top||event.clientY>b.bottom) dialog.close();
}});
