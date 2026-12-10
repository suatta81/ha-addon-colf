"use strict";
// URL relativi: funzionano sotto l'Ingress di Home Assistant
const S = { lid: null, lavoratori: [], set: null, meta: null, tab: "panoramica", anno: 0, mese: 0 };
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const eur = (x) => (x ?? 0).toLocaleString("it-IT", { style: "currency", currency: "EUR" });
const num = (x) => (x ?? 0).toLocaleString("it-IT", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
const dt = (s) => s ? new Date(s + "T12:00").toLocaleDateString("it-IT") : "";
const GG = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"];
const GG_LUNGO = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];

async function api(path, opt = {}) {
  const o = { ...opt };
  if (o.body && !(o.body instanceof FormData)) { o.body = JSON.stringify(o.body); o.headers = { "Content-Type": "application/json" }; }
  const r = await fetch("api/" + path, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { toast("Errore: " + (j.errore || r.status)); throw new Error(j.errore); }
  return j;
}
const get = (p) => api(p);
const put = (p, b) => api(p, { method: "PUT", body: b });
const post = (p, b) => api(p, { method: "POST", body: b });
const del = (p) => api(p, { method: "DELETE" });
const L = (p) => `lavoratori/${S.lid}/${p}`;

function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(el._t); el._t = setTimeout(() => el.classList.remove("on"), 2500); }
const ym = () => `anno=${S.anno}&mese=${S.mese}`;
function navMese(d) { S.mese += d; if (S.mese < 1) { S.mese = 12; S.anno--; } if (S.mese > 12) { S.mese = 1; S.anno++; } render(); }
function meseNav() {
  const o = new Date(S.meta.oggi + "T12:00"), corrente = S.anno === o.getFullYear() && S.mese === o.getMonth() + 1;
  return `<button class="b" onclick="navMese(-1)">‹</button><b style="min-width:130px;text-align:center">${S.meta.mesi[S.mese]} ${S.anno}</b><button class="b" onclick="navMese(1)">›</button>${corrente ? "" : `<button class="b" onclick="vaiOggi()">Oggi</button>`}`;
}
function vaiOggi() {
  const o = new Date(S.meta.oggi + "T12:00");
  S.anno = o.getFullYear(); S.mese = o.getMonth() + 1; render();
}
// Download senza mai lasciare la pagina: nell'app Home Assistant (iPhone/iPad) aprire il file al posto
// dell'interfaccia non lascia modo di tornare indietro. Su telefono e tablet il file si scarica in memoria e
// si offre Condividi/Salva (foglio di condivisione di iOS), Scarica, Anteprima con pulsante Indietro.
const TOUCH = window.matchMedia("(pointer: coarse)").matches;
async function scarica(url) {
  if (!TOUCH) {
    const a = document.createElement("a");
    a.href = "api/" + url; a.download = ""; document.body.appendChild(a); a.click(); a.remove();
    return;
  }
  toast("Preparo il file…");
  let r;
  try { r = await fetch("api/" + url); } catch (e) { toast("Errore di rete"); return; }
  if (!r.ok) { const j = await r.json().catch(() => ({})); toast("Errore: " + (j.errore || r.status)); return; }
  const blob = await r.blob();
  const nome = (/filename="?([^";]+)"?/.exec(r.headers.get("Content-Disposition") || "") || [])[1] || "colf";
  const file = new File([blob], nome, { type: blob.type });
  const link = URL.createObjectURL(blob);
  const condividi = navigator.canShare && navigator.canShare({ files: [file] });
  const pdf = blob.type.includes("pdf");
  const dlg = $("#dlg"), f = $("#dlg-form");
  f.onsubmit = (e) => e.preventDefault();
  f.innerHTML = `<h3>File pronto</h3><p class="small muted" style="word-break:break-all">${esc(nome)}</p>
    <div class="row" style="flex-direction:column;align-items:stretch;gap:8px">
    ${condividi ? `<button type="button" class="b dlp" id="dl-share">Condividi / Salva su File</button>` : ""}
    <a class="b ${condividi ? "" : "dlp"}" href="${link}" download="${esc(nome)}" style="text-align:center">Scarica</a>
    ${pdf ? `<button type="button" class="b" id="dl-view">Anteprima</button>` : ""}
    <button type="button" class="b" id="dl-close">Chiudi</button></div>`;
  const chiudi = () => { dlg.close(); setTimeout(() => URL.revokeObjectURL(link), 60000); };
  $("#dl-close").onclick = chiudi;
  if (condividi) $("#dl-share").onclick = async () => {
    try { await navigator.share({ files: [file], title: nome }); chiudi(); } catch (e) { if (e.name !== "AbortError") toast("Condivisione non riuscita"); }
  };
  if (pdf) $("#dl-view").onclick = () => { dlg.close(); anteprima(link, nome); };
  dlg.showModal();
}
function anteprima(link, nome) {
  const v = document.createElement("div");
  v.id = "anteprima";
  v.innerHTML = `<div class="barra"><button class="b" id="ant-back">‹ Indietro</button><span class="small">${esc(nome)}</span></div>
    <iframe src="${link}" title="${esc(nome)}"></iframe>`;
  document.body.appendChild(v);
  $("#ant-back").onclick = () => v.remove();
}

// ---------------------------------------------------------------- dialoghi
function dialogo(html, onOk) {
  const dlg = $("#dlg"), f = $("#dlg-form");
  // "Annulla" è type=button: chiude sempre, anche con campi obbligatori vuoti
  f.innerHTML = html + `<div class="row" style="margin-top:14px"><span class="sp"></span><button type="button" class="b" onclick="document.getElementById('dlg').close()">Annulla</button><button class="b pri" value="ok">Salva</button></div>`;
  f.onsubmit = async (e) => {
    e.preventDefault();
    try { await onOk(new FormData(f)); dlg.close(); render(); } catch (err) { /* toast già mostrato */ }
  };
  if (S.meta.sola_lettura) f.querySelectorAll("input, select, textarea").forEach((x) => x.disabled = true);
  dlg.showModal();
}

// ------------------------------------------------------------------ avvio
async function init() {
  S.meta = await get("meta");
  if (S.meta.sola_lettura) {
    document.body.classList.add("ro");
    const u = S.meta.utente || {};
    document.body.insertAdjacentHTML("afterbegin", `<div id="banner-ro">Sola lettura${u.visualizzato || u.nome ? ` · ${esc(u.visualizzato || u.nome)}` : ""}: puoi consultare tutto ma non modificare</div>`);
  }
  const o = new Date(S.meta.oggi + "T12:00");
  S.anno = o.getFullYear(); S.mese = o.getMonth() + 1;
  document.querySelectorAll("#tabs button").forEach((b) => b.onclick = () => { S.tab = b.dataset.tab; render(); });
  $("#sel-lavoratore").onchange = (e) => { S.lid = +e.target.value; render(); };
  await ricarica();
  render();
}
async function ricarica() {
  S.set = await get("impostazioni");
  S.lavoratori = await get("lavoratori");
  if (!S.lavoratori.find((w) => w.id === S.lid)) S.lid = S.lavoratori[0]?.id ?? null;
  const sel = $("#sel-lavoratore");
  sel.hidden = !S.set.mod_multi || S.lavoratori.length < 2;
  $('#tabs [data-tab="report"]').hidden = !S.set.mod_report;
  if (!S.set.mod_report && S.tab === "report") S.tab = "panoramica";
  sel.innerHTML = S.lavoratori.map((w) => `<option value="${w.id}" ${w.id === S.lid ? "selected" : ""}>${esc(w.nome)} ${esc(w.cognome)}</option>`).join("");
}

async function render() {
  document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === S.tab));
  const m = $("#main");
  if (!S.lid && !["impostazioni", "lavoratore"].includes(S.tab)) S.tab = "lavoratore";
  if (S.meta.sola_lettura && S.tab === "impostazioni") S.tab = "panoramica";
  try { m.innerHTML = await VISTE[S.tab](); } catch (e) { m.innerHTML = `<div class="avviso">Errore: ${esc(e.message)}</div>`; }
  tabelleResponsive(m);
  if (S.meta.sola_lettura) m.querySelectorAll("form input, form select, form textarea, .sw input").forEach((x) => x.disabled = true);
}

// Su telefono le tabelle diventano schede: ogni cella riceve l'etichetta della sua colonna
function tabelleResponsive(root) {
  root.querySelectorAll("table:not(.noresp)").forEach((t) => {
    const intest = [...(t.rows[0]?.cells || [])].map((c) => c.tagName === "TH" ? c.textContent.trim() : "");
    if (!intest.some(Boolean)) return;
    t.classList.add("resp");
    [...t.rows].slice(1).forEach((r) => [...r.cells].forEach((c, i) => {
      c.dataset.label = intest[i] || "";
      if (!c.textContent.trim() && !c.querySelector("input,select,button")) c.classList.add("vuota");
    }));
  });
}

// ------------------------------------------------------------- panoramica
// residuo di un trimestre diviso tra INPS e Cassa Colf: il versato copre prima l'INPS (il bollettino), poi la Cassa Colf
const restoQ = (q) => { const i = Math.max(0, q.inps_totale - q.pagato); return { inps: i, cassa: Math.max(0, q.totale - q.pagato - i), tot: q.totale - q.pagato }; };
const segnaQ = (q) => { const r = restoQ(q); const v = r.inps > 0.004 ? r.inps : r.tot; return `<button class="b sm" onclick="dlgPagamento('inps','${q.riferimento}',${v.toFixed(2)})">Segna versato</button>`; };
async function vPanoramica() {
  const p = await get(L("panoramica"));
  const s = S.set;
  let h = p.avvisi.map((a) => `<div class="avviso">⚠️ ${esc(a)}</div>`).join("");
  h += `<div class="grid">`;
  h += kpi("Arretrati da pagare", eur(p.saldo.totale), p.saldo.mesi.length ? `${p.saldo.mesi.length} mesi non saldati` : "tutto pagato", p.saldo.totale > 0.01 ? "bad" : "ok");
  if (p.mese_corrente) h += kpi(`Netto ${p.mese_corrente.titolo}`, eur(p.mese_corrente.netto), `${num(p.mese_corrente.ore_lavorate)} ore · entro il ${dt(p.mese_corrente.scadenza_pagamento)}`);
  h += kpi("Ferie residue", `${num(p.ferie_residue)} h`, `maturate ${num(p.ferie_maturate)} · godute ${num(p.ferie_godute)} dall'assunzione`, p.ferie_residue < -0.01 ? "bad" : "");
  if (p.tredicesima) h += kpi(`Tredicesima ${p.tredicesima.anno}`, eur(p.tredicesima.maturata), `su ${eur(p.tredicesima.totale_anno)} dell'anno intero`);
  if (p.tfr) h += kpi("TFR da liquidare", eur(p.tfr.fondo), p.tfr.anticipi_dati ? `maturato ${eur(p.tfr.maturato)} − anticipi ${eur(p.tfr.anticipi_dati)} · ${p.tfr.anticipo_gia_quest_anno ? `prossimo anticipo dal ${p.tfr.anno + 1}, fino a ${eur(p.tfr.anticipo_max_70)}` : `anticipabile ora ${eur(p.tfr.anticipo_max_70)}`}` : `anticipabile ora fino a ${eur(p.tfr.anticipo_max_70)} (70%)`);
  if (p.permessi) h += kpi(`Permessi ${p.permessi.anno}`, `${num(p.permessi.residui)} h`, `usate ${num(p.permessi.usati)} su ${num(p.permessi.spettanti)}`);
  h += `<div class="kpi"><div class="l">Paga oraria lorda</div><div class="v">${eur(p.paga.paga_oraria)}</div><div class="s">${esc(p.lavoratore.ore_settimanali)} ore/settimana</div></div>`;
  h += `</div>`;
  if (p.saldo.mesi.length) {
    h += `<div class="card"><h3>Da pagare</h3><table><tr><th>Mese</th><th class="n">Netto dovuto</th><th class="n">Pagato</th><th class="n">Differenza</th><th>Scadenza</th><th></th></tr>`;
    h += p.saldo.mesi.map((m) => `<tr><td><a href="#" onclick="apriCedolino('${m.riferimento}');return false">${esc(m.titolo)}</a></td><td class="n">${eur(m.netto)}</td><td class="n">${eur(m.pagato)}</td><td class="n"><b>${eur(m.da_pagare)}</b></td><td>${dt(m.scadenza)}</td><td>${m.da_pagare > 0 ? `<button class="b sm" onclick="dlgPagamento('stipendio','${m.riferimento}',${m.da_pagare})">Registra pagamento</button>` : ""}</td></tr>`).join("");
    h += `</table><p class="small muted">Le differenze dei mesi passati nascono quasi sempre da festività o tredicesima non pagate: controlla il cedolino del mese.</p></div>`;
  }
  if (p.inps_da_pagare?.length) {
    h += `<div class="card"><h3>Contributi da versare</h3><table><tr><th>Trimestre</th><th class="n">Ore</th><th class="n">INPS</th>${S.set.mod_cassa_colf ? `<th class="n">Cassa Colf</th><th class="n">Totale</th>` : ""}<th>Scadenza</th><th></th></tr>`;
    h += p.inps_da_pagare.map((q) => { const r = restoQ(q); return `<tr><td>${q.riferimento}</td><td class="n">${num(q.ore)}</td><td class="n">${eur(r.inps)}</td>${S.set.mod_cassa_colf ? `<td class="n">${eur(r.cassa)}</td><td class="n"><b>${eur(r.tot)}</b></td>` : ""}<td>${dt(q.scadenza)}</td><td>${segnaQ(q)}</td></tr>`; }).join("");
    h += `</table>${S.set.mod_cassa_colf ? `<p class="small muted">INPS: l'importo dell'avviso pagoPA. Cassa Colf: contributo di assistenza contrattuale (codice F2), da aggiungere al bollettino. "Segna versato" propone l'importo INPS; quanto versi copre prima l'INPS, poi la Cassa Colf.</p>` : ""}</div>`;
  }
  return h;
}
const kpi = (l, v, s, cls = "") => `<div class="kpi ${cls}"><div class="l">${esc(l)}</div><div class="v">${v}</div><div class="s">${esc(s || "")}</div></div>`;
function apriCedolino(rif) { const [a, m] = rif.split("-"); S.anno = +a; S.mese = +m; S.tab = "cedolino"; render(); }

function dlgPagamento(tipo, rif, importo, voci = [], descrVoci = []) {
  const elenco = descrVoci.length ? `<p class="small">Voci: ${descrVoci.map(esc).join(" · ")}</p>
    <p class="small muted">Se l'importo è maggiore, la differenza salda le altre voci aperte del mese${S.set.usa_eccedenze ? " e poi i debiti più vecchi" : ""}.</p>` : "";
  dialogo(`<h3>Registra ${tipo === "inps" ? "versamento contributi" : "pagamento"} – ${esc(rif)}</h3>${elenco}
    <div class="form"><label class="f">Data pagamento<input type="date" name="data" value="${S.meta.oggi}" required></label>
    <label class="f">Importo (€)<input type="number" step="0.01" name="importo" value="${(+importo).toFixed(2)}" required></label>
    <label class="f">Riferimento bonifico / pagamento<input name="rif_bonifico" placeholder="es. CRO, TRN, contanti"></label>
    <label class="f">Nota<input name="nota"></label></div>`,
    (f) => post(L("pagamenti"), { tipo, riferimento: rif, data: f.get("data"), importo: +f.get("importo"),
      rif_bonifico: f.get("rif_bonifico") || null, nota: f.get("nota") || null, voci: voci.length ? voci : null }));
}

// ------------------------------------------------------------- calendario
async function vCalendario() {
  const c = await get(L(`calendario?${ym()}`));
  const tipi = S.meta.tipi_voce;
  let h = `<div class="row">${meseNav()}<span class="sp"></span>
    <button class="b" onclick="compila(false)" title="Riempie i giorni vuoti del mese con l'orario contrattuale">${S.set.precompila_calendario ? "Riempi i giorni vuoti" : "Compila con orario contrattuale"}</button>
    <button class="b" onclick="apriCedolino('${S.anno}-${String(S.mese).padStart(2, "0")}')">Vai al cedolino</button></div>`;
  h += `<div class="cal">` + GG.map((g) => `<div class="h">${g}</div>`).join("");
  const primo = new Date(c.giorni[0].data + "T12:00");
  for (let i = 0; i < (primo.getDay() + 6) % 7; i++) h += `<div></div>`;
  for (const g of c.giorni) {
    const n = +g.data.slice(8);
    const fest = g.festivita && S.set.mod_festivita;
    const cls = ["day", !g.in_servizio && "off", fest && "fest", g.data === S.meta.oggi && "today"].filter(Boolean).join(" ");
    let pills = Object.entries(g.voci).map(([t, o]) => t === "festivita_esclusa" ? `<span class="pill p-${t}">fest. esclusa</span>` : `<span class="pill p-${t}" title="${esc(etichetta(t))}"><span class="t">${esc(etichetta(t))} </span>${num(o)}h</span>`).join("");
    h += `<div class="${cls}" ${g.in_servizio ? `onclick='dlgGiorno(${JSON.stringify(g).replace(/'/g, "&#39;")})'` : ""}>
      <div class="num">${n}${g.previste ? `<span class="prev">${num(g.previste)}h</span>` : ""}</div>
      ${fest ? `<div class="fn">${esc(g.festivita)}</div>` : ""}${pills}${g.nota ? `<div class="fn">📝 ${esc(g.nota)}</div>` : ""}</div>`;
  }
  h += `</div>`;
  if (c.cedolino) {
    const k = c.cedolino;
    h += `<div class="grid" style="margin-top:14px">${kpi("Ore lavorate", num(k.ore_lavorate))}${kpi("Lordo", eur(k.lordo))}${kpi("Netto da pagare", eur(k.netto), "entro il " + dt(k.scadenza_pagamento))}${kpi("Pagato", eur(k.pagato), "", k.da_pagare > 0.01 ? "bad" : "ok")}</div>`;
  }
  h += `<p class="small muted">Clicca su un giorno per inserire ore lavorate, ferie, malattia, permessi o assenze. In alto a destra di ogni giorno le ore previste da contratto.
    ${tipiLegenda(tipi)}</p>`;
  return h;
}
const etichetta = (t) => ({ lavoro: "Lavoro", ferie: "Ferie", malattia: "Malattia", permesso: "Permesso", non_retribuito: "Non retr." }[t] || t);
const tipiLegenda = () => ["lavoro", "ferie", "malattia", "permesso", "non_retribuito"].map((t) => `<span class="pill p-${t}">${etichetta(t)}</span>`).join("") + (S.set.mod_festivita ? `<span class="pill p-fest">Festività</span>` : "");

function tipiAttivi() {
  return ["lavoro", "ferie", "permesso", "malattia", "non_retribuito"].filter((t) =>!(t === "malattia" && !S.set.mod_malattia) && !(t === "permesso" && !S.set.mod_permessi));
}
function dlgGiorno(g) {
  const d = new Date(g.data + "T12:00");
  let h = `<h3>${GG_LUNGO[(d.getDay() + 6) % 7]} ${dt(g.data)}${g.festivita ? " – " + esc(g.festivita) : ""}</h3>`;
  if (g.festivita && S.set.mod_festivita) h += `<p class="small muted">Festività: viene pagata in automatico (1/6 dell'orario settimanale). Se lavora, le ore hanno la maggiorazione del ${S.set.maggiorazione_festiva_pct}%.</p>`;
  h += `<div class="row"><button type="button" class="b sm" onclick="this.form.lavoro.value=${g.previste || 0}">Giornata standard (${num(g.previste)} h)</button>
        <button type="button" class="b sm" onclick="this.form.ferie.value=${g.previste || 0};this.form.lavoro.value=''">Tutto ferie</button>
        ${S.set.mod_permessi ? `<button type="button" class="b sm" onclick="this.form.permesso.value=${g.previste || 0};this.form.lavoro.value=''">Tutto permesso</button>` : ""}
        <button type="button" class="b sm" onclick="[...this.form.querySelectorAll('input[type=number]')].forEach(i=>i.value='')">Svuota</button></div>`;
  h += `<div class="form">` + tipiAttivi().map((t) => `<label class="f">${esc(S.meta.tipi_voce[t])} (ore)<input type="number" step="0.25" min="0" name="${t}" value="${g.voci[t] ?? ""}"></label>`).join("") + `</div>`;
  if (g.festivita && S.set.mod_festivita) h += `<label class="sw"><input type="checkbox" name="festivita_esclusa" ${"festivita_esclusa" in g.voci ? "checked" : ""}><span>Non pagare questa festività<div class="d">Solo se cade in un periodo di assenza non retribuita.</div></span></label>`;
  h += `<label class="f" style="margin-top:8px">Nota<input name="nota" value="${esc(g.nota || "")}"></label>`;
  dialogo(h, (f) => {
    const voci = {};
    for (const t of tipiAttivi()) { const v = parseFloat(f.get(t)); if (v > 0) voci[t] = { ore: v, nota: f.get("nota") || null }; }
    if (f.get("festivita_esclusa")) voci.festivita_esclusa = { ore: 1, nota: f.get("nota") || null };
    if (!Object.keys(voci).length && f.get("nota")) toast("La nota si salva solo insieme a delle ore");
    const assenza = ["ferie", "permesso", "malattia"].reduce((t, k) => t + (voci[k]?.ore || 0), 0);
    if (voci.lavoro && assenza && g.previste && voci.lavoro.ore + assenza > g.previste
        && !confirm(`Hai ${num(voci.lavoro.ore)} ore di lavoro e ${num(assenza)} di ferie/permesso/malattia: in tutto ${num(voci.lavoro.ore + assenza)} ore, più delle ${num(g.previste)} previste. Verrebbero pagate tutte. Salvo lo stesso?\n\nSe non ha lavorato, premi Annulla e svuota le ore di lavoro (o usa "Tutto ferie").`))
      return Promise.reject(new Error("annullato"));
    return put(L(`giorno/${g.data}`), voci);
  });
}
async function compila(sovrascrivi) {
  const r = await post(L("compila"), { anno: S.anno, mese: S.mese, sovrascrivi });
  toast(`Compilati ${r.compilati} giorni (festività e giorni già compilati saltati)`);
  render();
}

// --------------------------------------------------------------- cedolino
const STATO = { pagata: ["✓ pagata", "ok"], parziale: ["parziale", "warn"], da_pagare: ["da pagare", "bad"] };
// riferimento bonifico breve: dal testo copiato dalla banca tiene solo il codice (il testo intero resta nel tooltip)
function rifBreve(t) {
  if (!t) return "";
  const m = String(t).match(/(?:codice\s+riferimento|CRO|TRN)\s*:?\s*([A-Z0-9]{8,})/i);
  const breve = m ? m[1] : String(t).length > 40 ? String(t).slice(0, 38) + "…" : String(t);
  return `<span class="rif" title="${esc(t)}">${esc(breve)}</span>`;
}
function meseRif(r) { const [a, m] = String(r || "").split("-"); return m ? `${S.meta.mesi[+m]} ${a}` : esc(r); }
function fontiTesto(x) {
  const righe = (x.fonti || []).map((f) => {
    const pag = f.tipo === "pagamento";
    const rifLungo = f.rif_bonifico && rifBreve(f.rif_bonifico).includes("…") || /(?:codice\s+riferimento|CRO|TRN)/i.test(f.rif_bonifico || "");
    const dett = [f.nota ? esc(f.nota) : "", rifLungo ? `<span class="rif">${esc(f.rif_bonifico)}</span>` : ""].filter(Boolean).join("<br>");
    return `<div class="fonte"><div>${eur(f.importo)} ${pag ? "il " + dt(f.data) : "rettifica"}${f.rif_bonifico ? " · " + rifBreve(f.rif_bonifico) : ""}${f.eccedenza ? ` <i>(eccedenza di ${meseRif(f.mese)})</i>` : ""}${pag ? ` <button class="b sm del" title="Elimina questo pagamento" onclick="eliminaFonte(${f.id},${f.totale ?? f.importo},'${esc(f.data || "")}','${esc(f.mese)}')">✕</button>` : ""}</div>${dett ? `<div class="fonte-dett">${dett}</div>` : ""}</div>`;
  });
  if (righe.length <= 1) return righe.join("");
  const tot = x.fonti.reduce((a, f) => a + f.importo, 0);
  return `<details><summary>pagata con ${righe.length} versamenti (${eur(tot)})</summary>${righe.join("")}</details>`;
}
async function eliminaFonte(id, totale, data, mese) {
  const altro = mese !== `${S.anno}-${String(S.mese).padStart(2, "0")}`;
  if (!confirm(`Eliminare il pagamento di ${eur(totale)} del ${dt(data)}${altro ? ` (registrato su ${meseRif(mese)})` : ""}?\nViene tolto da tutti i mesi su cui era stato distribuito.`)) return;
  await del(`pagamenti/${id}`); render();
}
function rigaVoce(x, ore, tariffa, lordo) {
  const st = STATO[x.stato];
  const sel = x.residuo > 0.004 ? `<input type="checkbox" class="selv" data-k="${esc(x.chiave)}" data-r="${x.residuo}" data-d="${esc(x.descrizione)}" onchange="aggSel()">` : "";
  const extra = x.id ? `${String(x.codice).startsWith("tfr") ? ` <button class="b sm" title="PDF dell'anticipo TFR con il dettaglio" onclick="pdfAnticipo(${x.id})">⬇ PDF</button>` : ""} <button class="b sm del" onclick="eliminaExtra(${x.id})">✕</button>` : "";
  const fonti = x.fonti?.length ? `<div class="small muted">${fontiTesto(x)}</div>` : "";
  return `<tr><td class="chk">${sel}</td><td>${esc(x.descrizione)}${extra}${fonti}</td><td class="n">${ore}</td><td class="n tar">${tariffa}</td>
    <td class="n lor">${lordo}</td><td class="n">${x.netto != null ? eur(x.netto) : ""}</td>
    <td class="n">${st ? `<span class="st ${st[1]}">${st[0]}${x.stato === "parziale" ? " " + eur(x.residuo) : ""}</span>` : ""}</td></tr>`;
}
async function vCedolino() {
  const c = await get(L(`cedolino?${ym()}`));
  S.ced = c;
  let h = `<div class="row">${meseNav()}<span class="sp"></span>
    <button class="b" onclick="pdfCedolino()">⬇ PDF</button>
    <button class="b" onclick="scarica(L('export/cedolino.xlsx?${ym()}'))">⬇ Excel</button></div>`;
  h += `<div class="card"><h3>Prospetto paga – ${esc(c.titolo)}</h3><table class="ced noresp">
    <tr><th class="chk"></th><th>Voce</th><th class="n">Ore</th><th class="n tar">Tariffa</th><th class="n lor">Lordo</th><th class="n">Netto</th><th class="n">Stato</th></tr>`;
  h += c.righe.map((r) => rigaVoce(r, num(r.ore), r.tariffa ? eur(r.tariffa) : "", eur(r.importo))).join("");
  if (!c.righe.length) h += `<tr><td></td><td colspan="6" class="muted">Nessuna ora registrata: compila il calendario.</td></tr>`;
  const tot = (lab, val, cls = "", stile = "") => `<tr class="${cls}"><td class="chk"></td><td colspan="2">${lab}</td><td class="tar"></td><td class="lor"></td><td class="n" style="${stile}">${val}</td><td></td></tr>`;
  h += tot("Totale lordo", eur(c.lordo), "tot");
  if (c.trattenuta_inps) h += tot(`Trattenuta contributi a carico lavoratrice <span class="muted small">(${num(c.ore_retribuite_inps)} ore)</span>`, eur(-c.trattenuta_inps));
  h += tot("Netto ore", eur(c.netto_ore));
  h += c.non_soggette.map((x) => rigaVoce(x, "", "", "")).join("");
  h += tot("NETTO DA PAGARE", eur(c.netto), "tot");
  h += tot("Pagamenti registrati per il mese", eur(c.pagato));
  if (c.credito > 0.004) h += tot(`Credito non ancora usato <span class="muted small">(pagato in più)</span>`, eur(-c.credito));
  h += tot("Resta da pagare", eur(c.da_pagare), "tot", `color:${c.da_pagare > 0.01 ? "var(--bad)" : "var(--ok)"}`) + `</table>
    <p class="small muted">Spunta le voci che hai pagato e premi "Paga voci selezionate": puoi indicare un importo diverso, la data e il riferimento del bonifico.</p>
    <div class="row azioni-ced" style="margin-top:8px"><button class="b pri" id="btn-sel" disabled onclick="pagaSelezionate('${c.riferimento}')">Paga voci selezionate</button>
    <button class="b" onclick="dlgPagamento('stipendio','${c.riferimento}',${Math.max(c.da_pagare, 0)})">Registra pagamento del mese</button>
    <button class="b" onclick="dlgExtra()">Aggiungi voce (anticipo TFR, rimborso…)</button>
    <span class="sp"></span><span class="muted small">Pagamento entro il ${dt(c.scadenza_pagamento)}</span></div></div>`;
  if (c.pagamenti.length) {
    const descr = Object.fromEntries([...c.righe, ...c.non_soggette].map((x) => [x.chiave, x.descrizione]));
    h += `<div class="card"><h3>Pagamenti registrati</h3><table class="resp"><tr><th>Data</th><th class="n">Importo</th><th>Riferimento</th><th>Voci</th><th>Nota</th><th></th></tr>`;
    h += c.pagamenti.map((p) => { const v = JSON.parse(p.voci || "[]"); return `<tr><td>${dt(p.data)}<span class="solo-tel"> · ${eur(p.importo)}</span></td><td class="n vuota">${eur(p.importo)}</td><td class="small" data-label="Riferimento"><span class="rif">${esc(p.rif_bonifico)}</span></td><td class="small" data-label="Voci">${v.length ? v.map((k) => esc(descr[k] || k)).join(", ") : "tutto il mese"}</td><td data-label="Nota">${esc(p.nota)}</td><td><button class="b sm del" onclick="eliminaPag(${p.id})">✕</button></td></tr>`; }).join("") + `</table></div>`;
  }
  return h;
}
// PDF del cedolino: tutte le voci o solo alcune (es. la tredicesima pagata a parte dallo stipendio)
const E13 = (x) => x.codice === "13A" || x.codice === "tredicesima";
function pdfCedolino() {
  const c = S.ced, voci = [...c.righe, ...c.non_soggette].filter((x) => Math.abs(x.importo) > 0.004);
  if (!S.set.pdf_cedolino_scelta || voci.length < 2) return scarica(L(`export/cedolino.pdf?${ym()}`));
  const ha13 = voci.some(E13);
  dialogo(`<h3>PDF del cedolino di ${esc(c.titolo)}</h3>
    <p class="small muted">Scegli le voci da mettere nel PDF: i totali, le trattenute e i pagamenti vengono ricalcolati solo su quelle.</p>
    ${ha13 ? `<div class="row"><button type="button" class="b sm" onclick="selPdf('solo13')">Solo tredicesima</button><button type="button" class="b sm" onclick="selPdf('no13')">Stipendio senza tredicesima</button><button type="button" class="b sm" onclick="selPdf('tutte')">Tutto</button></div>` : ""}
    <div class="form">${voci.map((x) => `<label class="sw"><input type="checkbox" name="voce" value="${esc(x.chiave)}" data-13="${E13(x) ? 1 : ""}" checked><span>${esc(x.descrizione)} <span class="muted small">${eur(x.netto ?? x.importo)}</span></span></label>`).join("")}</div>`,
    async () => {
      const scelte = [...document.querySelectorAll('#dlg-form input[name=voce]')], sel = scelte.filter((x) => x.checked).map((x) => x.value);
      if (!sel.length) { toast("Scegli almeno una voce"); throw new Error("vuoto"); }
      scarica(L(`export/cedolino.pdf?${ym()}` + (sel.length < scelte.length ? "&voci=" + encodeURIComponent(sel.join(",")) : "")));
    });
  document.querySelectorAll("#dlg-form input").forEach((x) => x.disabled = false);
  const ok = document.querySelector('#dlg-form button[value=ok]'); if (ok) ok.textContent = "⬇ Scarica PDF";
}
function selPdf(modo) {
  document.querySelectorAll('#dlg-form input[name=voce]').forEach((x) => x.checked = modo === "tutte" || (modo === "solo13") === !!x.dataset["13"]);
}
function pdfAnticipo(id) { scarica(L(`export/anticipo_tfr.pdf?id=${id}`)); }
function selezionate() { return [...document.querySelectorAll(".selv:checked")]; }
function aggSel() {
  const s = selezionate(), tot = s.reduce((a, el) => a + +el.dataset.r, 0), b = $("#btn-sel");
  b.disabled = !s.length; b.textContent = s.length ? `Paga voci selezionate (${eur(tot)})` : "Paga voci selezionate";
}
function pagaSelezionate(rif) {
  const s = selezionate();
  dlgPagamento("stipendio", rif, s.reduce((a, el) => a + +el.dataset.r, 0), s.map((el) => el.dataset.k), s.map((el) => el.dataset.d));
}
async function eliminaExtra(id) { if (confirm("Eliminare la voce?")) { await del(`extra/${id}`); render(); } }
async function eliminaPag(id) { if (confirm("Eliminare il pagamento?")) { await del(`pagamenti/${id}`); render(); } }
function dlgExtra() {
  const tipi = Object.entries(S.meta.tipi_extra).filter(([t]) => !(t.startsWith("tfr") && !S.set.mod_tfr));
  dialogo(`<h3>Nuova voce nel cedolino di ${S.meta.mesi[S.mese]} ${S.anno}</h3><div class="form">
    <label class="f">Tipo<select name="tipo">${tipi.map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
    <label class="f">Importo (€)<input type="number" step="0.01" name="importo" required></label>
    <label class="f" style="grid-column:1/-1">Descrizione<input name="descrizione" placeholder="es. Anticipo TFR 2026"></label></div>
    <p class="small muted">Queste voci non hanno trattenute. L'anticipo TFR viene scalato dal fondo TFR.</p>`,
    (f) => post(L("extra"), { anno: S.anno, mese: S.mese, tipo: f.get("tipo"), importo: +f.get("importo"), descrizione: f.get("descrizione") || S.meta.tipi_extra[f.get("tipo")] }));
}

// ------------------------------------------------------------------- anno
async function vAnno() {
  const a = await get(L(`anno?anno=${S.anno}`));
  const s = S.set;
  let h = `<div class="row"><button class="b" onclick="S.anno--;render()">‹</button><b style="min-width:60px;text-align:center">${S.anno}</b><button class="b" onclick="S.anno++;render()">›</button>${S.anno !== new Date(S.meta.oggi + "T12:00").getFullYear() ? `<button class="b" onclick="vaiOggi()">Anno corrente</button>` : ""}<span class="sp"></span>
    <button class="b" onclick="scarica(L('export/anno.pdf?anno=${S.anno}'))">⬇ PDF riepilogo</button>
    <button class="b" onclick="scarica(L('export/anno.xlsx?anno=${S.anno}'))">⬇ Excel completo</button></div>`;
  h += `<div class="card"><h3>Mesi</h3><table><tr><th>Mese</th><th class="n">Ore</th><th class="n">Lordo</th><th class="n">Trattenute</th><th class="n">13ª / extra</th><th class="n">Netto</th><th class="n">Pagato</th><th class="n">Da pagare</th><th></th></tr>`;
  h += a.mesi.map((m) => `<tr><td><a href="#" onclick="apriCedolino('${S.anno}-${String(m.mese).padStart(2, "0")}');return false">${esc(m.titolo)}</a></td><td class="n">${num(m.ore_lavorate)}</td><td class="n">${eur(m.lordo)}</td><td class="n">${eur(m.trattenuta_inps)}</td><td class="n">${eur(m.non_soggette)}</td><td class="n">${eur(m.netto)}</td><td class="n">${eur(m.pagato)}</td><td class="n">${eur(m.da_pagare)}</td></tr>`).join("");
  const t = a.totali;
  h += `<tr class="tot"><td>Totale</td><td class="n">${num(t.ore_lavorate)}</td><td class="n">${eur(t.lordo)}</td><td class="n">${eur(t.trattenuta_inps)}</td><td class="n">${eur(t.non_soggette)}</td><td class="n">${eur(t.netto)}</td><td class="n">${eur(t.pagato)}</td><td class="n">${eur(t.da_pagare)}</td></tr></table></div>`;
  const f = a.ferie;
  const gg = (lista) => lista.map((x) => `${x.data.slice(8, 10)}/${x.data.slice(5, 7)}${x.ore !== f.ore_giornata ? ` (${num(x.ore)} h)` : ""}`).join(", ");
  h += `<div class="card"><h3>Ferie ${S.anno}</h3><div class="grid">`;
  h += kpi("Residuo al 1° gennaio", `${num(f.residuo_iniziale)} h`, "riportato dall'anno prima");
  h += kpi("Maturate nell'anno", `+ ${num(f.maturate_anno)} h`, `${num(f.maturazione_mensile)} h al mese`);
  h += kpi("Godute nell'anno", `− ${num(f.godute_anno)} h`, f.rettifiche_anno ? `rettifiche ${num(f.rettifiche_anno)} h` : "segnate nel calendario");
  h += kpi(S.anno >= new Date().getFullYear() ? "Residuo oggi" : "Residuo a fine anno", `${num(f.residuo_finale)} h`,
    f.ore_giornata ? `≈ ${num(f.giorni_residui)} giornate da ${num(f.ore_giornata)} h` : "", f.residuo_finale < -0.01 ? "bad" : "");
  h += `</div><table><tr><th>Mese</th><th class="n">Maturate</th><th class="n">Godute</th><th>Giorni di ferie</th><th class="n">Rettifiche</th><th class="n">Residuo</th><th>Note</th></tr>`;
  h += f.mesi.map((m) => `<tr><td>${esc(m.titolo)}</td><td class="n">${num(m.maturate)}</td><td class="n">${m.godute ? num(m.godute) : ""}</td><td class="small">${gg(m.giorni)}</td><td class="n">${m.rettifiche ? num(m.rettifiche) : ""}</td><td class="n">${num(m.residuo)}</td><td class="small muted">${esc(m.motivo)}</td></tr>`).join("");
  h += `</table><p class="small muted">Ogni mese maturano ${num(f.maturazione_mensile)} ore (${s.ferie_giorni_annui} giorni l'anno riproporzionati all'orario: ${num(f.ore_annue)} ore). Si scalano i giorni segnati come <b>Ferie</b> nel calendario. Un residuo negativo vuol dire ferie godute in anticipo, recuperate con le maturazioni dei mesi seguenti.</p></div>`;
  if (s.mod_tredicesima) {
    h += `<div class="card"><h3>Tredicesima ${S.anno}: ${eur(a.tredicesima)}</h3><p class="small muted">Formula: paga oraria × ore settimanali × 52 / 12 × mesi maturati / 12. ${s.tredicesima_in_dicembre ? "Inserita in automatico nel cedolino di dicembre." : "Non inserita in automatico: aggiungila come voce nel cedolino."}</p>
      <div class="small">${a.tredicesima_mesi.map((m) => `${S.meta.mesi[m.mese].slice(0, 3)} ${eur(m.rateo)}`).join(" · ")}</div></div>`;
  }
  if (s.mod_tfr && a.tfr) {
    h += `<div class="card"><h3>TFR</h3><table><tr><th>Anno</th><th class="n">Fondo inizio</th><th class="n">Retribuzione utile</th><th class="n">Quota /13,5</th><th class="n">Rivalutazione</th><th class="n">Anticipi</th><th class="n">Fondo fine</th></tr>`;
    h += a.tfr.anni.map((x) => `<tr><td>${x.anno}${x.parziale ? " <span class='muted small'>(in corso)</span>" : ""}</td><td class="n">${eur(x.fondo_inizio)}</td><td class="n">${eur(x.retribuzione_utile)}</td><td class="n">${eur(x.quota)}</td><td class="n">${eur(x.rivalutazione)} <span class="muted small">${num(x.coefficiente_pct)}%${x.istat_mancante ? "⚠️" : ""}</span></td><td class="n">${eur(x.anticipi)}</td><td class="n"><b>${eur(x.fondo_fine)}</b></td></tr>`).join("");
    h += `</table><p class="small muted">Anticipo massimo (70%): ${eur(a.tfr.anticipo_max_70)}. Rivalutazione = 1,5% + 75% dell'inflazione ISTAT (da inserire in Impostazioni).</p></div>`;
  }
  if (a.inps.length) {
    h += `<div class="card"><h3>Contributi trimestrali</h3><table><tr><th>Trimestre</th><th class="n">Ore</th><th class="n">INPS</th>${s.mod_cassa_colf ? `<th class="n">Cassa Colf</th>` : ""}<th class="n">Totale</th><th class="n">Lavoratrice</th><th class="n">Datore</th><th>Scadenza</th><th class="n">Versato</th><th></th></tr>`;
    h += a.inps.map((q) => `<tr><td>${q.riferimento}</td><td class="n">${num(q.ore)}</td><td class="n">${eur(q.inps_totale)}</td>${s.mod_cassa_colf ? `<td class="n">${eur(q.cassa_colf_totale)}</td>` : ""}<td class="n">${eur(q.totale)}</td><td class="n">${eur(q.quota_lavoratore)}</td><td class="n">${eur(q.quota_datore)}</td><td>${dt(q.scadenza)}</td><td class="n">${eur(q.pagato)}</td><td>${q.ore && q.pagato < q.totale - 0.01 ? segnaQ(q) : ""}</td></tr>`).join("");
    h += `</table><p class="small muted">${s.inps_ore_settimane ? "Ore come le conta l'INPS: orario settimanale × settimane (domenica-sabato) del trimestre, meno le ore non retribuite, più quelle pagate oltre l'orario." : "Ore retribuite: lavoro, ferie, festività, permessi, malattia."}${s.mod_cassa_colf ? " Il totale comprende la Cassa Colf (codice F2): se nel bollettino non c'è, resta da versare." : ""}</p></div>`;
  }
  if (s.mod_festivita) {
    h += `<div class="card"><h3>Festività ${S.anno}</h3><table><tr><th>Data</th><th>Giorno</th><th>Festività</th><th>Stato</th></tr>`;
    h += a.festivita.map((f) => `<tr><td>${dt(f.data)}</td><td>${f.giorno}</td><td>${esc(f.nome)}</td><td>${f.esclusa ? "non pagata" : f.lavorata ? `lavorata (+${s.maggiorazione_festiva_pct}%)` : "pagata 1/6"}</td></tr>`).join("") + `</table></div>`;
  }
  if (s.mod_permessi) {
    const p = a.permessi;
    h += `<div class="card"><h3>Permessi retribuiti ${S.anno}</h3>Usate <b>${num(p.usati)}</b> ore su ${num(p.spettanti)}${p.rettifiche ? ` (rettifiche ${num(p.rettifiche)})` : ""} · residue <b>${num(p.residui)}</b>${p.giorni.length ? `<div class="small">Giorni: ${gg(p.giorni)}</div>` : ""}
      <p class="small muted">Sono un monte a parte, diverso dalle ferie: permessi pagati per visite mediche documentate (art. 19 CCNL), ${num(s.permessi_ore_annue)} ore l'anno${s.permessi_riproporziona ? ", riproporzionate all'orario sotto le 30 ore settimanali" : ""}. Non maturano mese per mese e non passano all'anno dopo. Si scalano i giorni segnati come <b>Permesso</b> nel calendario; i giorni segnati come Ferie vanno nel riquadro Ferie.</p></div>`;
  }
  return h;
}

// ------------------------------------------------------------- lavoratore
async function vLavoratore() {
  const w = S.lavoratori.find((x) => x.id === S.lid);
  let h = "";
  if (!w || S._nuovo) return formLavoratore(null);
  h += formLavoratore(w);
  const paghe = await get(L("paghe"));
  h += `<div class="card"><h3>Paghe e scatti</h3><table><tr><th>Dal</th><th class="n">Paga oraria lorda</th><th class="n">Paga base</th><th class="n">Superminimo</th><th class="n">Netto fisso</th><th>Nota</th><th></th></tr>`;
  h += paghe.map((p) => `<tr><td>${dt(p.dal)}</td><td class="n">${eur(p.paga_oraria)}</td><td class="n">${p.paga_base ? eur(p.paga_base) : ""}</td><td class="n">${p.superminimo ? eur(p.superminimo) : ""}</td><td class="n">${p.netto_fisso ? eur(p.netto_fisso) : ""}</td><td>${esc(p.nota)}</td><td><button class="b sm del" onclick="delRiga('paghe',${p.id})">✕</button></td></tr>`).join("");
  h += `</table><div class="row" style="margin-top:10px"><button class="b" onclick="dlgPaga()">Aggiungi paga / scatto</button></div>
    <p class="small muted">Ogni riga vale dalla data indicata. "Netto fisso" è facoltativo: se lo compili, la trattenuta diventa lordo − netto invece di quella calcolata dalle tabelle INPS.</p></div>`;
  if (S.set.mod_tfr) {
    const t = await get(L("tfr"));
    h += `<div class="card"><h3>TFR</h3><div class="grid">`;
    h += kpi("Maturato dall'assunzione", eur(t.maturato), "quote annue + rivalutazione");
    h += kpi("Anticipi già dati", eur(t.anticipi_dati), t.anticipi_lista.length ? `${t.anticipi_lista.length} ${t.anticipi_lista.length === 1 ? "anticipo" : "anticipi"}` : "nessuno");
    h += kpi("Fondo da liquidare", eur(t.fondo), "spetterebbe oggi alla cessazione");
    h += t.anticipo_gia_quest_anno
      ? kpi("Anticipabile ora", eur(0), `già anticipato nel ${t.anno}: dal ${t.anno + 1} fino a circa ${eur(t.anticipo_max_70)}`)
      : kpi("Anticipabile ora", eur(t.anticipo_max_70), t.base_70, "ok");
    h += `</div>`;
    if (t.anticipi_lista.length) {
      h += `<table><tr><th>Cedolino</th><th>Voce</th><th class="n">Importo</th><th class="n">Pagato</th><th class="n">Da pagare</th><th></th></tr>`;
      h += t.anticipi_lista.map((a) => `<tr><td><a href="#" onclick="apriCedolino('${a.anno}-${String(a.mese).padStart(2, "0")}');return false">${esc(a.titolo)}</a></td><td>${esc(a.descrizione)}</td><td class="n">${eur(a.importo)}</td><td class="n">${eur(a.pagato)}</td><td class="n">${a.residuo > 0.004 ? `<b>${eur(a.residuo)}</b>` : eur(0)}</td><td><button class="b sm" title="PDF con il dettaglio" onclick="pdfAnticipo(${a.id})">⬇ PDF</button></td></tr>`).join("") + `</table>`;
    }
    h += `<p class="small muted">Gli anticipi si inseriscono nel cedolino del mese con "Aggiungi voce" → Anticipo TFR. Il CCNL permette un anticipo all'anno, fino al 70% di quanto maturato. Dettaglio anno per anno in Anno e nel report TFR.</p></div>`;
  }
  if (S.set.mod_tredicesima) {
    const a = new Date(S.meta.oggi + "T12:00").getFullYear();
    const r = await get(L(`tredicesima?anno=${a}`));
    h += `<div class="card"><h3>Tredicesima ${a}</h3><div class="grid">`;
    h += kpi("Totale dell'anno", eur(r.totale), "se lavora fino a dicembre");
    h += kpi("Maturata a oggi", eur(r.maturata), `${r.mesi.filter((m) => m.matura && m.mese <= new Date(S.meta.oggi + "T12:00").getMonth() + 1).length} ratei`);
    h += kpi("Pagata", eur(r.pagata), r.in_busta ? `in busta ${eur(r.in_busta)}` : "non ancora in busta");
    h += kpi("Da pagare", eur(r.da_pagare), S.set.tredicesima_in_dicembre ? "nel cedolino di dicembre" : "da aggiungere come voce", r.da_pagare < 0.005 ? "ok" : a < new Date(S.meta.oggi + "T12:00").getFullYear() ? "bad" : "");
    h += `</div></div>`;
  }
  const rett = await get(L("rettifiche"));
  h += `<div class="card"><h3>Rettifiche manuali</h3><table><tr><th>Data</th><th>Tipo</th><th class="n">Valore</th><th>Pagato il</th><th>Riferimento</th><th>Nota</th><th></th></tr>`;
  h += rett.map((r) => `<tr><td>${dt(r.data)}</td><td>${esc(TIPI_RETT[r.tipo] || r.tipo)}</td><td class="n">${num(r.valore)}</td><td>${dt(r.data_pagamento)}</td><td>${esc(r.rif_bonifico)}</td><td>${esc(r.nota)}</td><td><button class="b sm del" onclick="delRiga('rettifiche',${r.id})">✕</button></td></tr>`).join("");
  h += `</table><div class="row" style="margin-top:10px"><button class="b" onclick="dlgRettifica()">Aggiungi rettifica</button></div>
    <p class="small muted">Per allineare saldi iniziali o correzioni. <b>Stipendio</b>: cambia il dovuto del mese della data (es. −20 se hai già dato 20 € fuori busta); compare nel cedolino come "Rettifica". <b>Tredicesima</b>: corregge la tredicesima dell'anno della data (e il TFR). Ferie, permessi e TFR: es. ferie concesse in più, TFR già liquidato fuori dall'app.</p></div>`;
  if (S.set.mod_multi) h += `<div class="row"><button class="b" onclick="S._nuovo=true;render()">+ Nuovo lavoratore</button><span class="sp"></span><button class="b del" onclick="eliminaLav()">Elimina questo lavoratore</button></div>`;
  return h;
}
const TIPI_RETT = {
  stipendio: "Stipendio del mese (€, + o −)", tredicesima: "Tredicesima dell'anno (€, + o −)",
  ferie_ore: "Ferie (ore, + o −)", permessi_ore: "Permessi (ore, + o −)", tfr_fondo: "Fondo TFR (€, + o −)",
};
function formLavoratore(w) {
  const o = w ? JSON.parse(w.orario || "{}") : { 3: 5 };
  const v = (k, d = "") => esc(w?.[k] ?? d);
  return `<div class="card"><h3>${w ? "Dati lavoratrice" : "Nuovo lavoratore"}</h3><form id="f-lav" onsubmit="salvaLav(event,${w?.id ?? "null"})"><div class="form">
    <label class="f">Nome<input name="nome" value="${v("nome")}" required></label>
    <label class="f">Cognome<input name="cognome" value="${v("cognome")}" required></label>
    <label class="f">Codice fiscale<input name="cf" value="${v("cf")}"></label>
    <label class="f">Indirizzo<input name="indirizzo" value="${v("indirizzo")}"></label>
    <label class="f">Data assunzione<input type="date" name="data_assunzione" value="${v("data_assunzione")}" required></label>
    <label class="f">Data cessazione<input type="date" name="data_cessazione" value="${v("data_cessazione")}"></label>
    <label class="f">Livello CCNL<input name="livello" value="${v("livello", "B")}"></label>
    <label class="f">Mansione<input name="mansione" value="${v("mansione")}"></label>
    <label class="f">Ore settimanali<input type="number" step="0.25" name="ore_settimanali" value="${v("ore_settimanali", 5)}" required></label>
    ${w ? "" : `<label class="f">Paga oraria lorda (€)<input type="number" step="0.01" name="paga_oraria" value="10" required></label>`}
    <label class="f">Patrono (MM-GG)<input name="patrono" value="${v("patrono", "06-29")}" placeholder="06-29"></label>
    <label class="f">Nome patrono<input name="nome_patrono" value="${v("nome_patrono", "Santi Pietro e Paolo")}"></label></div>
    <h3>Orario settimanale (ore per giorno)</h3><div class="row">${GG.map((g, i) => `<label class="f">${g}<input type="number" step="0.25" min="0" style="width:70px" name="o${i}" value="${o[i] ?? ""}"></label>`).join("")}</div>
    <label class="f">Note<textarea name="note" rows="2">${v("note")}</textarea></label>
    <div class="row" style="margin-top:10px"><button class="b pri">Salva</button>${S._nuovo ? `<button type="button" class="b" onclick="S._nuovo=false;render()">Annulla</button>` : ""}</div></form></div>`;
}
async function salvaLav(e, id) {
  e.preventDefault();
  const f = new FormData(e.target), d = Object.fromEntries(f);
  d.orario = {}; for (let i = 0; i < 7; i++) { const x = parseFloat(d["o" + i]); if (x > 0) d.orario[i] = x; delete d["o" + i]; }
  d.ore_settimanali = +d.ore_settimanali; d.data_cessazione = d.data_cessazione || null;
  if (id) await put(`lavoratori/${id}`, d); else { d.paga_oraria = +d.paga_oraria; const r = await post("lavoratori", d); S.lid = r.id; S._nuovo = false; }
  toast("Salvato"); await ricarica(); render();
}
async function eliminaLav() { if (confirm("Eliminare il lavoratore e TUTTI i suoi dati?")) { await del(`lavoratori/${S.lid}`); S.lid = null; await ricarica(); render(); } }
async function delRiga(t, id) { if (confirm("Eliminare?")) { await del(`${t}/${id}`); render(); } }
function dlgPaga() {
  dialogo(`<h3>Nuova paga</h3><div class="form">
    <label class="f">Valida dal<input type="date" name="dal" required></label>
    <label class="f">Paga oraria lorda (€)<input type="number" step="0.01" name="paga_oraria" required></label>
    <label class="f">Paga base minima (€)<input type="number" step="0.01" name="paga_base"></label>
    <label class="f">Superminimo (€)<input type="number" step="0.01" name="superminimo"></label>
    <label class="f">Netto fisso orario (€, facoltativo)<input type="number" step="0.01" name="netto_fisso"></label>
    <label class="f">Nota<input name="nota" placeholder="es. scatto anzianità"></label></div>`,
    (f) => post(L("paghe"), { dal: f.get("dal"), paga_oraria: +f.get("paga_oraria"), paga_base: +f.get("paga_base") || null, superminimo: +f.get("superminimo") || null, netto_fisso: +f.get("netto_fisso") || null, nota: f.get("nota") }));
}
function dlgRettifica() {
  dialogo(`<h3>Nuova rettifica</h3><div class="form">
    <label class="f">Data<input type="date" name="data" value="${S.meta.oggi}" required></label>
    <label class="f">Tipo<select name="tipo">${Object.entries(TIPI_RETT).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select></label>
    <label class="f">Valore<input type="number" step="0.01" name="valore" required></label>
    <label class="f">Nota<input name="nota"></label>
    <label class="f">Data pagamento (facoltativa)<input type="date" name="data_pagamento"></label>
    <label class="f">Riferimento bonifico / pagamento<input name="rif_bonifico" placeholder="es. CRO, TRN, contanti"></label></div>`,
    (f) => post(L("rettifiche"), { data: f.get("data"), tipo: f.get("tipo"), valore: +f.get("valore"), nota: f.get("nota"),
      data_pagamento: f.get("data_pagamento") || null, rif_bonifico: f.get("rif_bonifico") || null }));
}

// ----------------------------------------------------------- impostazioni
const MODULI = [
  ["mod_festivita", "Festività retribuite automatiche", "Paga ogni festività nazionale e il patrono (1/6 dell'orario settimanale), anche se non cade nel giorno di lavoro."],
  ["mod_inps", "Contributi INPS", "Calcola la trattenuta a carico della lavoratrice e il bollettino trimestrale."],
  ["mod_tredicesima", "Tredicesima", "Matura ogni mese e si paga a dicembre."],
  ["mod_tfr", "TFR", "Accantonamento annuo, rivalutazione, anticipi."],
  ["mod_malattia", "Malattia", "Giorni a carico del datore: 50% i primi 3, poi 100%, con tetto annuo per anzianità."],
  ["mod_permessi", "Permessi retribuiti", "Monte ore annuo di permessi pagati."],
  ["mod_multi", "Più lavoratori", "Gestisci più colf/badanti con un selettore in alto."],
  ["mod_report", "Report", "Scheda Report: debiti, versamenti, estratto conto, presenze, contributi e dichiarazione annuale su un periodo a scelta, in Excel, CSV o PDF."],
  ["mod_sensori", "Sensori in Home Assistant", "Crea sensori come ferie residue, arretrati, TFR, prossimo INPS."],
  ["mod_notifiche", "Notifiche", "Promemoria per stipendio, tredicesima, contributi e ferie."],
];
const REGOLE = [
  ["tredicesima_in_dicembre", "Tredicesima nel cedolino di dicembre", "Se spento, aggiungila a mano come voce."],
  ["festa_4_ottobre", "San Francesco (4 ottobre) festivo dal 2026", "Legge 151/2025."],
  ["domenica_maggiorata", "Ore lavorate di domenica come festive", "Applica la maggiorazione anche alla domenica."],
  ["inps_ore_settimane", "Ore contributi come l'INPS (settimane da domenica a sabato)", "Ogni settimana conta l'orario del contratto (ferie e festività comprese), nel mese del suo sabato: è il conteggio degli avvisi pagoPA. Si tolgono le ore non retribuite e si aggiungono quelle pagate oltre l'orario. La trattenuta in busta segue le stesse ore. Se spento contano le ore effettivamente pagate, festività da 1/6 comprese."],
  ["tfr_anticipo_su_maturato", "Anticipo TFR: 70% del maturato meno gli anticipi già dati", "Calcolo più prudente per un secondo anticipo. Se spento: 70% del fondo che spetterebbe oggi alla cessazione (art. 2120 c.c.)."],
  ["precompila_calendario", "Calendario già compilato con l'orario contrattuale", "I giorni previsti dal contratto (es. il giovedì) risultano lavorati in automatico, fino alla fine del mese corrente. Tocca un giorno per modificarlo o svuotarlo: resterà come lo lasci."],
  ["usa_eccedenze", "Un pagamento in eccesso salda i debiti più vecchi", "Quello che paghi in più rispetto alle voci scelte copre prima le altre voci del mese, poi le voci aperte dei mesi precedenti. Se spento resta come credito."],
  ["permessi_riproporziona", "Permessi riproporzionati sotto le 30 ore settimanali", "CCNL: le ore annue di permesso retribuito si riducono in proporzione all'orario (es. 5 ore a settimana: 12 × 5/30 = 2 ore l'anno). Se spento valgono le ore piene."],
  ["sospendi_maturazione_non_retribuito", "Le assenze non retribuite sospendono la maturazione", "Un mese con almeno metà orario non retribuito non matura ferie, tredicesima e festività."],
];
const NOTIF = [["notif_stipendio", "Stipendio da pagare"], ["notif_tredicesima", "Tredicesima (dal 10 dicembre)"], ["notif_inps", "Scadenza contributi"], ["notif_ferie", "Ferie da smaltire (novembre)"], ["notif_dichiarazione", "Dichiarazione compensi da consegnare (con il report attivo)"]];

async function vImpostazioni() {
  const s = S.set;
  const sw = ([k, t, d]) => `<label class="sw"><input type="checkbox" data-k="${k}" ${s[k] ? "checked" : ""} onchange="salvaSet({${k}:this.checked})"><span><b>${t}</b>${d ? `<div class="d">${d}</div>` : ""}</span></label>`;
  const inp = (k, t, type = "text", extra = "") => `<label class="f">${t}<input type="${type}" ${extra} value="${esc(s[k])}" onchange="salvaSet({${k}:${type === "number" ? "+this.value" : "this.value"}})"></label>`;
  let h = `<div class="card"><h3>Datore di lavoro</h3><div class="form">${inp("datore_nome", "Nome e cognome")}${inp("datore_indirizzo", "Indirizzo")}${inp("datore_cf", "Codice fiscale")}</div></div>`;
  h += `<div class="card"><h3>Funzioni</h3>${MODULI.map(sw).join("")}</div>`;
  h += `<div class="card"><h3>Regole di calcolo</h3>${REGOLE.map(sw).join("")}<div class="form" style="margin-top:10px">
    ${inp("maggiorazione_festiva_pct", "Maggiorazione ore festive (%)", "number")}${inp("ferie_giorni_annui", "Giorni di ferie annui (CCNL)", "number")}
    ${inp("permessi_ore_annue", "Ore permessi retribuiti/anno", "number", 'step="0.5"')}${inp("malattia_pct_primi3", "Malattia: % primi 3 giorni", "number")}
    ${inp("giorno_pagamento", "Stipendio entro il giorno", "number", 'min="1" max="28"')}</div>
    <p class="small muted">Malattia pagata per anno: ${s.malattia_giorni.map(([m, g]) => m ? `fino a ${m} mesi di anzianità ${g} giorni` : `oltre ${g} giorni`).join(", ")}.</p></div>`;
  if (s.mod_report) h += `<div class="card"><h3>Report disponibili</h3>${Object.entries(REPORT).map(([k, [t, d]]) => sw([`report_${k}`, t, d])).join("")}
    <div class="form" style="margin-top:10px">${inp("limite_deduzione_inps", "Limite deduzione contributi 730 (€)", "number", 'step="0.01"')}
    ${inp("dichiarazione_promemoria", "Promemoria dichiarazione compensi (MM-GG)", "text", 'placeholder="03-16" pattern="\\d{2}-\\d{2}"')}</div></div>`;
  if (s.mod_notifiche) {
    h += `<div class="card"><h3>Notifiche</h3>${NOTIF.map(([k, t]) => sw([k, t])).join("")}<div class="form" style="margin-top:10px">
      ${inp("notify_service", "Servizio notifiche (es. notify.mobile_app_iphone)", "text", 'placeholder="vuoto = notifica in HA"')}
      ${inp("notifica_ora", "Ora del controllo giornaliero", "number", 'min="0" max="23"')}${inp("inps_giorni_preavviso", "Preavviso contributi (giorni)", "number")}</div>
      <div class="row" style="margin-top:10px"><button class="b" onclick="post('notifica-test',{}).then(()=>toast('Notifica inviata'))">Invia notifica di prova</button>
      ${S.meta.ha ? "" : `<span class="small muted">Home Assistant non collegato (modalità sviluppo)</span>`}</div></div>`;
  }
  if (s.mod_inps) {
    const anni = Object.keys(s.inps_tabelle).sort();
    h += `<div class="card"><h3>Tabelle contributi INPS (tempo indeterminato, con CUAF)</h3>`;
    for (const a of anni) {
      const t = s.inps_tabelle[a];
      h += `<h3>${a} <span class="small muted">${esc(t.nota || "")}</span></h3><table><tr><th>Retribuzione oraria effettiva fino a</th><th class="n">Contributo totale €/h</th><th class="n">di cui lavoratrice €/h</th></tr>`;
      t.fasce.forEach((f, i) => { h += `<tr><td>${f[0] == null ? "oltre" : `<input type="number" step="0.01" value="${f[0]}" onchange="setFascia('${a}',${i},0,this.value)">`}</td><td class="n"><input type="number" step="0.01" value="${f[1]}" onchange="setFascia('${a}',${i},1,this.value)"></td><td class="n"><input type="number" step="0.01" value="${f[2]}" onchange="setFascia('${a}',${i},2,this.value)"></td></tr>`; });
      h += `<tr><td>Oltre 24 ore settimanali</td><td class="n"><input type="number" step="0.01" value="${t.oltre24[0]}" onchange="setFascia('${a}','o',0,this.value)"></td><td class="n"><input type="number" step="0.01" value="${t.oltre24[1]}" onchange="setFascia('${a}','o',1,this.value)"></td></tr></table>`;
    }
    h += `<div class="row" style="margin-top:10px"><button class="b" onclick="nuovoAnnoInps()">Aggiungi anno (copia l'ultimo)</button></div>
      <p class="small muted">La fascia si sceglie sulla paga oraria × 13/12 (comprende la tredicesima). Aggiorna ogni anno dalla circolare INPS di gennaio/febbraio.</p></div>`;
  }
  h += `<div class="card"><h3>Cassa Colf</h3>${sw(["mod_cassa_colf", "Versiamo la Cassa Colf", "Contributo di assistenza contrattuale (codice F2), pagato insieme all'INPS sullo stesso avviso pagoPA. Se spento non si conta nei contributi e non si trattiene in busta."])}`;
  if (s.mod_cassa_colf) h += `<div class="form" style="margin-top:10px"><label class="f">Totale €/h<input type="number" step="0.01" value="${s.cassa_colf.totale}" onchange="S.set.cassa_colf.totale=+this.value;salvaSet({cassa_colf:S.set.cassa_colf})"></label><label class="f">di cui lavoratrice €/h<input type="number" step="0.01" value="${s.cassa_colf.lavoratore}" onchange="S.set.cassa_colf.lavoratore=+this.value;salvaSet({cassa_colf:S.set.cassa_colf})"></label></div>`;
  h += `</div>`;
  if (s.mod_tfr) {
    const y0 = 2025, y1 = new Date(S.meta.oggi).getFullYear();
    h += `<div class="card"><h3>Inflazione ISTAT per la rivalutazione del TFR (%)</h3><div class="row">`;
    for (let y = y0; y <= y1; y++) h += `<label class="f">${y}<input type="number" step="0.01" style="width:90px" value="${s.istat_tfr[y] ?? ""}" onchange="setIstat(${y},this.value)"></label>`;
    h += `</div><p class="small muted">Variazione indice FOI dicembre su dicembre (pubblicata dall'ISTAT a gennaio). Vuoto = solo 1,5% fisso.</p></div>`;
  }
  const ha_firma = S.meta.firma;
  h += `<div class="card"><h3>Firma del datore di lavoro</h3>
    ${ha_firma ? `<div class="firma-prev"><img src="api/firma?t=${Date.now()}" alt="Firma"></div>` : `<p class="small muted">Nessuna firma caricata.</p>`}
    <div class="row" style="margin-top:8px"><label class="b">⬆ ${ha_firma ? "Sostituisci" : "Carica"} firma (PNG o JPG)<input type="file" accept="image/png,image/jpeg" hidden onchange="caricaFirma(this.files[0])"></label>
    ${ha_firma ? `<button class="b del" onclick="eliminaFirma()">Rimuovi</button>` : ""}</div>
    ${sw(["pdf_cedolino_scelta", "PDF del cedolino: scegli le voci", "Al download chiede quali voci includere, per esempio la tredicesima in un PDF separato dallo stipendio. Se spento scarica sempre il cedolino completo."])}
    ${sw(["firma_automatica", "Apponi la firma in automatico", "Nei PDF scaricati: cedolino (firma datore), riepilogo annuale e dichiarazione dei compensi. La firma della lavoratrice resta da apporre a mano."])}
    <p class="small muted">Meglio un'immagine su sfondo bianco o trasparente, ritagliata attorno alla firma. Massimo 1,5 MB.</p></div>`;
  h += `<div class="card"><h3>Backup</h3><div class="row"><button class="b" onclick="scarica('backup')">⬇ Scarica backup (JSON)</button>
    <label class="b">⬆ Ripristina da file<input type="file" accept=".json" hidden onchange="ripristina(this.files[0])"></label></div>
    <p class="small muted">Il ripristino sostituisce tutti i dati attuali. Anche i backup di Home Assistant includono i dati dell'add-on.</p></div>`;
  return h;
}
async function caricaFirma(file) {
  if (!file) return;
  if (!/^image\/(png|jpeg)$/.test(file.type)) return toast("Serve un'immagine PNG o JPG");
  const b64 = await new Promise((ok, ko) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = ko; r.readAsDataURL(file); });
  await put("firma", { b64 });
  S.meta.firma = true; toast("Firma salvata"); render();
}
async function eliminaFirma() {
  if (!confirm("Rimuovere la firma? I PDF usciranno con lo spazio per firmare a mano.")) return;
  await del("firma"); S.meta.firma = false; render();
}
async function salvaSet(d) { S.set = await put("impostazioni", d); toast("Impostazione salvata"); await ricarica(); if (Object.keys(d).some((k) => k.startsWith("mod_"))) render(); }
function setFascia(a, i, j, v) { const t = S.set.inps_tabelle[a]; if (i === "o") t.oltre24[j] = +v; else t.fasce[i][j] = +v; salvaSet({ inps_tabelle: S.set.inps_tabelle }); }
function setIstat(y, v) { if (v === "") delete S.set.istat_tfr[y]; else S.set.istat_tfr[y] = +v; salvaSet({ istat_tfr: S.set.istat_tfr }); }
async function nuovoAnnoInps() {
  const t = S.set.inps_tabelle, anni = Object.keys(t).sort(), ult = anni[anni.length - 1];
  const nuovo = String(+ult + 1); t[nuovo] = JSON.parse(JSON.stringify(t[ult])); t[nuovo].nota = "copiata dal " + ult + ": aggiornare";
  await salvaSet({ inps_tabelle: t }); render();
}
async function ripristina(file) {
  if (!file || !confirm("Sostituire TUTTI i dati con quelli del file?")) return;
  const fd = new FormData(); fd.append("file", file);
  const r = await api("ripristina", { method: "POST", body: fd });
  toast(`Ripristinato (${r.lavoratori} lavoratori)`); S.lid = null; await ricarica(); S.tab = "panoramica"; render();
}

// ----------------------------------------------------------------- report
const REPORT = {
  debiti: ["Debiti", "Voci ancora da pagare alla lavoratrice e contributi INPS da versare.", [["dettaglio", "Per voce"], ["mese", "Per mese"], ["categoria", "Per tipo di voce"]]],
  versamenti: ["Versamenti", "Pagamenti e bonifici registrati, con le voci che hanno saldato.", [["dettaglio", "Ogni versamento"], ["mese", "Per mese"], ["categoria", "Per tipo"]]],
  estratto: ["Estratto conto", "Cedolini maturati e pagamenti in ordine di data, con il saldo progressivo.", [["dettaglio", "Movimenti"], ["mese", "Per mese"]]],
  presenze: ["Presenze", "Ore lavorate, ferie, permessi, malattia e assenze.", [["mese", "Per mese"], ["dettaglio", "Per giorno"]]],
  contributi: ["Contributi INPS versati", "Contributi pagati nell'anno, con la quota deducibile per il 730.", [["anno", "Per anno di pagamento"], ["dettaglio", "Ogni versamento"]]],
  dichiarazione: ["Dichiarazione annuale dei compensi", "Riepilogo annuo da consegnare alla lavoratrice per la sua dichiarazione dei redditi.", [["anno", "Per anno"]]],
  tfr: ["TFR", "Fondo maturato anno per anno, anticipi già dati e quanto si può ancora anticipare.", [["anno", "Per anno"]]],
  tredicesima: ["Tredicesima", "Tredicesima maturata, pagata e da pagare, con i ratei mese per mese.", [["anno", "Per anno"], ["mese", "Per mese"]]],
};
function fmtCella(v, f) {
  if (v === null || v === undefined || v === "") return "";
  if (f === "eur") return eur(v);
  if (f === "num") return num(v);
  if (f === "data") return dt(v);
  return esc(v);
}
function periodoRapido(k) {
  const o = new Date(S.meta.oggi + "T12:00"), y = o.getFullYear(), iso = (d) => d.toISOString().slice(0, 10);
  const R = S.rep, w = S.lavoratori.find((x) => x.id === S.lid);
  if (k === "mese") { R.dal = `${S.meta.oggi.slice(0, 7)}-01`; R.al = S.meta.oggi; }
  if (k === "anno") { R.dal = `${y}-01-01`; R.al = `${y}-12-31`; }
  if (k === "annoprec") { R.dal = `${y - 1}-01-01`; R.al = `${y - 1}-12-31`; }
  if (k === "12m") { const d = new Date(o); d.setFullYear(y - 1); d.setDate(d.getDate() + 1); R.dal = iso(d); R.al = S.meta.oggi; }
  if (k === "tutto") { R.dal = w?.data_assunzione || `${y}-01-01`; R.al = S.meta.oggi; }
  render();
}
function repQuery(fmt) {
  const R = S.rep;
  return L(`report/${R.tipo}?dal=${R.dal}&al=${R.al}&raggruppa=${R.raggruppa}${fmt ? `&formato=${fmt}` : ""}`);
}
async function vReport() {
  const attivi = Object.keys(REPORT).filter((k) => S.set[`report_${k}`]);
  if (!attivi.length) return `<div class="avviso">Nessun report attivo: abilitali in Impostazioni → Report.</div>`;
  if (!S.rep) { const w = S.lavoratori.find((x) => x.id === S.lid); S.rep = { tipo: attivi[0], dal: w?.data_assunzione || `${S.anno}-01-01`, al: S.meta.oggi, raggruppa: REPORT[attivi[0]][2][0][0] }; }
  const R = S.rep;
  if (!attivi.includes(R.tipo)) R.tipo = attivi[0];
  const gruppi = REPORT[R.tipo][2];
  if (!gruppi.some(([k]) => k === R.raggruppa)) R.raggruppa = gruppi[0][0];
  let h = `<div class="card"><div class="form">
    <label class="f">Report<select onchange="S.rep.tipo=this.value;render()">${attivi.map((k) => `<option value="${k}" ${k === R.tipo ? "selected" : ""}>${REPORT[k][0]}</option>`).join("")}</select></label>
    <label class="f">Dal<input type="date" value="${R.dal}" onchange="S.rep.dal=this.value;render()"></label>
    <label class="f">Al<input type="date" value="${R.al}" onchange="S.rep.al=this.value;render()"></label>
    ${gruppi.length > 1 ? `<label class="f">Mostra<select onchange="S.rep.raggruppa=this.value;render()">${gruppi.map(([k, t]) => `<option value="${k}" ${k === R.raggruppa ? "selected" : ""}>${t}</option>`).join("")}</select></label>` : ""}
    </div><div class="row" style="margin-top:10px">
    ${[["mese", "Mese corrente"], ["anno", "Quest'anno"], ["annoprec", "Anno scorso"], ["12m", "Ultimi 12 mesi"], ["tutto", "Dall'assunzione"]].map(([k, t]) => `<button class="b sm" onclick="periodoRapido('${k}')">${t}</button>`).join("")}
    </div><p class="small muted" style="margin:6px 0 0">${REPORT[R.tipo][1]}</p>
    <div class="row" style="margin:10px 0 0"><span class="sp"></span>
    <button class="b" onclick="scarica(repQuery('xlsx'))">⬇ Excel</button><button class="b" onclick="scarica(repQuery('csv'))">⬇ CSV</button><button class="b" onclick="scarica(repQuery('pdf'))">⬇ PDF</button></div></div>`;
  const rep = await get(repQuery());
  h += `<h2>${esc(rep.titolo)} <span class="small muted">${esc(rep.periodo)}</span></h2>`;
  if (rep.sintesi.length) h += `<div class="grid">${rep.sintesi.map(([l, v, f]) => kpi(l, fmtCella(v, f) || (f === "eur" ? eur(0) : "0"))).join("")}</div>`;
  for (const t of rep.tabelle) {
    const dx = (f) => ["eur", "num", "int"].includes(f) ? ' class="n"' : "";
    h += `<div class="card"><h3>${esc(t.titolo)}</h3>`;
    if (!t.righe.length) { h += `<p class="muted">Nessun dato nel periodo.</p></div>`; continue; }
    h += `<div class="tscroll"><table><tr>${t.colonne.map(([, e, f]) => `<th${dx(f)}>${esc(e)}</th>`).join("")}</tr>`;
    h += t.righe.map((x) => `<tr>${t.colonne.map(([k, , f]) => `<td${dx(f)}>${fmtCella(x[k], f)}</td>`).join("")}</tr>`).join("");
    if (t.totali) h += `<tr class="tot">${t.colonne.map(([k, , f], i) => `<td${dx(f)}${i === 0 ? "" : ` data-label="${esc(t.colonne[i][1])}"`}>${i === 0 ? "Totale" : k in t.totali ? fmtCella(t.totali[k], f) : ""}</td>`).join("")}</tr>`;
    h += `</table></div></div>`;
  }
  if (rep.note.length) h += rep.note.map((n) => `<p class="small muted">${esc(n)}</p>`).join("");
  return h;
}

const VISTE = { panoramica: vPanoramica, calendario: vCalendario, cedolino: vCedolino, anno: vAnno, report: vReport, lavoratore: vLavoratore, impostazioni: vImpostazioni };
init();
