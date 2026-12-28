"use strict";
const $ = selector => document.querySelector(selector);
const dialog = $("#dialog");
const view = $("#view");
let data = {};
let month = new Date();
let noticeTimer;
let busy = false;

const escapeHTML = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
const entries = key => Object.entries(data[key] || {});
const label = value => value ? escapeHTML(value) : "—";
const formatDate = value => value ? new Date(value).toLocaleString([], {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit"
}) : "Unscheduled";
const shortTime = value => new Date(value).toLocaleTimeString([], {hour:"numeric", minute:"2-digit"});
const localTime = value => {
  if (!value) return "";
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset()*60000).toISOString().slice(0,16);
};
const dateKey = date => [date.getFullYear(), date.getMonth(), date.getDate()].join("-");
const dateISO = value => value ? new Date(value).toISOString() : "";
const uid = () => crypto.randomUUID().slice(0,8);
const button = (action, title, name="", style="") =>
  `<button type="button" class="${style}" data-action="${action}" data-name="${escapeHTML(name)}">${escapeHTML(title)}</button>`;
const options = (items, selected) => items.map(([value,title]) =>
  `<option value="${escapeHTML(value)}" ${value===selected?"selected":""}>${escapeHTML(title)}</option>`).join("");
const picker = (title, name, items, selected) =>
  `<label>${title}<select name="${name}">${options(items,selected)}</select></label>`;
const input = (title, name, value="", type="text", required=true) =>
  `<label>${title}<input name="${name}" type="${type}" value="${escapeHTML(value)}" ${required?"required":""}></label>`;
const area = (title, name, value="", required=true) =>
  `<label>${title}<textarea name="${name}" ${required?"required":""}>${escapeHTML(value)}</textarea></label>`;
const actionForm = (action, contents, title) =>
  `<form data-task="${action}">${contents}<button type="submit" class="primary">${escapeHTML(title)}</button></form>`;
const table = (titles, rows) =>
  `<div class="sheet"><table><thead><tr>${titles.map(t => "<th>"+t+"</th>").join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
const section = (name, tools, contents) =>
  `<section class="section"><div class="row"><h2>${name}</h2><div class="tools">${tools}</div></div>${contents}</section>`;
const empty = (title, text) => `<div class="empty"><h3>${title}</h3><p>${text}</p></div>`;
const brandPicker = selected => picker("Brand", "brand",
  [["","No brand"], ...entries("brand").map(([id,b])=>[id,b.name])], selected);

function message(text, persistent=false) {
  clearTimeout(noticeTimer);
  $("#notice").textContent = text;
  $("#notice").hidden = !text;
  if (!persistent) noticeTimer = setTimeout(()=>$("#notice").hidden=true, 4500);
}

function errorMessage(error) {
  if (!dialog.open) return message(error.message || String(error));
  $("#problem").hidden = false;
  $("#problem").textContent = error.message || String(error);
}

function modal(title, html) {
  $("#problem").hidden = true;
  $("#dialog-title").textContent = title;
  $("#dialog-content").innerHTML = html;
  if (!dialog.open) dialog.showModal();
}

async function refresh() {
  const result = await fetch("/api");
  if (!result.ok) throw Error("Could not load the project. Check that Studio is running.");
  data = await result.json();
  display();
}

function display() {
  const pages = {reels, calendar, library, insights};
  const current = Object.hasOwn(pages, location.hash.slice(1)) ? location.hash.slice(1) : "reels";
  document.querySelectorAll("nav a").forEach(link => {
    if (link.hash === "#"+current) link.setAttribute("aria-current","page");
    else link.removeAttribute("aria-current");
  });
  view.innerHTML = pages[current]();
}

function reels() {
  const drafts = entries("draft");
  const exports = entries("export").sort((a,b)=>b[1].created.localeCompare(a[1].created));
  if (!drafts.length && !exports.length) {
    return `<section class="hero"><div><h1>From a script to <em>motion.</em></h1>
      <p>Write a short script, choose a local voice, and turn each line into an animated scene.</p>
      <div class="actions">${button("new","Write a script","","primary")}${button("demo","Render sample reel")}</div>
      </div><img src="/sample.jpg" alt="Sample cover for How code turns into video"></section>`;
  }
  const cards = exports.map(([id, reel]) => `<article class="card">
    <button class="poster" data-action="watch" data-name="${id}" aria-label="Play ${escapeHTML(reel.title)}">
      <img src="/asset/${id}/cover.png" alt="" loading="lazy"><span class="play">▶</span>
    </button><div class="card-body"><h3>${escapeHTML(reel.title)}</h3>
    <small>${reel.seconds ? reel.seconds.toFixed(1)+" s · " : ""}${formatDate(reel.created)}</small>
    <div class="tools"><a class="button mini" download href="/asset/${id}/reel.mp4">Download</a>
    ${button("schedule","Schedule",id,"mini")}</div></div></article>`).join("");
  const rows = drafts.map(([id, draft]) => `<tr><td class="wrap">${button("edit",draft.title,id,"link")}</td>
    <td>${label(data.brand?.[draft.brand]?.name)}</td><td>${formatDate(draft.when)}</td>
    <td><span class="tag ${draft.approved?"green":""}">${draft.approved?"Approved":"Draft"}</span></td>
    <td>${draft.approved?button("build","Render",id,"mini primary"):button("edit","Review",id,"mini")}</td></tr>`);
  return `<div class="row"><h1>Reels</h1>${button("demo","Render sample")}</div>` +
    (cards ? section("Exports","",`<div class="grid">${cards}</div>`) : "") +
    section("Scripts","",table(["Reel","Brand","Planned for","Status",""], rows));
}

function calendar() {
  const monthTitle = month.toLocaleDateString([], {month:"long", year:"numeric"});
  const first = new Date(month.getFullYear(),month.getMonth(),1);
  const weekStart = (first.getDay()+6)%7;
  const today = dateKey(new Date());
  const days = {};
  function place(when, piece) {
    if (!when) return;
    const key = dateKey(new Date(when));
    (days[key] ||= []).push(piece);
  }
  for (const [id, draft] of entries("draft")) {
    place(draft.when,button("edit",shortTime(draft.when)+" "+draft.title,id,"event"));
  }
  for (const job of data.jobs) {
    if (job.state==="cancelled") continue;
    place(job.due,button("watch",shortTime(job.due)+" @"+job.account,job.reel,"event live"));
  }
  const cells = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(day=>`<div class="weekday">${day}</div>`);
  const length = Math.ceil((weekStart + new Date(month.getFullYear(),month.getMonth()+1,0).getDate())/7)*7;
  for (let i=0;i<length;i++) {
    const date = new Date(first.getFullYear(),first.getMonth(),i-weekStart+1);
    const key = dateKey(date);
    cells.push(`<div class="day ${date.getMonth()!==month.getMonth()?"off":""}">
      <span class="${key===today?"today":""}">${date.getDate()}</span>${(days[key]||[]).join("")}</div>`);
  }
  const jobs = data.jobs.map(job=>`<tr><td>${formatDate(job.due)}</td><td>${escapeHTML(job.reel)}</td>
    <td>${escapeHTML(job.account)}</td><td>${escapeHTML(job.state)}</td><td class="wrap">${label(job.error)}</td>
    <td>${["queued","processing","failed"].includes(job.state)?button("cancel","Cancel job",job.id,"mini"):""}</td></tr>`);
  return `<div class="row"><h1>Calendar</h1><div class="tools">
    ${button("previous","← Previous","","mini")}<strong>${monthTitle}</strong>${button("next","Next →","","mini")}</div></div>
    <div class="calendar-wrap"><div class="calendar">${cells.join("")}</div></div>` +
    section("Publishing", button("reload","Refresh","","mini"),
      `<p>${data.worker?"This dashboard is processing scheduled posts.":"To run the publishing queue, start reel-workbench studio worker."}</p>`+
      (jobs.length ? table(["Local time","Reel","Account","Status","Details",""],jobs) : ""));
}

function library() {
  const brands = entries("brand").map(([id,b])=>`<article class="panel"><h3>${escapeHTML(b.name)}</h3>
    <p>${escapeHTML([b.style,b.voice,b.presenter].filter(Boolean).join(" · "))}</p>
    <p>${escapeHTML(b.audience)}</p><div class="actions">${button("brand","Edit",id,"mini")}</div></article>`);
  const ideas = entries("idea").map(([id,idea])=>`<article class="panel"><p>${escapeHTML(idea.text)}</p>
    <div class="actions">${button("idea","Edit",id,"mini")}${button("from-idea","Start a script",id,"mini")}</div></article>`);
  const media = entries("media").map(([id,asset])=>`<article class="card">
    ${asset.type==="image"?`<img class="media" src="/media/${id}" alt="">`:`<video class="media" controls preload="metadata" src="/media/${id}"></video>`}
    <div class="card-body">${escapeHTML(id)}</div></article>`);
  const references = entries("reference").map(([id,ref])=>`<article class="panel">
    <h3>${escapeHTML(ref.title||id)}</h3><p>${escapeHTML(ref.notes||ref.caption||"")}</p>
    ${String(ref.url||"").startsWith("https://")?`<a href="${escapeHTML(ref.url)}" rel="noreferrer" target="_blank">View source ↗</a>`:""}</article>`);
  const content = (items, help) => items.length?`<div class="shelf">${items.join("")}</div>`:`<p>${help}</p>`;
  return "<h1>Library</h1>" +
    section("Brands",button("brand","Add brand"),content(brands,"Save an audience, a voice and a visual style.")) +
    section("Ideas",button("idea","Save idea"),content(ideas,"Keep topics and customer questions here.")) +
    section("Media",button("media","Import media"),content(media,"Reuse photos, screenshots and video clips across scenes.")) +
    section("References",button("reference","Add reference"),content(references,"Collect links and notes for upcoming scripts."));
}

function insights() {
  const accounts = entries("account").map(([id,row]) => `<article class="panel"><h3>@${escapeHTML(row.username)}</h3>
    <p>${row.active?"Token available":"Token missing in this session"}</p>
    <div class="actions">${button("insights","Refresh insights",id,"mini")}</div></article>`);
  const stats = data.report.map(item => {
    const name = item.reel || (item.caption || item.media).slice(0,80);
    const cells = ["views","reach","likes","comments","saved","shares","times_median_views"].map(k=>
      `<td>${item[k]==null?"—":Number(item[k]).toLocaleString()}</td>`).join("");
    return `<tr><td class="wrap">${escapeHTML(name)}</td><td>${escapeHTML(item.account)}</td>${cells}</tr>`;
  });
  return "<h1>Insights</h1>" +
    section("Instagram accounts","",accounts.length ? `<div class="shelf">${accounts.join("")}</div>` :
      empty("Connect a professional account","Set IG_ACCESS_TOKEN in your terminal, run reel-workbench studio connect mybrand and restart Studio in that terminal.")) +
    (stats.length ? section("Reel performance","",table(["Reel","Account","Views","Reach","Likes","Comments","Saves","Shares","× median views"],stats)):"");
}

function sceneEditor(scene={}, index=0, edit=false) {
  const media = entries("media").map(([name])=>[name,name]);
  return `<div class="scene"><div class="row"><strong>Scene ${index+1}</strong>${edit?escapeHTML(scene.art):""}</div>
    ${input("On-screen text","text",scene.text)}${area("Narration","narration",scene.narration)}
    ${!edit&&media.length?picker("Illustration","media",[["","Animated headline"],...media]):""}</div>`;
}

const accents = {a:"US", b:"UK", e:"Spanish", f:"French", h:"Hindi", i:"Italian", j:"Japanese", p:"Brazil", z:"Mandarin"};
let sampleSource;
function voicePicker(profile={}, inherit=false) {
  const options = data.voices.map(id=>{
    const name = id.slice(3,4).toUpperCase()+id.slice(4);
    return [id,`${name} · ${accents[id[0]]} · ${id[1]==="m"?"M":"F"}`];
  });
  if (inherit) options.unshift(["","Use brand or Heart"]);
  const speed=profile.speed || (inherit?"":1.04);
  return `<div class="scene voice-settings">
    <div class="cols">${picker("Local voice","voice",options,profile.voice||(inherit?"":"af_heart"))}
    <label>Speed (×)<input type="number" name="speed" step="0.005" min="0.5" max="2" placeholder="Brand or 1.04" value="${escapeHTML(speed)}"></label></div>
    ${inherit?"":input("Sample sentence","sample","Two free stamps. Why would that change how often you wash your car?","text",false)}
    <div class="tools">${button("audition",inherit?"Play first line":"Preview voice")}<audio id="audition" controls hidden></audio></div>
  </div>`;
}

async function audition(control) {
  const form=control.form;
  const fields=Object.fromEntries(new FormData(form));
  const brand=data.brand?.[fields.brand]||{};
  const audio=$("#audition");
  const title=control.textContent;
  control.disabled=true;
  control.textContent="Generating…";
  $("#problem").hidden=true;
  try {
    const response=await fetch("/audition",{
      method:"POST",headers:{"Content-Type":"application/json","X-Reel-Workbench":"studio"},
      body:JSON.stringify({
        voice:fields.voice||brand.voice||"af_heart",speed:fields.speed||brand.speed||1.04,
        text:(form.querySelector("[name=narration]")?.value || fields.sample || "Start with one idea. Now watch it move.").slice(0,180)
      })
    });
    if (!response.ok) throw Error(await response.text());
    const wav=await response.blob();
    if (!audio.isConnected) return;
    if (sampleSource) URL.revokeObjectURL(sampleSource);
    sampleSource=URL.createObjectURL(wav);
    audio.hidden=false;
    audio.src=sampleSource;
    await audio.play();
  } catch(error) { if (audio.isConnected) errorMessage(error); }
  finally {control.disabled=false;control.textContent=title}
}

function editor(id="", idea=null) {
  const draft = data.draft?.[id];
  if (draft?.error) throw Error(draft.error);
  const scenes = draft?.scenes || [{text:idea?.text.slice(0,110), narration:idea?.text.slice(0,340)}];
  const form = actionForm("save",
    `<input type="hidden" name="name" value="${id||"reel-"+uid()}">
     <input type="hidden" name="version" value="${draft?.version||""}">
     ${input("Title","title",draft?.title||idea?.text.slice(0,90))}
     <div class="cols">${brandPicker(draft?.brand||idea?.brand)}
     ${input("Planned time","when",localTime(draft?.when),"datetime-local",false)}</div>
     ${voicePicker(draft,true)}
     <div id="scenes">${scenes.map((s,i)=>sceneEditor(s,i,!!draft)).join("")}</div>
     ${draft?"":button("add-scene","＋ Add scene")}${area("Post caption","caption",draft?.caption)}
     <p class="form-help">Planned times are reminders on your calendar. Schedule a finished reel separately to publish it.</p>`,
    "Save draft");
  const footer = draft ? `<div class="actions">${draft.approved?button("build","Render approved script",id,"primary"):button("approve","Approve script",id,"primary")}</div>` : "";
  modal(draft?"Review script":"New reel",form+footer);
  if (draft) {
    const body = $("#dialog-content");
    body.querySelector("form").addEventListener("input",()=>{
      body.querySelector(".actions").hidden = true;
      body.querySelector(".actions").replaceChildren();
    },{once:true});
  }
}

function watch(id) {
  const reel = data.export?.[id];
  if (!reel) return message("Export is unavailable.");
  const files = reel.files.filter(file=>file!=="timeline.json").map(file=>
    `<a class="button mini" href="/asset/${id}/${file}" download>${file}</a>`).join("");
  modal(reel.title,`<video class="preview" controls playsinline autoplay src="/asset/${id}/reel.mp4"></video>
    <div class="actions">${files}</div><div class="actions">${button("schedule","Schedule",id,"primary")}</div>`);
}

function schedule(id) {
  const accounts = entries("account").map(([key,a])=>[key,"@"+a.username]);
  if (!accounts.length) {
    modal("Connect Instagram","<p>Set IG_ACCESS_TOKEN and run <code>reel-workbench studio connect mybrand</code> in this project. Then refresh Studio.</p>");
    return;
  }
  modal("Schedule on Instagram",actionForm("schedule",`<input type="hidden" name="name" value="${id}">
      <strong>${escapeHTML(data.export[id].title)}</strong>${picker("Account","account",accounts)}
      ${input("Publish at (local time)","when","","datetime-local")}
      ${input("Hosted MP4 URL","video_url","","url")}
      ${input("Hosted cover URL (optional)","cover_url","","url",false)}
      ${picker("Distribution","trial",[["","Standard reel"],["MANUAL","Trial · graduate manually"],["SS_PERFORMANCE","Trial · graduate automatically"]])}
      <label class="tools"><input type="checkbox" name="ai_label">Include Instagram’s AI label</label>
      <p>${data.worker?"Keep Studio open to process this post.":"Run the publishing worker at the scheduled time."}</p>`,"Queue this post"));
}

function brandForm(id) {
  const b=data.brand?.[id] || {};
  const fields = `<input type="hidden" name="name" value="${id||"brand-"+uid()}">
    ${input("Brand name","title",b.name)}${input("Audience","audience",b.audience,"text",false)}
    ${area("Voice and tone","tone",b.tone,false)}${input("Byline","byline",b.byline,"text",false)}
    <div class="cols">${picker("Look","style",data.styles.map(s=>[s,s]),b.style)}
    ${input("Accent","accent",b.colors?.accent||"#245ce4","color")}</div>
    ${picker("Presenter","presenter",[["","None"],...data.presenters.map(s=>[s,s])],b.presenter)}
    ${voicePicker(b)}`;
  modal(id?"Edit brand":"New brand",actionForm("brand",fields,"Save brand"));
}

async function perform(task, fields, file=null) {
  if (busy) return;
  busy = true;
  const rendering = task==="demo" || task==="build";
  const status = rendering ? "Rendering locally…":"Saving…";
  for (const button of document.querySelectorAll("button")) button.disabled = true;
  if (dialog.open) {
    $("#problem").hidden = true;
    const pending = document.createElement("p");
    pending.textContent=status;
    pending.id="pending";
    $("#dialog-content").prepend(pending);
  } else message(status,true);
  try {
    const extension = file ? file.name.split(".").at(-1).toLowerCase() : "";
    const url = file?"/upload/"+fields.name+"."+extension:"/action";
    const response = await fetch(url,{
      method:"POST",headers:{"Content-Type":file?"application/octet-stream":"application/json","X-Reel-Workbench":"studio"},
      body:file || JSON.stringify({...fields,action:task})
    });
    if(!response.ok) throw Error(await response.text() || "Unable to complete that action.");
    if(dialog.open) dialog.close();
    await refresh();
    message(rendering?"Your reel is ready.":task==="approve"?"Script approved.":"Saved.");
  } catch (error) {
    message("");
    errorMessage(error);
  } finally {
    $("#pending")?.remove();
    busy=false;
    for (const button of document.querySelectorAll("button")) button.disabled = false;
  }
}

document.addEventListener("click", event=>{
  const element=event.target.closest("[data-action]");
  if (!element || busy) return;
  const {action,name}=element.dataset;
  try {
    switch(action) {
      case "new": editor(); break;
      case "audition": audition(element); break;
      case "from-idea": editor("",data.idea[name]); break;
      case "edit": editor(name); break;
      case "add-scene": $("#scenes").insertAdjacentHTML("beforeend",sceneEditor({},$("#scenes").children.length)); break;
      case "watch": watch(name); break;
      case "brand": brandForm(name); break;
      case "schedule": schedule(name); break;
      case "next": case "previous": month=new Date(month.getFullYear(),month.getMonth()+(action==="next"?1:-1),1); display(); break;
      case "idea": {
        const idea=data.idea?.[name]||{};
        modal("Save an idea",actionForm("idea",`<input type="hidden" name="name" value="${name||"idea-"+uid()}">${area("Idea","text",idea.text)}${brandPicker(idea.brand)}`,"Save idea"));
        break;
      }
      case "media":
        modal("Import media",actionForm("media",`<label>Photo or video up to 250 MB<input type="file" name="asset" accept=".jpg,.jpeg,.png,.webp,.mov,.mp4,.webm" required></label>
        ${input("Media ID","name","media-"+uid())}`,"Import"));break;
      case "reference":
        modal("Save a reference",actionForm("reference",`<input type="hidden" name="name" value="ref-${uid()}">
          ${input("Title","title")}${input("Source URL","url","","url")}${area("Notes","notes","",false)}`,"Save reference"));break;
      case "approve": perform("approve",{name,version:data.draft[name].version}); break;
      case "build": perform("build",{name});break;
      case "demo": perform("demo",{});break;
      case "cancel": perform("cancel",{job:name});break;
      case "insights": perform("insights",{account:name});break;
      case "reload": refresh().catch(errorMessage);break;
      case "close": dialog.close();break;
    }
  } catch(error) { errorMessage(error); }
});

document.addEventListener("submit",event=>{
  event.preventDefault();
  const form=event.target;
  const fields=Object.fromEntries(new FormData(form).entries());
  if (fields.when) fields.when=dateISO(fields.when);
  if (form.dataset.task==="save") {
    fields.scenes=[...form.querySelectorAll("#scenes .scene")].map(block=>({
      text:block.querySelector("[name=text]").value,
      narration:block.querySelector("[name=narration]").value,
      media:block.querySelector("[name=media]")?.value
    }));
  }
  if (form.dataset.task==="media" && !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(fields.name)) {
    errorMessage(Error("Choose a short media ID with letters, numbers, hyphens or underscores."));
    return;
  }
  perform(form.dataset.task,fields,fields.asset);
});

dialog.addEventListener("close",()=>{
  $("#dialog-content").replaceChildren();
  if (sampleSource) URL.revokeObjectURL(sampleSource);
  sampleSource=null;
});
window.addEventListener("hashchange",()=>{display();view.focus()});
refresh().catch(errorMessage);
