"use strict";
async function boot() {
  const el = id => document.getElementById(id);
  const esc = v => String(v ?? "—").replace(/[&<>"']/g, x => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x]));
  const link = (url, label) => `<a href="${esc(url)}" rel="noopener noreferrer" target="_blank">${esc(label)}</a>`;
  const empty = message => `<p class="empty">${esc(message)}</p>`;
  const api = async (path, payload) => {
    const response = await fetch("/api/"+path, payload ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)} : {});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Request failed");
    return result;
  };
  const catalog = await api("catalog");
  const events = new Map(catalog.events.map(e => [e.id,e]));
  let team = catalog.teams.find(t=>t.id==="godlike");
  let revision = 0;
  const options = entries => entries.map(entry => {
    const [value,label] = Array.isArray(entry) ? entry : [entry,entry];
    return `<option value="${esc(value)}">${esc(label)}</option>`;
  }).join("");
  const filter = (group, key, title, entries) =>
    `<label>${esc(title)}<select data-key="${key}" id="${group}-${key}">${options([["","All"],...entries])}</select></label>`;
  const collect = id => Object.fromEntries([...el(id).querySelectorAll("select")].map(s=>[s.dataset.key,s.value]));
  const shared = [["stage","Stage",catalog.stages],["tier","Tier",["S","A","B","C","Unrated"]],["category","Organizer",["Official","Third-party"]]];
  el("resultFilters").innerHTML=shared.map(a=>filter("result",...a)).join("");
  el("reviewFilters").innerHTML=[...shared,["event_id","Event",catalog.events.map(e=>[e.id,e.name])],["map","Map",catalog.maps],["pull","Circle at reveal",["Inside","Split","Outside"]]].map(a=>filter("review",...a)).join("");
  function resultTable(){
    const f=collect("resultFilters");
    const results=catalog.results.filter(r=>{
      const e=events.get(r.event_id);
      return r.team_id===team.id && (!f.stage || r.stage===f.stage) && (!f.tier || (e.tier || "Unrated")===f.tier) && (!f.category || e.category===f.category);
    }).sort((a,b)=>events.get(b.event_id).end_date.localeCompare(events.get(a.event_id).end_date));
    el("count").textContent=`${results.length} sourced stage results`;
    el("results").innerHTML=results.map(r=>`<tr><td>${link(r.source,events.get(r.event_id).name)}</td><td>${esc(r.stage)}</td>${["placement","matches","wins","finish_points","points"].map(k=>`<td>${esc(r[k])}</td>`).join("")}</tr>`).join("") || '<tr><td colspan="7">No sourced results match these filters.</td></tr>';
  }
  const filters=()=>({team_id:team.id,...collect("reviewFilters")});
  const clock=n=>n==null?"—":`${Math.floor(n/60)}:${String(n%60).padStart(2,"0")}`;
  function footage(r){
    const u=new URL(r.source);
    if(["www.youtube.com","youtube.com","youtu.be","m.youtube.com"].includes(u.hostname))u.searchParams.set("t",r.vod_second+"s");
    return link(u.href,`Footage · ${clock(r.vod_second)}`);
  }
  function route(r,i){
    const path=[r.origin,r.via,r.destination].filter(Boolean).map(esc).join(" → ") || "Route unobserved";
    return `<div class="route"><div class="routehead"><strong>${esc(events.get(r.event_id).name)} · ${esc(r.stage)} · M${r.round_no} · Z${r.phase}</strong>${footage(r)}</div><small>${esc(r.map)} · ${r.inside}/${r.alive} inside at reveal · ${esc(r.mode)} · ${esc(r.shape)}</small><p>${path}</p><small>Reveal ${clock(r.reveal)} · Departure ${clock(r.depart)} · First entry ${clock(r.entry)} · Majority entry ${clock(r.majority)} · Entry losses ${esc(r.losses)} · Zone finishes ${esc(r.finishes)}</small><button type="button" data-edit="${i}">Edit review</button></div>`;
  }
  let shown=[];
  async function analysis(){
    const rev=++revision;
    el("noteText").textContent="";
    const a=await api("analysis",filters());
    if(rev!==revision)return;
    shown=a.reviews;
    const max=Math.max(1,...a.zones.map(z=>z.finishes||0));
    el("zones").innerHTML=a.zones.length?`<div class="bars">${a.zones.map(z=>`<div class="bar"><strong>${esc(z.finishes)}</strong><i style="height:${(z.finishes||0)/max*76}px"></i>Z${z.phase}<br><small>${z.scored}/${z.reviews}</small></div>`).join("")}</div><small>Counted phases / reviewed phases. Blank counts are unknown.</small>`:empty("Zone totals appear after the first footage review.");
    el("pulls").innerHTML=a.pulls.length?a.pulls.map(p=>`<p><strong>${esc(p.pull)}</strong> · ${p.reviews} phases · median majority entry ${p.median_entry_seconds==null?"—":p.median_entry_seconds+" s"} (${p.timed} timed)</p>`).join(""):empty("Review a circle reveal to compare inside, split and outside starts.");
    el("routes").innerHTML=shown.map(route).join("") || empty("No sourced routes for this selection. Log a phase with a footage timestamp.");
    el("summarize").disabled=!catalog.ai || !shown.length;
    el("aiHint").textContent=catalog.ai?"Generate a note from this selection’s reviewed phases.":"Enable NVIDIA Inkling 2 Mini with NVIDIA_API_KEY in .env.";
  }
  el("routes").onclick=e=>{if(e.target.dataset.edit!==undefined)openForm(shown[Number(e.target.dataset.edit)])};
  const fail=e=>{el("status").textContent=e.message};
  el("resultFilters").onchange=resultTable;
  el("reviewFilters").onchange=()=>analysis().catch(fail);
  el("summarize").onclick=async()=>{
    const rev=revision;
    el("summarize").disabled=true;
    el("noteText").textContent="Generating scouting note…";
    try{
      const a=await api("summary",filters());
      if(rev===revision)el("noteText").innerHTML=`<p>${esc(a.note)}</p>${a.sources.map((r,i)=>`[${i+1}] ${esc(events.get(r.event_id).name)} · ${esc(r.stage)} · M${r.round_no} Z${r.phase} ${footage(r)}`).join("<br>")}`;
    }catch(e){if(rev===revision)el("noteText").textContent=e.message}
    finally{if(rev===revision)el("summarize").disabled=false}
  };
  function calendar(){
    const now=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Kolkata",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
    const when=el("when").value;
    const list=catalog.events.filter(e=>e.game===team.game && (when==="All" || (when==="Past"?e.end_date<now:e.end_date>=now))).sort((a,b)=>when==="Past"?b.end_date.localeCompare(a.end_date):a.start_date.localeCompare(b.start_date));
    el("events").innerHTML=list.map(e=>`<div class="event"><div><strong>${link(e.source,e.name)}</strong><small>${esc(e.organizer)} · ${esc(e.category)} · ${esc(e.tier?e.tier+" tier":"Tier unassigned")}</small></div><span>${esc(e.start_date)} – ${esc(e.end_date)}</span></div>`).join("") || empty("No events listed in this date range.");
  }
  el("when").onchange=calendar;
  el("search").oninput=()=>{
    const q=el("search").value.trim().toLowerCase();
    el("searchResults").hidden=!q;
    const matches=catalog.teams.filter(t=>[t.name,t.aliases,t.region].join(" ").toLowerCase().includes(q));
    el("searchResults").innerHTML=matches.map(t=>`<button data-team="${esc(t.id)}">${esc(t.name)} · ${esc(t.region)}</button>`).join("") || "No tracked teams match.";
  };
  el("searchResults").onclick=e=>{
    const match=catalog.teams.find(t=>t.id===e.target.dataset.team);
    if(!match)return;
    team=match;el("teamName").textContent=team.name;el("teamMeta").textContent=`${team.region} / ${team.game} / Tracking since 2024`;
    el("search").value="";el("searchResults").hidden=true;resultTable();analysis().catch(fail);calendar();location.hash="#overview";
  };
  const fields=[
    "Match",["event_id","Tournament",catalog.events.map(e=>[e.id,e.name])],["stage","Stage",catalog.stages],["round_no","Match number","number",true],["map","Map",catalog.maps],["phase","Zone number","number",true],
    "Circle reveal",["alive","Players alive","number",true],["inside","Players inside new circle","number",true],["reveal","Reveal time (s)","number",true],
    "Route",["origin","From","text"],["via","Via / waypoints","text"],["destination","To","text"],["mode","Movement",catalog.modes],["shape","Formation",catalog.shapes],
    "Timing and outcomes",["depart","Departure (s)","number"],["entry","First outside player enters (s)","number"],["majority","Majority inside (s)","number"],["losses","Players lost during entry","number"],["finishes","Confirmed finishes this zone","number"],
    "Evidence",["source","Footage URL","url",true],["vod_second","Footage timestamp (s)","number",true]];
  el("fields").innerHTML=fields.map(f=>{
    if(typeof f==="string")return `<h3>${esc(f)}</h3>`;
    const [name,label,type,required]=f;
    return `<label>${esc(label)}${Array.isArray(type)?`<select name="${name}">${options(type)}</select>`:`<input name="${name}" type="${type}" ${required?"required":""} ${type==="number"?'min="0" step="1"':""}>`}</label>`;
  }).join("");
  function openForm(r){
    const form=el("reviewForm");form.reset();el("formError").textContent="";
    if(r){for(const [k,v] of Object.entries(r))if(form.elements[k])form.elements[k].value=v??""}
    else{form.elements.event_id.value="bmps24";form.elements.stage.value="Grand finals"}
    el("editor").showModal();
  }
  el("openReview").onclick=()=>openForm();
  el("close").onclick=()=>el("editor").close();
  el("reviewForm").onsubmit=async e=>{
    e.preventDefault();
    try{
      await api("reviews",{...Object.fromEntries(new FormData(e.target)),team_id:team.id});
      el("editor").close();el("status").textContent="Phase review saved.";await analysis();
    }catch(err){el("formError").textContent=err.message}
  };
  function nav(){document.querySelectorAll("nav a").forEach(a=>a.classList.toggle("active",a.hash===(location.hash||"#overview")))}
  window.addEventListener("hashchange",nav);nav();resultTable();calendar();await analysis();
}
boot().catch(error => { document.getElementById("status").textContent = "Unable to load workspace. " + error.message; });