const $ = s => document.querySelector(s);
const fmt = n => n == null ? "–" : Math.round(n).toLocaleString("sv-SE");
const price = t => t && t.options ? `${fmt(t.points)} p + ${fmt(t.taxes_sek)} kr` : "Inga platser";
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}},
               set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
// All data som sätts in som HTML måste gå genom esc()
const esc = v => String(v ?? "").replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const sasLink = u => typeof u === "string" && u.startsWith("https://www.flysas.com/");
let DATA, sortKey = "pct_below", sortDir = -1;

document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button,section").forEach(x => x.classList.remove("on"));
  b.classList.add("on"); $("#" + b.dataset.tab).classList.add("on");
});

function pill(r){
  if (r.status === "deal") return `<span class="pill deal">▼ ${Number(r.pct_below)} % under normalt</span>`;
  if (r.status === "below") return `<span class="pill muted">▼ ${Number(r.pct_below)} %</span>`;
  if (r.status === "above") return `<span class="pill above">▲ ${-r.pct_below} %</span>`;
  if (r.status === "failed") return `<span class="pill above">Sökningen misslyckades</span>`;
  if (r.status === "none") return `<span class="pill muted">Inga platser</span>`;
  if (r.status === "learning") return `<span class="pill muted">Samlar historik</span>`;
  return `<span class="pill muted">Normalt</span>`;
}
function dates(t){
  if (!t || !t.out_date) return "";
  let s = esc(t.out_date) + (t.back_date ? " – " + esc(t.back_date) : "");
  if (t.carriers && t.carriers.join() !== "SK") s += " · " + esc(t.carriers.join("/"));
  if (t.stops) s += ` · ${Number(t.stops)} byte`;
  if (sasLink(t.booking_url)) s += ` · <a href="${esc(t.booking_url)}" target="_blank" rel="noopener noreferrer">Sök hos SAS</a>`;
  return s;
}
const card = r => `<div class="card ${r.status==='deal'?'deal':''}">${pill(r)}
  <div style="margin-top:6px">${esc(r.message)}</div><div class="meta">${dates(r.today)}</div></div>`;

function render(){
  const d = DATA;
  $("#sub").textContent = `Uppdaterad ${d.generated} · från ${d.origin} · tröskel ${d.threshold_percent} %`;
  if (d.source === "demo") $("#demo").innerHTML = `<div class="banner">Visar <b>påhittad demodata</b>. Byt till <code>source: sas</code> i config.yaml för riktiga priser.</div>`;
  const deals = d.rows.filter(r => r.status === "deal" && !r.always);
  $("#deals").innerHTML = deals.length ? deals.map(card).join("") :
    `<div class="card"><span class="meta">${d.rows.every(r => r.status === "failed")
      ? "Sökningen misslyckades idag, så inga priser kunde jämföras."
      : `Inga resor är minst ${Number(d.threshold_percent)} % billigare än vanligt idag.`}</span></div>`;
  $("#always").innerHTML = d.rows.filter(r => r.always).map(card).join("") ||
    `<div class="card meta">Ingen data ännu.</div>`;
  renderTable();
}

function renderTable(){
  const q = $("#q").value.toLowerCase(), ft = $("#fTrip").value, fc = $("#fCabin").value;
  const val = (r,k) => k === "eff" ? (r.today.options ? r.today.eff : Infinity) : r[k];
  const rows = DATA.rows.filter(r => (!q || r.name.toLowerCase().includes(q) || r.destination.toLowerCase().includes(q))
      && (!ft || r.trip_type === ft) && (!fc || r.cabin === fc))
    .sort((a,b) => { const x = val(a,sortKey) ?? -Infinity, y = val(b,sortKey) ?? -Infinity;
      return (x > y ? 1 : x < y ? -1 : 0) * sortDir; });
  $("#rows").innerHTML = rows.map(r => `<tr data-k="${esc(r.key)}">
    <td>${esc(r.name)}${r.always ? " ★" : ""}</td><td>${esc(r.trip_label)}</td>
    <td>${r.cabin === "economy" ? "Ekonomi" : "Business"}</td>
    <td class="num">${r.status === "failed" ? "–" : price(r.today)}</td>
    <td class="num">${r.normal_points ? fmt(r.normal_points) + " p + " + fmt(r.normal_taxes) + " kr" : "–"}</td>
    <td class="num">${pill(r)}</td></tr>`).join("");
  document.querySelectorAll("#rows tr").forEach(tr => tr.onclick = () => showDetail(tr.dataset.k));
}
document.querySelectorAll("th[data-s]").forEach(th => th.onclick = () => {
  const k = th.dataset.s; sortDir = sortKey === k ? -sortDir : (k === "name" ? 1 : -1); sortKey = k; renderTable();
});
["#q","#fTrip","#fCabin"].forEach(s => $(s).oninput = renderTable);

function showDetail(key){
  const r = DATA.rows.find(x => x.key === key), s = DATA.series[key] || [];
  const el = $("#detail"); el.style.display = "block";
  el.innerHTML = `<b>${esc(r.name)} · ${esc(r.trip_label)} · ${r.cabin==="economy"?"ekonomi":"business"}</b>
    <div class="meta">${esc(r.message)}</div>
    <div class="chart" id="ch"></div>
    <div class="legend"><span><span class="sw"></span>Dagens lägsta effektiva kostnad (poäng × ${Number(DATA.sek_per_point)} kr + skatt)</span>
      <span><span class="sw dash"></span>Normalt (median)</span></div>`;
  drawChart($("#ch"), s, r.normal_eff);
  el.scrollIntoView({behavior:"smooth", block:"start"});
}

function drawChart(host, s, normal){
  const pts = s.filter(p => p[1] != null);
  if (pts.length < 2){ host.innerHTML = `<p class="meta">För lite historik för att rita ett diagram ännu.</p>`; return; }
  const W = host.clientWidth || 600, H = 200, m = {l:56, r:12, t:12, b:24};
  const xs = s.map(p => +new Date(p[0])), x0 = Math.min(...xs), x1 = Math.max(...xs);
  const vals = pts.map(p => p[1]).concat(normal ? [normal] : []);
  const raw = Math.max(...vals) / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(f => f * mag).find(s => s >= raw);
  let y0 = 0, y1 = step * 4;
  const X = t => m.l + (t - x0) / (x1 - x0 || 1) * (W - m.l - m.r);
  const Y = v => H - m.b - (v - y0) / (y1 - y0) * (H - m.t - m.b);
  const ticks = [0, .25, .5, .75, 1].map(f => y0 + f * (y1 - y0));
  let path = "", pen = false;
  s.forEach(p => { if (p[1] == null){ pen = false; return; }
    path += (pen ? "L" : "M") + X(+new Date(p[0])).toFixed(1) + "," + Y(p[1]).toFixed(1); pen = true; });
  const last = pts[pts.length - 1];
  host.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="Prishistorik">
    ${ticks.map(v => `<line x1="${m.l}" x2="${W-m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/>
      <text x="${m.l-6}" y="${Y(v)+4}" text-anchor="end" font-size="11" fill="var(--muted)">${fmt(v)} kr</text>`).join("")}
    <text x="${m.l}" y="${H-6}" font-size="11" fill="var(--muted)">${esc(s[0][0])}</text>
    <text x="${W-m.r}" y="${H-6}" font-size="11" fill="var(--muted)" text-anchor="end">${esc(s[s.length-1][0])}</text>
    ${normal ? `<line x1="${m.l}" x2="${W-m.r}" y1="${Y(normal)}" y2="${Y(normal)}" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="5 4"/>` : ""}
    <path d="${path}" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${X(+new Date(last[0]))}" cy="${Y(last[1])}" r="4" fill="var(--accent)" stroke="var(--card)" stroke-width="2"/>
    <line id="xh" y1="${m.t}" y2="${H-m.b}" stroke="var(--muted)" stroke-width="1" style="display:none"/>
    <circle id="hd" r="4" fill="var(--accent)" stroke="var(--card)" stroke-width="2" style="display:none"/>
    <rect x="${m.l}" y="0" width="${W-m.l-m.r}" height="${H}" fill="transparent" id="hit"/>
  </svg><div class="tip" id="tip"></div>`;
  const tip = host.querySelector("#tip"), xh = host.querySelector("#xh"), hd = host.querySelector("#hd");
  host.querySelector("#hit").onpointermove = e => {
    const bx = host.getBoundingClientRect(), mx = e.clientX - bx.left;
    const p = pts.reduce((a,b) => Math.abs(X(+new Date(b[0])) - mx) < Math.abs(X(+new Date(a[0])) - mx) ? b : a);
    const px = X(+new Date(p[0])), py = Y(p[1]);
    xh.setAttribute("x1", px); xh.setAttribute("x2", px); xh.style.display = "";
    hd.setAttribute("cx", px); hd.setAttribute("cy", py); hd.style.display = "";
    tip.innerHTML = `<b>${esc(p[0])}</b><br>${fmt(p[2])} p + ${fmt(p[3])} kr<br>≈ ${fmt(p[1])} kr effektivt`;
    tip.style.display = "block";
    tip.style.left = Math.min(px + 10, W - 150) + "px"; tip.style.top = Math.max(py - 60, 0) + "px";
  };
  host.querySelector("#hit").onpointerleave = () => { tip.style.display = xh.style.display = hd.style.display = "none"; };
}

// ---------- Inställningar (GitHub-API) ----------
function guessRepo(){
  const h = location.hostname, p = location.pathname.split("/").filter(Boolean);
  return h.endsWith(".github.io") && p[0] ? `${h.split(".")[0]}/${p[0]}` : "";
}
$("#repo").value = store.get("repo") || guessRepo();
// Token och mejladresser sparas aldrig. Rensa det som en äldre version kan ha sparat.
try { localStorage.removeItem("tok"); localStorage.removeItem("mail"); } catch (e) {}

async function gh(path, opts = {}){
  const repo = $("#repo").value.trim();
  if (!/^[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+$/.test(repo) || /\/\.\.?$/.test(repo))
    throw new Error("Ange repot som användare/repo.");
  const r = await fetch(`https://api.github.com/repos/${repo}${path}`, {
    ...opts, headers: {"Authorization": "Bearer " + $("#tok").value.trim(),
      "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", ...(opts.headers||{})}});
  if (!r.ok && r.status !== 404) throw new Error(`${r.status} ${await r.text()}`);
  return r;
}
const say = (t, ok) => { $("#smsg").textContent = t; $("#smsg").style.color = ok ? "var(--good)" : "var(--warn)"; };

$("#save").onclick = async () => {
  const mails = $("#mail").value.split(/[,;\s]+/).filter(Boolean);
  const bad = mails.filter(m => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(m));
  if (bad.length) return say("Ogiltig mejladress: " + bad.join(", "));
  const thr = Number($("#thr").value);
  if (!(thr >= 5 && thr <= 90)) return say("Ange en tröskel mellan 5 och 90 %.");
  store.set("repo", $("#repo").value.trim());
  try {
    say("Sparar…", true);
    // Tomt fält = behåll nuvarande mottagare
    if (mails.length){
      const key = await (await gh("/actions/secrets/public-key")).json();
      await gh("/actions/secrets/MAIL_TO", {method: "PUT",
        body: JSON.stringify({encrypted_value: sealSecret(mails.join(","), key.key), key_id: key.key_id})});
    }
    const v = await gh("/actions/variables/THRESHOLD_PERCENT", {method: "PATCH",
      body: JSON.stringify({name: "THRESHOLD_PERCENT", value: String(thr)})});
    if (v.status === 404) await gh("/actions/variables", {method: "POST",
      body: JSON.stringify({name: "THRESHOLD_PERCENT", value: String(thr)})});
    const who = mails.length ? `${mails.length} mottagare` : "Mottagarna är oförändrade";
    say(`Sparat. ${who}, tröskel ${thr} %. Gäller från nästa körning.`, true);
  } catch (e) { say("Kunde inte spara: " + e.message); }
};
$("#runnow").onclick = async () => {
  try {
    const r = await gh("/actions/workflows/daily.yml/dispatches", {method: "POST", body: JSON.stringify({ref: "main"})});
    if (r.status === 404) throw new Error("Hittar inte workflowen eller repot.");
    say("Sökningen är startad. Resultatet syns här och i mejlet när den är klar (ofta 30–90 min).", true);
  } catch (e) { say("Kunde inte starta: " + e.message); }
};

fetch("data.json?" + Date.now()).then(r => r.json()).then(d => {
  DATA = d; $("#thr").value = d.threshold_percent; render();
}).catch(() => { $("#sub").textContent = "Ingen data ännu – kör första sökningen."; });
