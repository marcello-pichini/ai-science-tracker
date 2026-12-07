const tr=(en,vars)=>globalThis.AST_t?AST_t(en,vars):en;
const LOCALE=globalThis.AST_INTL_LOCALE||'en-GB';
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date = value => new Date(value+'T00:00:00Z');
const format = value => value ? date(value).toLocaleDateString(LOCALE,{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}) : tr('Date unavailable');
const num = value => value==null?tr('Not available'):Number(value).toLocaleString(LOCALE,{maximumFractionDigits:2});
const LABELS={'Closed weights':tr('Closed weights'),'API access':tr('API access'),'Open weights (unrestricted)':tr('Open weights (unrestricted)'),'Unreleased':tr('Unreleased'),'Open weights':tr('Open weights'),'Open weights (restricted use)':tr('Open weights (restricted use)'),'Open weights (non-commercial)':tr('Open weights (non-commercial)'),'Hosted access (no API)':tr('Hosted access (no API)'),'Limited access':tr('Limited access'),'Other':tr('Other'),'Not stated':tr('Not stated'),'Benchmark release date':tr('Benchmark release date'),'Catalog publication date':tr('Catalog publication date'),'Language':tr('Language'),'Vision':tr('Vision'),'Multimodal':tr('Multimodal'),'Image generation':tr('Image generation'),'Biology':tr('Biology'),'Video':tr('Video'),'Audio':tr('Audio'),'Speech':tr('Speech'),'Robotics':tr('Robotics'),'Mathematics':tr('Mathematics'),'Games':tr('Games'),'Earth science':tr('Earth science'),'Software engineering':tr('Software engineering'),'World knowledge':tr('World knowledge'),'Reasoning / games':tr('Reasoning / games')};
const label=value=>LABELS[value]||value;
const n0 = value => Number(value).toLocaleString(LOCALE);
const pct = value => new Intl.NumberFormat(LOCALE,{style:'percent',maximumFractionDigits:2}).format(value/100);
const signed = value => (value>0?'+':'')+num(value);
const interval = m => m?.eci_low==null&&m?.eci_high==null?tr('Interval unavailable'):(m?.eci_low==null?tr('Lower bound unavailable'):num(m.eci_low))+'–'+(m?.eci_high==null?tr('Upper bound unavailable'):num(m.eci_high));
let start,end;
const state={lab:'OpenAI',baseline:'GPT-6 Sol',model:'GPT-6.1 Sol',period:'recent',query:'',onlyECI:false};
const presets=[
  ['Sol 6 → 6.1','GPT-6 Sol','GPT-6.1 Sol',tr('A version update')],
  ['Astra / Sol 6.1','GPT-6 Astra','GPT-6.1 Sol',tr('Different variants')],
  ['Luna / Sol 6','GPT-6 Luna','GPT-6 Sol',tr('Same source date')],
  ['Fable 5.1 → 5.2','Claude Fable 5.1','Claude Fable 5.2',tr('Another model line')],
  ['Flash 3.7 → 3.8','Gemini 3.7 Flash','Gemini 3.8 Flash',tr('Task-level trade-offs')]
];
let D,models=[],lookup,cadenceStats=[],selectedCadence='OpenAI',selectedDay=null;
const scoped=()=>models.filter(m=>state.lab==='All labs'||m.lab===state.lab);
const options=(rows,chosen)=>`<option value="">${tr('Choose a model')}</option>`+rows.map(m=>`<option value="${esc(m.id)}"${m.id===chosen?' selected':''}>${esc(m.name)}${m.eci==null?' · '+tr('no ECI'):''}</option>`).join('');
function preserveFocus(action){const id=document.activeElement.id;action();if(id)document.getElementById(id)?.focus({preventScroll:true});}
function selectLab(lab){
  state.lab=lab;state.query='';$('model-search').value='';
  const rows=scoped(),scored=rows.filter(m=>m.eci!=null);
  state.model=(scored[0]||rows[0])?.id||'';state.baseline=(scored[1]||rows[1])?.id||'';
  if(lab==='OpenAI'){state.baseline='GPT-6 Sol';state.model='GPT-6.1 Sol';}
  preserveFocus(render);if(lab!=='All labs')showCadence(lab);
}
function render(){
  if(!D)return;
  $('lab-tabs').innerHTML=['All labs',...D.labs].map((lab,i)=>{const rows=models.filter(m=>lab==='All labs'||m.lab===lab);return `<button type="button" id="lab-${i}" data-lab="${lab}" aria-pressed="${state.lab===lab}">${lab==='All labs'?tr('All labs'):lab}<span>${tr('{n} entries / {eci} ECI',{n:n0(rows.length),eci:n0(rows.filter(m=>m.eci!=null).length)})}</span></button>`;}).join('');
  $('lab-select').innerHTML=['All labs',...D.labs].map(lab=>{const n=models.filter(m=>lab==='All labs'||m.lab===lab).length;return `<option value="${lab}"${state.lab===lab?' selected':''}>${lab==='All labs'?tr('All labs'):lab} · ${tr('{n} entries',{n:n0(n)})}</option>`;}).join('');
  $('comparison-presets').innerHTML='<span>'+tr('Try a comparison')+'</span>'+presets.map((p,i)=>lookup.has(p[1])&&lookup.has(p[2])?`<button id="preset-${i}" type="button" data-preset="${i}" aria-pressed="${state.baseline===p[1]&&state.model===p[2]}">${p[0]}<small>${p[3]}</small></button>`:'').join('');
  const rows=scoped(),scored=rows.filter(m=>m.eci!=null),dates=rows.map(m=>m.date).filter(Boolean).sort();
  $('selection-coverage').textContent=tr('{lab}: {n} imported entries; {eci} with ECI ({coverage} coverage). Displayed benchmark availability: {withTask}/{n} entries with any task. Recorded years: {from}–{to}.',{lab:state.lab==='All labs'?tr('All labs'):state.lab,n:n0(rows.length),eci:n0(scored.length),coverage:pct(scored.length/Math.max(1,rows.length)*100),withTask:n0(rows.filter(m=>D.benchmarks.some(k=>m.benchmarks[k.id]?.score!=null)).length),from:dates[0]?.slice(0,4)||tr('unknown'),to:dates.at(-1)?.slice(0,4)||tr('unknown')});
  renderComparison();draw();renderInventory();shareSelection();
}
function shareSelection(){
  const url=new URL(location.href);
  for(const key of ['model','baseline','lab','period'])url.searchParams.set(key,state[key]);
  history.replaceState(null,'',url);
}
function applyPreset(index){
  const p=presets[index],a=lookup.get(p[1]),b=lookup.get(p[2]);
  state.lab=a.lab===b.lab?a.lab:'All labs';state.baseline=a.id;state.model=b.id;
  state.query='';$('model-search').value='';
  state.period=a.date<start||b.date<start?'all':'recent';$('plot-period').value=state.period;
  preserveFocus(render);if(state.lab!=='All labs')showCadence(state.lab);
}
function renderReadout(a,b){
  if(!a||!b){$('comparison-readout').innerHTML='<h3>'+tr('What this comparison tells you')+'</h3><p>'+tr('Choose a baseline and a comparison model to see capability, date and benchmark differences.')+'</p>';return;}
  const f=comparisonFacts(a,b,D.benchmarks),lines=[];
  let headline=tr('Choose two models to read the comparison.');
  if(f.delta==null)headline=tr('An ECI comparison is unavailable for at least one selected model.');
  else if(f.sameModel)headline=tr('The same source model is selected twice; the difference is zero by construction.');
  else if(f.delta===0)headline=tr('The point estimates are equal; this does not establish identical capabilities.');
  else headline=(f.delta>0?tr('The comparison model has an ECI estimate {n} points higher than the baseline.',{n:num(Math.abs(f.delta))}):tr('The comparison model has an ECI estimate {n} points lower than the baseline.',{n:num(Math.abs(f.delta))}));
  if(f.intervalsOverlap===true)lines.push(tr('The 90% credible intervals overlap. This alone neither proves equality nor establishes a reliable ranking.'));
  else if(f.intervalsOverlap===false)lines.push(tr('The displayed 90% credible intervals do not overlap. We have not calculated a joint probability or significance test for their difference.'));
  else lines.push(tr('An uncertainty interval is unavailable for at least one selected model.'));
  if(f.signedDays!=null)lines.push(f.signedDays===0?tr('Both models share a recorded date; this is not a measured generational interval.'):(f.signedDays>0?tr('The comparison model’s recorded date is {n} days later than the baseline’s date.',{n:n0(Math.abs(f.signedDays))}):tr('The comparison model’s recorded date is {n} days earlier than the baseline’s date.',{n:n0(Math.abs(f.signedDays))})));
  if(f.differentDateBases)lines.push(tr('The two dates use different definitions (benchmark release versus catalog publication); their spacing is not a verified launch interval.'));
  if(f.differentLabs)lines.push(tr('This is a cross-lab comparison, not a documented generational lineage.'));
  const availability=tr('Baseline: {a}/{total} displayed tasks; comparison: {b}/{total}; common: {common}/{total}. Missing scores are not zero. ',{a:n0(f.availableA),b:n0(f.availableB),common:n0(f.common),total:n0(f.total)});
  const summary=availability + (f.common?tr('{common} of {total} displayed benchmarks have scores for both models: {higher} higher, {lower} lower and {unchanged} unchanged for the comparison model.',{common:n0(f.common),total:n0(f.total),higher:n0(f.higher),lower:n0(f.lower),unchanged:n0(f.unchanged)}):tr('No common displayed task has scores for both models; task-level performance cannot be compared.'));
  $('comparison-readout').innerHTML=`<h3>${tr('What this comparison tells you')}</h3><p class="readout-headline">${esc(headline)}</p><div class="readout-grid"><div><h4>${tr('Capability estimate and dates')}</h4><ul>${lines.map(s=>`<li>${esc(s)}</li>`).join('')}</ul></div><div><h4>${tr('Task-level evidence')}</h4><p>${esc(summary)}</p><p>${tr('These counts cover only the displayed tasks. Scores use each model’s best observed configuration; they do not establish superiority under the same inference budget.')}</p><p><a href="#benchmark-heading">${tr('Inspect the benchmark changes')}</a> · <a href="#inventory-heading">${tr('Find another model')}</a></p></div></div>`;
}
function renderComparison(){
  const a=lookup.get(state.baseline),b=lookup.get(state.model),rows=scoped();
  const delta=a?.eci!=null&&b?.eci!=null?b.eci-a.eci:null;
  const gap=a?.date&&b?.date?Math.round(Math.abs(date(b.date)-date(a.date))/864e5):null;
  $('comparison').innerHTML=`<p class="descr">${tr('Choose explicit models, including different variants.')}</p><div class="comparison-selectors"><label class="date-picker">${tr('Baseline')}<select id="baseline-model">${options(rows,state.baseline)}</select></label><label class="date-picker">${tr('Comparison model')}<select id="comparison-model">${options(rows,state.model)}</select></label></div><h3>${esc(a?.name||tr('Choose a baseline'))}<span class="pair-arrow" aria-hidden="true">↓</span>${esc(b?.name||tr('Choose a comparison'))}</h3><div class="pair-stats"><div><strong>${delta==null?'—':signed(delta)}</strong><span>${tr('ECI points, comparison − baseline')}</span></div><div><strong>${gap==null?'—':n0(gap)}</strong><span>${tr('days between source dates')}</span></div></div><div class="eci-range"><span>${tr('{n} ECI',{n:num(a?.eci)})}</span><span>${tr('{n} ECI',{n:num(b?.eci)})}</span></div><div class="pair-dates"><time>${format(a?.date)}</time><time>${format(b?.date)}</time></div><p class="descr">${tr('Read the interpretation below for uncertainty, date order and task-level trade-offs.')}</p>`;
  $('pair-lab').textContent=b?.lab||state.lab;
  $('model-history').innerHTML=[a,b].filter(Boolean).map((m,i)=>`<article class="model-detail${i?' current-model':''}"><h3>${esc(m.name)}</h3><p class="model-meta">${esc(m.lab)} · ${format(m.date)} · ${esc(m.access?label(m.access):tr('Access not stated'))}</p><dl><div><dt>${tr('ECI / 90% credible interval')}</dt><dd>${num(m.eci)}${m.eci_low!=null&&m.eci_high!=null?' / '+num(m.eci_low)+'–'+num(m.eci_high):' / '+tr('interval unavailable')}</dd></div><div><dt>${tr('Date basis / model domain')}</dt><dd>${esc(label(m.date_basis))} / ${esc(m.domain?m.domain.split(',').map(x=>label(x.trim())).join(', '):tr('Domain not in source snapshot'))}</dd></div><div><dt>${tr('Parameters / training compute')}</dt><dd>${m.parameters==null?tr('Not in import'):num(m.parameters)} / ${m.compute_flop==null?tr('Not in import'):m.compute_flop.toExponential(2)+' FLOP'}</dd></div></dl><details class="source-details"><summary>${tr('{n} evaluation configurations',{n:n0(m.variants.length)})}</summary><ul>${m.variants.map(v=>`<li>${esc(v)}</li>`).join('')||`<li>${tr('No configuration IDs in source')}</li>`}</ul></details>${m.catalog_releases.length?`<details class="source-details"><summary>${tr('{n} original catalog labels',{n:n0(m.catalog_releases.length)})}</summary><ul>${m.catalog_releases.map(r=>`<li>${esc(r.name)} · ${format(r.date)}</li>`).join('')}</ul></details>`:''}<p class="source-links"><a href="${esc(D.source_url)}">${tr('Epoch data export (ZIP)')}</a>${m.catalog_link&&/^https:\/\//.test(m.catalog_link)?`<a href="${esc(m.catalog_link)}">${tr('Catalog source')}</a>`:''}</p>${m.lab_inferred?`<p class="descr">${tr('Lab attributed by model-family name; source organization is empty.')}</p>`:''}</article>`).join('');
  $('benchmark-chart').innerHTML=D.benchmarks.map(k=>{
    const av=a?.benchmarks[k.id],bv=b?.benchmarks[k.id],x=v=>12+v*2.16,change=av&&bv?bv.score-av.score:null;
    return `<div class="benchmark-row"><div><b>${esc(k.name)}</b><small>${esc(label(k.domain))} · ${av?pct(av.score):tr('Not available')} → ${bv?pct(bv.score):tr('Not available')}</small><details class="config-details source-details"><summary>${tr('Evaluation settings')}</summary><p>${tr('{label}:', {label: tr('Baseline')})} ${av?esc(av.variant):tr('Not available')}<br>${tr('{label}:', {label: tr('Comparison')})} ${bv?esc(bv.variant):tr('Not available')}</p></details></div><svg class="benchmark-track" viewBox="0 0 240 36" role="img" aria-label="${esc(tr('{name}: {from} to {to}',{name:k.name,from:av?pct(av.score):tr('not available'),to:bv?pct(bv.score):tr('not available')}))}"><line class="track-base" x1="12" x2="228" y1="16" y2="16"/>${[0,25,50,75,100].map(v=>`<line class="track-tick" x1="${x(v)}" x2="${x(v)}" y1="12" y2="20"/>`).join('')}${change==null?'':`<line class="track-change${change<0?' negative':''}" x1="${x(av.score)}" x2="${x(bv.score)}" y1="16" y2="16"/>`}${av?`<circle class="track-before" cx="${x(av.score)}" cy="16" r="5"/>`:''}${bv?`<circle class="track-after" cx="${x(bv.score)}" cy="16" r="5"/>`:''}<text x="12" y="34">0</text><text x="228" y="34" text-anchor="end">${pct(100)}</text></svg><strong class="benchmark-delta${change!=null&&change<0?' decline':''}">${change==null?tr('Unavailable'):tr('{n} pp',{n:signed(change)})}</strong></div>`;
  }).join('');
  $('benchmarks').innerHTML=`<thead><tr><th>${tr('Benchmark')}</th><th>${esc(a?.name||tr('Baseline'))}</th><th>${esc(b?.name||tr('Comparison'))}</th><th>${tr('Change')}</th></tr></thead><tbody>${D.benchmarks.map(k=>{const av=a?.benchmarks[k.id]?.score,bv=b?.benchmarks[k.id]?.score;return `<tr><th>${esc(k.name)}</th><td>${av==null?tr('Not available'):pct(av)}</td><td>${bv==null?tr('Not available'):pct(bv)}</td><td>${av==null||bv==null?'—':tr('{n} pp',{n:signed(bv-av)})}</td></tr>`;}).join('')}</tbody>`;
  renderReadout(a,b);
}
function fitPlotLabels(svg,width){
  svg.querySelectorAll('.selected-model-label').forEach(label=>{
    const bounds=label.getBBox(),x=Number(label.getAttribute('x'));
    if(bounds.x<4)label.setAttribute('x',x+4-bounds.x);
    else if(bounds.x+bounds.width>width-4)label.setAttribute('x',x+width-4-bounds.x-bounds.width);
  });
}
function draw(){
  if(!D)return;
  const all=scoped().filter(m=>m.eci!=null&&m.date),points=all.filter(m=>state.period==='all'||m.date>=start).sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id));
  const W=Math.max(260,Math.round($('progress-chart').clientWidth)),H=350,pad={l:38,r:18,t:32,b:38};
  if(!points.length){$('progress-chart').innerHTML=`<p class="vuoto">${tr('No ECI scores in this period. Use Full history or select another lab.')}</p>`;$('plot-caption').textContent=tr('No scored observations in this view.');return;}
  const first=state.period==='recent'?date(start):date(points[0].date),last=date(end),span=Math.max(864e5,last-first);
  const lo=Math.floor(Math.min(...points.map(m=>m.eci_low??m.eci))/10)*10,hi=Math.ceil(Math.max(...points.map(m=>m.eci_high??m.eci))/10)*10;
  const x=d=>pad.l+(date(d)-first)/span*(W-pad.l-pad.r),y=v=>H-pad.b-(v-lo)/Math.max(1,hi-lo)*(H-pad.t-pad.b);
  let svg=Array.from({length:5},(_,i)=>lo+(hi-lo)*i/4).map(v=>`<line class="griglia" x1="${pad.l}" x2="${W-pad.r}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${pad.l-8}" y="${y(v)+4}" text-anchor="end">${num(v)}</text>`).join('');
  svg+=Array.from({length:W<420?3:5},(_,i)=>{const n=W<420?2:4,t=new Date(+first+span*i/n);return `<text class="ax" x="${pad.l+(W-pad.l-pad.r)*i/n}" y="${H-10}" text-anchor="${i===0?'start':i===n?'end':'middle'}">${t.toLocaleDateString(LOCALE,{month:'short',year:'2-digit',timeZone:'UTC'})}</text>`;}).join('');
  const a=lookup.get(state.baseline),b=lookup.get(state.model);
  if(a?.eci!=null&&b?.eci!=null&&points.includes(a)&&points.includes(b))svg+=`<path class="comparison-connector" d="M${x(a.date)},${y(a.eci)} L${x(b.date)},${y(b.eci)}"/>`;
  svg+=points.map((m,i)=>{const active=m.id===state.model,base=m.id===state.baseline;return `<g id="point-${models.indexOf(m)}" class="model-point${active?' selected-point':''}${base?' baseline-point':''}" role="button" tabindex="${active||(!points.some(p=>p.id===state.model)&&i===0)?0:-1}" data-model="${models.indexOf(m)}" aria-label="${esc(m.name)}, ${esc(m.lab)}, ${format(m.date)}, ECI ${num(m.eci)}, ${esc(tr('90% credible interval'))}: ${esc(interval(m))}"><title>${esc(m.name)} · ${esc(m.lab)}\n${format(m.date)} · ECI ${num(m.eci)}\n${esc(tr('90% credible interval'))} ${esc(interval(m))}</title>${m.eci_low!=null&&m.eci_high!=null?`<line class="uncertainty" x1="${x(m.date)}" x2="${x(m.date)}" y1="${y(m.eci_low)}" y2="${y(m.eci_high)}"/>`:''}<circle class="hit" cx="${x(m.date)}" cy="${y(m.eci)}" r="10"/><circle class="mark" cx="${x(m.date)}" cy="${y(m.eci)}" r="${active||base?6:3}"/></g>`;}).join('');
  svg+=[a,b].filter(m=>m&&points.includes(m)).map((m,i)=>`<text class="selected-model-label" x="${Math.min(W-pad.r-4,Math.max(pad.l+4,x(m.date)))}" y="${Math.max(18,Math.min(H-pad.b-8,y(m.eci)+(i?-18:24)))}" text-anchor="${x(m.date)>W/2?'end':'start'}">${esc(m.name)} · ${num(m.eci)}</text>`).join('');
  $('progress-chart').innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="group" aria-label="${esc(tr('{n} ECI observations for {lab}; arrow keys navigate, Enter selects a model; vertical bars show 90% credible intervals.',{n:n0(points.length),lab:state.lab==='All labs'?tr('All labs'):state.lab}))}">${svg}</svg><p class="chart-legend">${tr('Hollow: baseline · Filled: comparison · Vertical lines: 90% credible intervals. Arrow keys move between models; Enter selects.')}</p>`;
  fitPlotLabels($('progress-chart').querySelector('svg'),W);
  $('plot-caption').textContent=tr('{n} of {total} dated ECI observations in view. Cropped ECI axis: {lo}–{hi}.',{n:n0(points.length),total:n0(all.length),lo:num(lo),hi:num(hi)});
  $('pair-overview').innerHTML='';
  $('plot-data').innerHTML=`<tr><th>${tr('Exact model')}</th><th>${tr('Date')}</th><th>ECI</th><th>${tr('90% interval')}</th></tr>`+points.map(m=>`<tr><td>${esc(m.name)}</td><td>${format(m.date)}</td><td>${num(m.eci)}</td><td>${interval(m)}</td></tr>`).join('');
}
function renderInventory(){
  const q=state.query.toLowerCase(),rows=scoped().filter(m=>(!state.onlyECI||m.eci!=null)&&(!q||(m.name+' '+m.lab+' '+m.variants.join(' ')).toLowerCase().includes(q)));
  $('inventory-count').textContent=tr('{n} of {total} source entries shown · {eci} with ECI',{n:n0(rows.length),total:n0(scoped().length),eci:n0(rows.filter(m=>m.eci!=null).length)});
  $('model-inventory').innerHTML=`<thead><tr><th>${tr('Exact model / version')}</th><th>${tr('Lab')}</th><th>${tr('Recorded date')}</th><th>${tr('ECI / 90% interval')}</th><th>${tr('Access')}</th><th>${tr('Evaluation configs')}</th></tr></thead><tbody>`+rows.map(m=>`<tr${m.id===state.model?' class="inventory-selected"':''}><th scope="row"><button type="button" class="model-link" id="row-${models.indexOf(m)}" data-model="${models.indexOf(m)}">${esc(m.name)}</button>${m.lab_inferred?`<small>${tr('Lab inferred from family name')}</small>`:''}</th><td>${esc(m.lab)}</td><td>${format(m.date)}<small>${esc(label(m.date_basis))}</small></td><td>${num(m.eci)}${m.eci!=null?'<small>'+interval(m)+'</small>':''}</td><td>${esc(m.access?label(m.access):tr('Not stated'))}</td><td>${n0(m.variants.length)}</td></tr>`).join('')+'</tbody>';
}
function computeCadence(){
  cadenceStats=D.labs.map(lab=>{const rows=models.filter(m=>m.lab===lab&&m.date&&m.date>=start&&m.date<=end),dates=[...new Set(rows.map(m=>m.date))].sort();const gaps=dates.slice(1).map((d,i)=>(date(d)-date(dates[i]))/864e5).sort((a,b)=>a-b),mid=Math.floor(gaps.length/2);return {lab,rows,dates,gaps,median:gaps.length?(gaps.length%2?gaps[mid]:(gaps[mid-1]+gaps[mid])/2):null};});
}
function showCadence(lab,day=null){
  selectedCadence=lab;selectedDay=day;const x=d=>10+(date(d)-date(start))/(date(end)-date(start))*240;
  $('cadence').innerHTML=`<h3>${tr('Recorded dates across eight labs')}</h3><p class="descr">${tr('Each dot is one source date; larger dots contain more entries. Arrow keys move between dates; Enter inspects.')}</p><div class="cadence-axis"><span>${tr('Lab / entries')}</span><div><span>${format(start)}</span><span>${format(end)}</span></div><span>${tr('Median gap')}</span></div>`+cadenceStats.map((s,labIndex)=>`<div class="cadence-row${s.lab===lab?' active':''}"><button type="button" id="cadence-lab-${labIndex}" data-cadence="${s.lab}" aria-pressed="${s.lab===lab}"><b>${s.lab}</b><small>${tr('{dates} dates · {n} entries',{dates:n0(s.dates.length),n:n0(s.rows.length)})}</small></button><svg viewBox="0 0 260 36" role="group" aria-label="${esc(tr('{lab}, {n} dates',{lab:s.lab,n:n0(s.dates.length)}))}"><line class="track-base" x1="10" x2="250" y1="18" y2="18"/>${s.dates.map((d,i)=>{const rows=s.rows.filter(m=>m.date===d);return `<g id="cadence-date-${labIndex}-${i}" role="button" tabindex="${i===s.dates.length-1?0:-1}" data-cadence="${s.lab}" data-date="${d}" aria-label="${esc(tr('{lab}, {date}, {n} entries',{lab:s.lab,date:format(d),n:n0(rows.length)}))}"><title>${format(d)} · ${rows.map(m=>esc(m.name)).join(', ')}</title><circle class="hit" cx="${x(d)}" cy="18" r="8"/><circle class="cadence-dot" cx="${x(d)}" cy="18" r="${Math.min(5,2+Math.log2(rows.length))}"/></g>`;}).join('')}</svg><span class="cadence-median">${s.median==null?tr('N/A'):tr('{n} d',{n:num(s.median)})}</span></div>`).join('');
  const s=cadenceStats.find(s=>s.lab===lab);
  $('release-title').textContent=lab+(day?' · '+format(day):' · '+tr('Latest 5 dates'));
  $('cadence-summary').innerHTML=`<label class="date-picker">${tr('Inspect a recorded date')}<select id="date-picker"><option value="">${tr('Latest 5 dates')}</option>${s.dates.slice().reverse().map(d=>`<option value="${d}"${d===day?' selected':''}>${format(d)}</option>`).join('')}</select></label><dl class="cadence-stats"><div><dt>${tr('Median gap')}</dt><dd>${s.median==null?tr('N/A'):tr('{n} d',{n:num(s.median)})}</dd></div><div><dt>${tr('Shortest / longest')}</dt><dd>${s.gaps.length?tr('{a} / {b} d',{a:n0(s.gaps[0]),b:n0(s.gaps.at(-1))}):tr('N/A')}</dd></div><div><dt>${tr('Entries / dates')}</dt><dd>${n0(s.rows.length)} / ${n0(s.dates.length)}</dd></div><div><dt>${tr('Observed gaps')}</dt><dd>${n0(s.gaps.length)}</dd></div></dl><p class="descr">${tr('These are observed source gaps. Missing releases and overlapping labels can change the summary; it is not a generation-speed ranking.')}</p>`;
  $('release-list').innerHTML=(day?[day]:s.dates.slice(-5).reverse()).map(d=>`<div class="release-date"><time>${format(d)}</time><span>${s.rows.filter(m=>m.date===d).map(m=>`<button class="model-link" data-model="${models.indexOf(m)}">${esc(m.name)}</button>`).join(', ')}</span></div>`).join('')||`<p>${tr('No recorded dates in this window.')}</p>`;
}
function chooseModel(index){
  const m=models[index],params=new URLSearchParams({model:m.id,baseline:state.baseline===m.id?'':state.baseline,lab:state.lab,period:m.date&&m.date<start?'all':state.period});
  Object.assign(state,linkedComparison(params,models,start));$('plot-period').value=state.period;
  preserveFocus(render);
}
document.addEventListener('click',e=>{if(!D)return;const b=e.target.closest('[data-preset],[data-lab],[data-model],[data-cadence]');if(!b)return;if(b.dataset.preset!==undefined)applyPreset(Number(b.dataset.preset));else if(b.dataset.lab)selectLab(b.dataset.lab);else if(b.dataset.model!==undefined)chooseModel(Number(b.dataset.model));else preserveFocus(()=>showCadence(b.dataset.cadence,b.dataset.cadence===selectedCadence&&b.dataset.date===selectedDay?null:b.dataset.date));});
document.addEventListener('keydown',e=>{
  if(!D)return;
  const b=e.target.closest('svg [data-model],svg [data-date]');if(!b)return;
  if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();const nodes=[...b.parentNode.querySelectorAll('[data-model],[data-date]')],n=nodes[Math.max(0,Math.min(nodes.length-1,nodes.indexOf(b)+(e.key==='ArrowRight'?1:-1)))];b.tabIndex=-1;n.tabIndex=0;n.focus();}
  else if(['Enter',' '].includes(e.key)){e.preventDefault();if(b.dataset.model!==undefined)chooseModel(Number(b.dataset.model));else{showCadence(b.dataset.cadence,b.dataset.date);$('release-title').focus();}}
});
document.addEventListener('change',e=>{
  if(!D)return;
  if(e.target.id==='lab-select'){selectLab(e.target.value);}
  else if(e.target.id==='baseline-model'||e.target.id==='comparison-model'){state[e.target.id==='baseline-model'?'baseline':'model']=e.target.value;const m=lookup.get(e.target.value);if(m?.date&&m.date<start){state.period='all';$('plot-period').value='all';}preserveFocus(render);}
  else if(e.target.id==='plot-period'){state.period=e.target.value;draw();shareSelection();}
  else if(e.target.id==='only-eci'){state.onlyECI=e.target.checked;renderInventory();}
  else if(e.target.id==='date-picker'){const day=e.target.value;preserveFocus(()=>showCadence(selectedCadence,day||null));}
});
$('model-search').addEventListener('input',e=>{if(!D)return;state.query=e.target.value;renderInventory();});
$('theme').onclick=()=>{const dark=document.documentElement.dataset.theme==='dark'||(!document.documentElement.dataset.theme&&matchMedia('(prefers-color-scheme: dark)').matches);document.documentElement.dataset.theme=dark?'light':'dark';};
window.addEventListener('resize',draw);
CatalogData.run(['model-progress','swe-bench'], loaded => {
  const data = loaded.data['model-progress'];
  SWEBench.init(loaded.data['swe-bench']);
  PublicBenchmarks.init(loaded);
  D=data;end=D.fetched_on;const windowStart=date(end);windowStart.setUTCFullYear(windowStart.getUTCFullYear()-1);start=windowStart.toISOString().slice(0,10);$('import-date').textContent=format(end);$('cadence-period').textContent=format(end);models=D.models;lookup=new Map(models.map(m=>[m.id,m]));
  $('coverage').textContent=tr('{n} source entries · {eci} with ECI · {labs} labs · snapshot retrieved {date}',{n:n0(models.length),eci:n0(models.filter(m=>m.eci!=null).length),labs:n0(D.labs.length),date:format(D.fetched_on)});
  $('source-coverage').textContent=tr('{n} lab assignments rely on family names because source organizations are empty; they are marked in the inventory.',{n:n0(models.filter(m=>m.lab_inferred).length)});
  Object.assign(state,linkedComparison(new URLSearchParams(location.search),models,start)||{});$('plot-period').value=state.period;
  render();computeCadence();showCadence(state.lab==='All labs'?(lookup.get(state.model)?.lab||'OpenAI'):state.lab);
}, {groups:['public-benchmarks'], clear:() => {
  D = null; models = []; lookup = new Map(); cadenceStats = []; start = undefined; end = undefined; selectedCadence = null; selectedDay = null;
  SWEBench.reset(); PublicBenchmarks.reset();
  ['model-history','benchmark-chart','benchmarks','model-inventory','progress-chart','comparison','comparison-presets','comparison-readout','lab-tabs','lab-select','plot-data','pair-overview','selection-coverage','plot-caption','pair-lab','inventory-count','source-coverage','cadence','cadence-summary','release-list','import-date','cadence-period'].forEach(id => $(id).replaceChildren());
  $('release-title').textContent = tr('Publication dates');
  $('coverage').textContent = tr('No validated snapshot loaded.');
}});

$('clear-model-search').onclick=()=>{if(!D)return;state.query='';state.onlyECI=false;$('model-search').value='';$('only-eci').checked=false;renderInventory();};
