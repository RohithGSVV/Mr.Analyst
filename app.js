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

  function matchLab(report){
    el("matchTitle").textContent=report.title;
    el("matchResult").innerHTML=link(report.result_url,report.result);
    const moments=el("moments");
    function show(i){
      const s=report.samples[i], m=s.measurement;
      [...moments.children].forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
      const marker=m?.radius_fraction!=null;
      const caption=marker ? `${Math.round(m.radius_fraction*100)}% of radius from centre` :
        (m?.circle?"Marker obscured":"Position unavailable");
      const diagram=m?.circle?`<svg viewBox="-120 -120 240 240" aria-hidden="true">
        <circle r="98" fill="#20483e" stroke="#f2f7e9" stroke-width="2"/>
        <g stroke="#a1c4b8" opacity=".55" fill="none" stroke-dasharray="4 5">
          <circle r="49"/><path d="M0 -98V98M-98 0H98"/>
        </g>
        <circle r="3" fill="#fff"/>
        <text y="-105" text-anchor="middle" fill="#d7eac2" font-size="13">N</text>
        ${marker?`<circle cx="${98*m.dx}" cy="${98*m.dy}" r="9" fill="#ff9d44" stroke="#fff" stroke-width="2"/>`:""}
      </svg>`:"";
      el("circleView").innerHTML=diagram+`<div><strong>${caption}</strong><br><small>${m?.circle?`White edge detected at ${m.circle.support}% of angles`:"No reliable circle for this frame"}</small></div>`;
      const lines=["map","gameplay"].map(feed=>{
        const second=s[feed+"_second"];
        if(second==null)return "";
        const name=feed==="map"?"Map":"Gameplay";
        return `<p>${link(report[feed+"_url"]+"&t="+second+"s",name+" ↗")} · ${esc(s[feed+"_note"])}</p>`;
      });
      el("moment").innerHTML=`<h3>${esc(s.title)}</h3>
        <small>${s.phase?`Zone ${s.phase} · ${s.bars} green bars`:"Map only"} · ${s.finishes==null?"Finish tally unknown":`${s.finishes} cumulative finishes`}</small>
        ${lines.join("")}`;
    }
    report.samples.forEach((sample,i)=>{
      const b=document.createElement("button");
      b.type="button";
      b.textContent=sample.clock||"Map · "+sample.finishes+" finish"+(sample.finishes===1?"":"es");
      b.title=sample.title;
      b.onclick=()=>show(i);
      moments.appendChild(b);
    });
    show(2);
  }

  function frameLab(){
    const clip=el("clip"), player=el("player"), canvas=el("preview"), go=el("inspect");
    const ctx=canvas.getContext("2d",{willReadFrequently:true}), output=el("reading");
    let url, media, version=0;
    function clear(){
      ++version;
      output.textContent="";
      canvas.hidden=true;
    }
    function preview(){
      ctx.drawImage(media,0,0,canvas.width,canvas.height);
      canvas.hidden=false;
    }
    function failed(){
      output.textContent="Cannot open this file. Try a PNG or a browser-compatible MP4.";
      go.disabled=true;
    }
    clip.onchange=()=>{
      clear();
      go.disabled=true;
      player.pause();
      player.hidden=true;
      player.removeAttribute("src");
      player.load();
      if(url)URL.revokeObjectURL(url);
      const file=clip.files[0];
      if(!file)return;
      url=URL.createObjectURL(file);
      const video=file.type.startsWith("video/");
      media=video?player:new Image();
      const current=media;
      media.onerror=()=>{if(current===media)failed()};
      media[video?"onloadeddata":"onload"]=()=>{
        if(current!==media)return;
        const ratio=video?player.videoWidth/player.videoHeight:media.naturalWidth/media.naturalHeight;
        if(Math.abs(ratio-16/9)>.04){
          output.textContent="Choose an uncropped 16:9 frame.";
          return;
        }
        go.disabled=false;
        if(video)player.hidden=false;
        else preview();
      };
      media.src=url;
    };
    player.onplay=player.onseeking=clear;
    el("layout").onchange=()=>{
      clear();
      if(media && media!==player && !go.disabled)preview();
    };
    go.onclick=async()=>{
      player.pause();
      if(media===player && (player.seeking||player.readyState<2)){
        output.textContent="Wait for the video to finish seeking.";
        return;
      }
      const id=++version, layout=el("layout").value;
      output.textContent="Checking frame…";
      try{
        preview();
        const response=await fetch("/api/vision/"+layout,{method:"POST",headers:{"Content-Type":"application/octet-stream"},
          body:ctx.getImageData(0,0,canvas.width,canvas.height).data});
        const r=await response.json();
        if(id!==version)return;
        if(!response.ok)throw new Error(r.error);
        if(layout!=="map"){
          const names=layout==="duel"?["Left","Right"]:r.bars.map((_,i)=>"Row "+(i+1));
          output.textContent=r.bars.length?"Green bars · "+r.bars.map((n,i)=>names[i]+" "+(n??"—")).join(" / ")+". Check team order. A dash means unreadable.":"No matching status panel detected.";
          return;
        }
        const ring=(point,radius,color)=>{
          ctx.beginPath();
          ctx.arc(320+point.x,point.y,radius,0,2*Math.PI);
          ctx.strokeStyle=color;
          ctx.lineWidth=4;
          ctx.stroke();
        };
        if(r.circle)ring(r.circle,r.circle.radius,"#dcff67");
        if(r.marker)ring(r.marker,13,"#ff9933");
        const label=r.circle?`Circle edge visible at ${r.circle.support}% of angles.`:"No reliable circle.";
        output.textContent=label+(r.radius_fraction!=null?` Orange marker ≈ ${Math.round(r.radius_fraction*100)}% of radius from centre. Check the team label.`:" Relative position unknown.");
      }catch(error){if(id===version)output.textContent=error.message}
    };
  }
  matchLab(catalog.match_report);
  frameLab();

  const events = new Map(catalog.events.map(e => [e.id,e]));
  let team = catalog.teams.find(t=>t.id===sessionStorage.getItem("team")) || catalog.teams.find(t=>t.id==="godlike");
  let revision = 0;
  const options = entries => entries.map(entry => {
    const [value,label] = Array.isArray(entry) ? entry : [entry,entry];
    return `<option value="${esc(value)}">${esc(label)}</option>`;
  }).join("");
  const filter = (group, key, title, entries) =>
    `<label>${esc(title)}<select data-key="${key}" id="${group}-${key}">${options([["","All"],...entries])}</select></label>`;
  const collect = id => Object.fromEntries([...el(id).querySelectorAll("select")].map(s=>[s.dataset.key,s.value]));
  const shared = [["stage","Stage",catalog.stages],["tier","Tier",[...new Set(["S","A","B","C",...catalog.events.map(e=>e.tier||"Unrated")])]],["category","Organizer",["Official","Third-party"]]];
  el("reviewFilters").innerHTML=[...shared,["event_id","Event",catalog.events.map(e=>[e.id,e.name])],["map","Map",catalog.maps],["pull","Circle at reveal",["Inside","Split","Outside"]]].map(a=>filter("review",...a)).join("");
  const teamsById = new Map(catalog.teams.map(t => [t.id,t]));
  const rankings = new Map(catalog.rankings.map(r => [r.team_id,r]));
  const label = r => events.get(r.event_id).name;
  const stageKey = r => JSON.stringify([r.event_id,r.stage]);
  const newest = (a,b) => events.get(b.event_id).end_date.localeCompare(events.get(a.event_id).end_date)
    || catalog.stages.indexOf(b.stage)-catalog.stages.indexOf(a.stage);
  const stages = new Map();
  for(const r of [...catalog.results].sort(newest)){
    const key = stageKey(r);
    if(!stages.has(key)) stages.set(key,[]);
    stages.get(key).push(r);
  }
  const availableYears = [...new Set(catalog.results.map(r => events.get(r.event_id).end_date.slice(0,4)))].sort().reverse();
  const recordFilters = [["year","Season",availableYears],...shared];
  el("resultFilters").innerHTML = recordFilters.map(a=>filter("result",...a)).join("");
  const valid = values => values.filter(Number.isFinite);
  function average(values){
    const numbers = valid(values);
    if(!numbers.length) return "—";
    return (numbers.reduce((sum,v)=>sum+v,0)/numbers.length).toFixed(1);
  }
  function median(values){
    const nums = valid(values).sort((a,b)=>a-b);
    if(!nums.length) return null;
    const mid = Math.floor(nums.length/2);
    return (nums[mid]+nums[nums.length-1-mid])/2;
  }
  const podiums = items => items.filter(r=>r.placement>=1 && r.placement<=3).length;
  const stageName = row => `${label(row)} · ${row.stage}`;
  const teamButton = id => `<button type="button" class="textBtn" data-profile="${esc(id)}">${esc(teamsById.get(id).name)}</button>`;
  const stageButton = r => `<button class="textBtn" type="button" data-board="${esc(stageKey(r))}">${esc(label(r))}</button>`;
  function filteredResults(){
    const f = collect("resultFilters");
    return catalog.results.filter(r=>{
      const event = events.get(r.event_id);
      return (!f.year || event.end_date.startsWith(f.year)) &&
             (!f.stage || r.stage===f.stage) &&
             (!f.tier || (event.tier||"Unrated")===f.tier) &&
             (!f.category || event.category===f.category);
    }).sort(newest);
  }
  function chart(items){
    const max = Math.max(1,...valid(items.map(r=>r.points)));
    el("scoreChart").innerHTML = items.map(r=>{
      const known = Number.isFinite(r.finish_points) && r.finish_points<=r.points;
      const total = r.points;
      const width = known && total ? r.finish_points/total*100 : 0;
      const breakdown = known ? `${r.finish_points} finish, ${total-r.finish_points} remaining` : "Breakdown unavailable";
      const title = `${stageName(r)} · ${total??"Unknown"} total · ${breakdown}`;
      return `<button class="scoreLine" type="button" title="${esc(title)}" aria-label="${esc(title)}" data-board="${esc(stageKey(r))}">
        <span>${esc(label(r))}<small>${esc(r.stage)}</small></span>
        <span class="track"><span class="segments ${known?"":"unassigned"}" style="width:${(total??0)*100/max}%"><span style="width:${width}%"></span></span></span>
        <b>${esc(total)}</b></button>`;
    }).join("") || empty("No scores in this selection.");
  }
  function snapshot(items){
    const ranked = items.filter(r=>Number.isFinite(r.placement));
    const scored = items.filter(r=>Number.isFinite(r.finish_points) && r.points>0);
    const total = scored.reduce((sum,r)=>sum+r.points,0);
    const finish = scored.reduce((sum,r)=>sum+r.finish_points,0);
    const pct = total ? Math.round(100*finish/total)+"%" : "—";
    const cards = [
      ["Stages",items.length,`${new Set(items.map(r=>r.event_id)).size} tournaments`],
      ["Average place",average(ranked.map(r=>r.placement)),`${ranked.length} ranked stages`],
      ["Podiums",ranked.length?`${podiums(ranked)} / ${ranked.length}`:"—","Top-three finishes"],
      ["Finish point share",pct,`${scored.length} stages with breakdowns`]
    ];
    el("snapshot").innerHTML = cards.map(([name,value,caption])=>
      `<div><small>${name}</small><strong>${value}</strong><small>${caption}</small></div>`).join("");
    const notes = [];
    if(ranked.length){
      const best = Math.min(...ranked.map(r=>r.placement));
      const leaders = ranked.filter(r=>r.placement===best);
      notes.push(`<strong>Best result</strong><p>Placed #${best} in ${leaders.map(r=>esc(stageName(r))).join(", ")}.</p>`);
    }
    const fields = items.filter(r=>Number.isFinite(r.points) && stages.get(stageKey(r)).filter(t=>Number.isFinite(t.points)).length>=2);
    if(fields.length){
      const latest = fields[0];
      const scores = valid(stages.get(stageKey(latest)).map(r=>r.points));
      const middle = median(scores);
      const diff = latest.points-middle;
      const delta = diff===0?"matched":`was ${Math.abs(diff)} points ${diff>0?"above":"below"}`;
      notes.push(`<strong>Latest field comparison</strong><p>At ${esc(stageName(latest))}, the team scored ${latest.points} points. That ${delta} the median of ${middle} across ${scores.length} recorded teams.</p>`);
    }
    const comparable = items.filter(r=>{
      const field = stages.get(stageKey(r));
      return field.length >= 2 && Number.isFinite(r.placement) &&
        field.every(t=>Number.isFinite(t.finish_points) && Number.isFinite(t.placement));
    });
    if(comparable.length){
      const example = comparable.map(row=>{
        const group = stages.get(stageKey(row));
        const finishRank = 1+group.filter(r=>r.finish_points>row.finish_points).length;
        const tied = group.filter(r=>r.finish_points===row.finish_points).length>1;
        return {row,finishRank,tied,gap:Math.abs(finishRank-row.placement)};
      }).sort((a,b)=>b.gap-a.gap)[0];
      if(example.gap){
        const {row,finishRank,tied}=example;
        notes.push(`<strong>Finish points vs. placement</strong><p>The widest gap was at ${esc(stageName(row))}. The team ranked ${tied?"joint ":""}#${finishRank} on finish points and #${row.placement} overall.</p>`);
      }
    }
    if(scored.length){
      notes.push(`<strong>Scoring mix</strong><p>Finishes accounted for ${finish} of ${total} points in the ${scored.length} stages with a known breakdown. Other points can include placement and bonuses.</p>`);
    }
    el("insights").innerHTML = notes.join("") || empty("No stage breakdowns for this selection. Check the ranking snapshot or change the filters.");
  }
  function resultTable(){
    const items = filteredResults().filter(r=>r.team_id===team.id);
    el("count").textContent=`${items.length} sourced stage results`;
    el("results").innerHTML=items.map(r=>`<tr><td>${stageButton(r)}</td><td>${esc(r.stage)}</td>
      ${["placement","matches","wins","finish_points","points"].map(k=>`<td>${esc(r[k])}</td>`).join("")}
      <td>${link(r.source,"Source")}</td></tr>`).join("") || '<tr><td colspan="8">No sourced results match these filters.</td></tr>';
    chart(items);
    snapshot(items);
    comparison();
  }
  function opponents(){
    const previous = el("opponent").value;
    const own = new Set(catalog.results.filter(r=>r.team_id===team.id).map(stageKey));
    const overlap = new Map();
    for(const row of catalog.results){
      if(own.has(stageKey(row))) overlap.set(row.team_id,(overlap.get(row.team_id)||0)+1);
    }
    const candidates = catalog.teams.filter(t=>t.id!==team.id).sort((a,b)=>
      (overlap.get(b.id)||0)-(overlap.get(a.id)||0) ||
      (rankings.get(a.id)?.rank_no??Infinity)-(rankings.get(b.id)?.rank_no??Infinity) ||
      a.name.localeCompare(b.name));
    el("opponent").innerHTML=options(candidates.map(t=>[t.id,t.name]));
    if(candidates.some(t=>t.id===previous))el("opponent").value=previous;
    el("opponent").disabled=!candidates.length;
  }
  function comparison(){
    const other = teamsById.get(el("opponent").value);
    const scope = Object.values(collect("resultFilters")).filter(Boolean);
    el("scope").textContent = `Team form filters · ${scope.join(" · ")||"All seasons and stages"}. Each row compares the same tournament and stage.`;
    if(!other){
      el("comparison").innerHTML=empty("A second team is required to compare results.");
      return;
    }
    const pairs = [];
    for(const a of filteredResults().filter(r=>r.team_id===team.id)){
      const b = stages.get(stageKey(a)).find(r=>r.team_id===other.id);
      if(b)pairs.push([a,b]);
    }
    if(!pairs.length){
      el("comparison").innerHTML=empty(`No shared stage results for ${team.name} and ${other.name} in this selection.`);
      return;
    }
    const ranked = pairs.filter(pair=>pair.every(r=>Number.isFinite(r.placement)));
    const ahead = ranked.filter(([a,b])=>a.placement<b.placement).length;
    const behind = ranked.filter(([a,b])=>a.placement>b.placement).length;
    const format = r => `<td>${Number.isFinite(r.placement)?"#"+r.placement:"—"}</td><td>${esc(r.finish_points)}</td><td>${esc(r.points)}</td>`;
    const list = pairs.map(([a,b])=>{
      const gap = Number.isFinite(a.points) && Number.isFinite(b.points)?a.points-b.points:null;
      return `<tr><td>${stageButton(a)}<small>${esc(a.stage)}</small></td>${format(a)}${format(b)}
        <td class="${gap>0?"ahead":""}">${gap>0?"+":""}${esc(gap)}</td></tr>`;
    }).join("");
    const name = esc(team.name);
    const rival = esc(other.name);
    const text = ranked.length ? `${name} placed higher ${ahead} times and ${rival} placed higher ${behind} times across ${ranked.length} stages with both placements recorded.` : "Placements unavailable.";
    el("comparison").innerHTML = `<div class="matchup"><strong>${pairs.length} shared stages</strong><span>${text}</span></div>
      <div class="tablewrap"><table class="versus">
        <thead><tr><th></th><th colspan="3">${name}</th><th colspan="3">${rival}</th><th></th></tr>
        <tr><th>Event</th><th>Rank</th><th>Finish pts</th><th>Total</th><th>Rank</th><th>Finish pts</th><th>Total</th><th>Point gap¹</th></tr></thead>
        <tbody>${list}</tbody></table></div><small>¹ ${name} minus ${rival}. A positive gap favours ${name}.</small>`;
  }
  function board(){
    const selected = stages.get(el("eventStage").value);
    if(!selected){
      el("boardNote").textContent="No standings available.";
      el("board").innerHTML="";
      return;
    }
    const items = [...selected].sort((a,b)=>(a.placement??Infinity)-(b.placement??Infinity));
    const leader = items.find(r=>r.placement===1);
    const source = items[0].source;
    el("boardNote").innerHTML=`${items.length} recorded ${items.length===1?"team":"teams"} · ${esc(events.get(items[0].event_id).end_date)} · ${link(source,"Published results")}`;
    el("board").innerHTML=items.map(r=>{
      const gap = Number.isFinite(leader?.points)&&Number.isFinite(r.points)?leader.points-r.points:null;
      return `<tr class="${r.team_id===team.id?"chosen":""}"><td>${esc(r.placement)}</td><td>${teamButton(r.team_id)}</td>
        <td>${esc(r.wins)}</td><td>${esc(r.finish_points)}</td><td>${esc(r.points)}</td><td>${esc(gap)}</td></tr>`;
    }).join("");
  }
  const directory = catalog.teams.map(t=>{
    const records = catalog.results.filter(r=>r.team_id===t.id);
    const places = valid(records.map(r=>r.placement));
    const rank = rankings.get(t.id);
    return {team:t,rank:rank?.rank_no,points:rank?.total_points,stages:records.length,
      podiums:places.length?podiums(records):null,best:places.length?Math.min(...places):null};
  });
  function teamDirectory(){
    const query = normalize(el("teamFilter").value);
    const mode = el("coverage").value;
    const sort = el("teamSort").value;
    const list = directory.filter(r=>(!query || [r.team.name,r.team.aliases].some(s=>normalize(s).includes(query)))
      && (mode!=="results"||r.stages) && (mode!=="ranked"||r.rank));
    list.sort((a,b)=>{
      if(sort==="name")return a.team.name.localeCompare(b.team.name);
      if(sort!=="rank"&&a[sort]!==b[sort])return (b[sort]??-1)-(a[sort]??-1);
      return (a.rank??Infinity)-(b.rank??Infinity) || a.team.name.localeCompare(b.team.name);
    });
    el("directoryCount").textContent=`${list.length} of ${directory.length} teams`;
    el("teamRows").innerHTML=list.map(r=>`<tr class="${team.id===r.team.id?"chosen":""}">
      <td>${esc(r.rank)}</td><td>${teamButton(r.team.id)}</td><td>${esc(r.points)}</td>
      <td>${r.stages}</td><td>${esc(r.podiums)}</td><td>${esc(r.best)}</td>
      <td>${r.team.id===team.id?"Selected":`<button class="textBtn" data-versus="${esc(r.team.id)}">Compare</button>`}</td>
      </tr>`).join("") || '<tr><td colspan="7">No teams match your search.</td></tr>';
    el("directoryNote").textContent=`KIE rankings as of ${catalog.rankings[0]?.observed_on??"unknown"}. Stage counts and podiums use the full local archive.`;
  }
  const normalize = text=>text.toLowerCase().replace(/[\s_-]+/g,"");
  el("opponent").onchange=comparison;
  el("compareFilters").onclick=()=>{
    location.hash="#overview";
    el("resultFilters").scrollIntoView({block:"center"});
    el("result-year").focus({preventScroll:true});
  };
  el("eventStage").innerHTML=options([...stages].map(([key,items])=>[key,stageName(items[0])]));
  el("eventStage").onchange=board;
  el("teamFilter").oninput=teamDirectory;
  el("coverage").onchange=el("teamSort").onchange=teamDirectory;
  function clearFilters(){
    el("resultFilters").querySelectorAll("select").forEach(s=>s.value="");
  }
  el("resetFilters").onclick=()=>{clearFilters();resultTable()};
  document.addEventListener("click",event=>{
    const button=event.target.closest("button");
    if(!button)return;
    if(button.dataset.board){
      el("eventStage").value=button.dataset.board;
      board();
      location.hash="#standings";
    }
    if(button.dataset.profile)selectTeam(teamsById.get(button.dataset.profile));
    if(button.dataset.versus){
      el("opponent").value=button.dataset.versus;
      comparison();
      location.hash="#compare";
    }
  });
  function teamDetails(){
    const r = catalog.rankings.find(row=>row.team_id===team.id);
    el("reviewTeam").textContent=team.name;
    el("teamName").textContent=team.name;
    el("teamMeta").textContent=[team.region==="Unconfirmed"?(r?"India circuit":"Region unconfirmed"):team.region,team.game,r?.status].filter(Boolean).join(" / ");
    el("standing").innerHTML=r?
      '<div><small>KIE rank</small><strong>#'+r.rank_no+'</strong></div>'+
      '<div><small>Overall points</small><strong>'+r.total_points+'</strong></div>'+
      '<div><small>Chicken dinners</small><strong>'+r.wins+'</strong></div>'+
      '<div><small>Rankings checked</small>'+link("https://kraftonindiaesports.com/rankings",r.observed_on)+'</div>':
      '<small>Current ranking unavailable</small>';
    el("askLabel").textContent="Ask about "+team.name;
    el("question").value="";
    el("answer").hidden=true;
    el("askButton").disabled=!catalog.ai;
    el("askHint").textContent=catalog.ai?"NVIDIA receives your question and the selected team's sourced records.":"Configure NVIDIA_API_KEY to enable questions.";
  }
  el("askForm").onsubmit=async event=>{
    event.preventDefault();
    const tid=team.id;
    const answer=el("answer");
    answer.hidden=false;
    answer.textContent="Checking team records...";
    el("askButton").disabled=true;
    try {
      const result=await api("ask",{team_id:tid,question:el("question").value});
      if(team.id!==tid)return;
      const sources=result.sources.map(src=>'<li>'+link(src.url,src.label)+'</li>').join("");
      answer.innerHTML='<div class="response">'+esc(result.answer)+'</div>'+
        (sources?'<details><summary>Evidence ('+result.sources.length+')</summary><ol>'+sources+'</ol></details>':"");
    }catch(error){
      if(team.id===tid)answer.textContent=error.message;
    }finally{
      if(team.id===tid)el("askButton").disabled=false;
    }
  };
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
    const category=el("organizer").value;
    const query=el("findEvent").value.trim().toLowerCase();
    const list=catalog.events.filter(e=>
      (!category||e.category===category) && e.name.toLowerCase().includes(query) && e.game===team.game && (when==="All" || (when==="Past"?e.end_date<now:e.end_date>=now))).sort((a,b)=>when==="Past"?b.end_date.localeCompare(a.end_date):a.start_date.localeCompare(b.start_date));
    el("events").innerHTML=list.map(e=>{
      const boards=[...stages.values()].filter(group=>group[0].event_id===e.id);
      const links=boards.map(group=>`<button class="textBtn" data-board="${esc(stageKey(group[0]))}">${esc(group[0].stage)} standings</button>`).join(" · ");
      return `<div class="event"><div><strong>${link(e.source,e.name)}</strong>${links?`<div>${links}</div>`:""}<small>${esc(e.organizer)} · ${esc(e.category)} · ${esc(e.tier?(/^Tier /.test(e.tier)?e.tier:e.tier+" tier"):"Tier unassigned")}</small></div><span>${esc(e.start_date)} – ${esc(e.end_date)}</span></div>`}).join("") || empty("No events listed in this date range.");
  }
  el("when").onchange=calendar;
  el("organizer").onchange=calendar;
  el("findEvent").oninput=calendar;
  el("reload").onclick=()=>location.reload();
  // Preserve the open review and question when newer records arrive.
  const initialLog=JSON.stringify(catalog.sync_log);
  if(catalog.automatic)setInterval(async()=>{
    if(document.hidden)return;
    try{
      const latest=await api("catalog");
      if(JSON.stringify(latest.sync_log)!==initialLog){
        el("reload").textContent="Load newer records";
        el("updateNotice").hidden=false;
      }
    }catch{
      el("status").textContent="Connection lost. Start the local server and reload to see new records.";
    }
  },60000);
  function feeds(){
    el("broadcasts").innerHTML=catalog.broadcasts.map(row=>
      '<div class="event"><div>'+link(row.url,row.title)+'<small>'+
      esc([row.platform,row.channel,row.kind].join(" · "))+'</small></div><time>'+
      esc(row.published.slice(0,10))+'</time></div>').join("") || empty("Waiting for a matching BGMI broadcast.");
    el("cadence").textContent=catalog.automatic?
      "While the server runs, it checks KRAFTON every six hours and broadcast channels every 30 minutes.":
      "Scheduled collection is disabled.";
    el("syncLog").innerHTML=catalog.sync_log.filter(r=>r.source_name!=="KRAFTON · Browser"||r.status!=="Updated").map(row=>
      '<tr><td>'+esc(row.source_name)+'</td><td>'+esc(row.status)+'</td><td>'+esc(row.item_count)+'</td><td>'+
      esc(row.success_at?new Date(row.success_at).toLocaleString():"—")+'</td></tr>').join("");
  }
  el("search").oninput=()=>{
    const q=el("search").value.trim().toLowerCase();
    el("searchResults").hidden=!q;
    const region=t=>t.region==="Unconfirmed"&&catalog.rankings.some(r=>r.team_id===t.id)?"India circuit":t.region;
    const matches=catalog.teams.filter(t=>[t.name,t.aliases,region(t)].some(value=>normalize(value).includes(normalize(q))));
    el("searchResults").innerHTML=matches.map(t=>`<button data-team="${esc(t.id)}">${esc(t.name)} · ${esc(region(t))}</button>`).join("") || "No tracked teams match.";
  };
  function selectTeam(match){
    if(!match)return;
    team=match;
    sessionStorage.setItem("team",team.id);
    el("search").value="";
    el("searchResults").hidden=true;
    clearFilters();
    teamDetails();
    opponents();
    resultTable();
    board();
    teamDirectory();
    analysis().catch(fail);
    calendar();
    location.hash="#overview";
    el("overview").scrollIntoView();
  }
  el("searchResults").onclick=e=>selectTeam(teamsById.get(e.target.dataset.team));
  el("search").onkeydown=e=>{
    if(e.key==="Enter"&&!el("searchResults").hidden)el("searchResults").querySelector("button")?.click();
    if(e.key==="Escape")el("searchResults").hidden=true;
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
  let editing = null;
  function showMapOption(){
    const fields=el("reviewForm").elements;
    const sameMatch=editing && ["event_id","stage","round_no"].every(k=>fields[k].value===String(editing[k]));
    el("changeAll").hidden=!sameMatch || fields.map.value===editing.map;
    el("confirmMap").checked=false;
  }
  el("fields").oninput=e=>{
    if(["event_id","stage","round_no","map"].includes(e.target.name))showMapOption();
  };
  function openForm(r){
    editing = r || null;
    el("removeReview").hidden = !editing;
    el("reviewTitle").textContent = editing ? "Edit phase" : "Log a phase";
    const form=el("reviewForm");form.reset();el("formError").textContent="";
    if(r){for(const [k,v] of Object.entries(r))if(form.elements[k])form.elements[k].value=v??""}
    else{form.elements.event_id.value="bmps24";form.elements.stage.value="Grand finals"}
    showMapOption();
    el("editor").showModal();
  }
  el("openReview").onclick=()=>openForm();
  el("close").onclick=()=>el("editor").close();
  el("removeReview").onclick=async ()=>{
    if(!editing || !confirm("Delete this phase review? This cannot be undone."))return;
    try{
      await api("reviews/delete",{original:editing});
      el("editor").close();
      el("status").textContent="Phase review deleted.";
      await analysis();
    }catch(err){el("formError").textContent=err.message}
  };
  el("reviewForm").onsubmit=async e=>{
    e.preventDefault();
    try{
      await api("reviews",{...Object.fromEntries(new FormData(e.target)),team_id:team.id,original:editing,correct_match_map:el("confirmMap").checked});
      el("editor").close();el("status").textContent="Phase review saved.";await analysis();
    }catch(err){el("formError").textContent=err.message}
  };
  function nav(){document.querySelectorAll("nav a").forEach(a=>a.classList.toggle("active",a.hash===(location.hash||"#overview")))}
  window.addEventListener("hashchange",nav);nav();
  teamDetails();
  opponents();
  feeds();
  resultTable();
  board();
  teamDirectory();
  calendar();
  await analysis();
  if(location.hash)el(location.hash.slice(1))?.scrollIntoView();
}
boot().catch(error => { document.getElementById("status").textContent = "Unable to load workspace. " + error.message; });
