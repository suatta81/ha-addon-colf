"""Report su un intervallo di date: debiti, versamenti, estratto conto, presenze, contributi INPS, dichiarazione.

Ogni report restituisce la stessa struttura, usata sia dall'interfaccia sia dagli export (Excel, CSV, PDF):

    {"tipo", "titolo", "periodo", "sintesi": [[etichetta, valore, formato]], "tabelle": [tabella], "note": [str]}
    tabella = {"titolo", "colonne": [[chiave, etichetta, formato]], "righe": [dict], "totali": dict | None}

formato: "txt", "data", "eur", "num" (2 decimali), "int".
"""
from collections import defaultdict
from datetime import date, timedelta

from engine import GIORNI, MESI, d, r2

TIPI_REPORT = {
    "debiti": "Debiti",
    "versamenti": "Versamenti",
    "estratto": "Estratto conto",
    "presenze": "Presenze",
    "contributi": "Contributi INPS versati",
    "dichiarazione": "Dichiarazione annuale dei compensi",
    "tfr": "TFR",
    "tredicesima": "Tredicesima",
}

CATEGORIE = {"ORD": "Ore lavorate", "FL": "Ore lavorate in festività", "MF": "Maggiorazioni festive",
             "FER": "Ferie", "FES": "Festività", "PER": "Permessi", "MAL": "Malattia", "13A": "Tredicesima",
             "RET": "Rettifiche"}


def _it(g: date) -> str:
    return f"{g:%d/%m/%Y}"


def _mese_tit(rif: str) -> str:
    a, m = (int(x) for x in rif.split("-"))
    return f"{MESI[m]} {a}"


def _mesi_periodo(calc, dal: date, al: date):
    """Mesi di servizio che si sovrappongono all'intervallo."""
    return [(a, m) for a, m in calc.mesi_servizio(max(al, dal))
            if (a, m) >= (dal.year, dal.month) and (a, m) <= (al.year, al.month)]


def _tot(righe, chiavi):
    return {k: r2(sum(x.get(k) or 0 for x in righe)) for k in chiavi}


def _tabella(titolo, colonne, righe, totali=True):
    tot = None
    if totali and righe:
        tot = _tot(righe, [k for k, _, f in colonne if f in ("eur", "num", "int")])
    return {"titolo": titolo, "colonne": colonne, "righe": righe, "totali": tot}


def _categoria(calc, chiave: str, descr: str) -> str:
    cod = chiave.split("|")[0]
    if cod == "EXT":
        return descr
    return CATEGORIE.get(cod, descr)


def _base(tipo, dal, al):
    return {"tipo": tipo, "titolo": TIPI_REPORT[tipo], "dal": dal.isoformat(), "al": al.isoformat(),
            "periodo": f"dal {_it(dal)} al {_it(al)}", "sintesi": [], "tabelle": [], "note": []}


# ------------------------------------------------------------------ debiti
def debiti(calc, dal: date, al: date, raggruppa="dettaglio") -> dict:
    rep = _base("debiti", dal, al)
    alloc = calc.allocazione()
    oggi = calc.oggi
    righe = []
    for a, m in _mesi_periodo(calc, dal, al):
        rif = f"{a}-{m:02d}"
        M = alloc["mesi"].get(rif)
        if not M:
            continue
        scad = calc._scadenza_stipendio(a, m)
        for v in M["voci"]:
            if v["residuo"] < 0.01:
                continue
            righe.append({"mese": MESI[m] + f" {a}", "rif": rif, "voce": v["descrizione"],
                          "categoria": _categoria(calc, v["chiave"], v["descrizione"]),
                          "dovuto": v["netto"], "pagato": v["pagato"], "residuo": v["residuo"],
                          "stato": "parziale" if v["stato"] == "parziale" else "da pagare",
                          "scadenza": scad.isoformat(), "ritardo": max(0, (oggi - scad).days),
                          "scaduto": scad < oggi})
    scaduto = r2(sum(x["residuo"] for x in righe if x["scaduto"]))
    totale = r2(sum(x["residuo"] for x in righe))
    crediti = r2(sum(alloc["mesi"][f"{a}-{m:02d}"]["credito"] for a, m in _mesi_periodo(calc, dal, al)
                     if f"{a}-{m:02d}" in alloc["mesi"]))
    rep["sintesi"] = [["Da pagare alla lavoratrice", totale, "eur"], ["di cui già scaduto", scaduto, "eur"],
                      ["Voci aperte", len(righe), "int"]]
    if crediti:
        rep["sintesi"].append(["Pagato in più (credito)", crediti, "eur"])
    if raggruppa == "mese":
        per = defaultdict(list)
        for x in righe:
            per[x["rif"]].append(x)
        out = [{"mese": v[0]["mese"], "voci": len(v), "dovuto": r2(sum(y["dovuto"] for y in v)),
                "pagato": r2(sum(y["pagato"] for y in v)), "residuo": r2(sum(y["residuo"] for y in v)),
                "scadenza": v[0]["scadenza"], "ritardo": v[0]["ritardo"]} for _, v in sorted(per.items())]
        rep["tabelle"].append(_tabella("Debiti per mese", [
            ["mese", "Mese", "txt"], ["voci", "Voci aperte", "int"], ["dovuto", "Dovuto", "eur"],
            ["pagato", "Pagato", "eur"], ["residuo", "Da pagare", "eur"], ["scadenza", "Scadenza", "data"],
            ["ritardo", "Giorni di ritardo", "int"]], out))
    elif raggruppa == "categoria":
        per = defaultdict(list)
        for x in righe:
            per[x["categoria"]].append(x)
        out = [{"categoria": k, "voci": len(v), "dovuto": r2(sum(y["dovuto"] for y in v)),
                "pagato": r2(sum(y["pagato"] for y in v)), "residuo": r2(sum(y["residuo"] for y in v)),
                "dal_mese": min(v, key=lambda y: y["rif"])["mese"]} for k, v in sorted(per.items())]
        rep["tabelle"].append(_tabella("Debiti per tipo di voce", [
            ["categoria", "Voce", "txt"], ["voci", "Quante", "int"], ["dovuto", "Dovuto", "eur"],
            ["pagato", "Pagato", "eur"], ["residuo", "Da pagare", "eur"], ["dal_mese", "La più vecchia", "txt"]], out))
    else:
        rep["tabelle"].append(_tabella("Voci da pagare", [
            ["mese", "Mese", "txt"], ["voce", "Voce", "txt"], ["dovuto", "Dovuto", "eur"], ["pagato", "Pagato", "eur"],
            ["residuo", "Da pagare", "eur"], ["stato", "Stato", "txt"], ["scadenza", "Scadenza", "data"],
            ["ritardo", "Giorni di ritardo", "int"]], righe))
    # contributi INPS ancora da versare
    if calc.s["mod_inps"] or calc.s["mod_cassa_colf"]:
        inps = []
        for anno in range(dal.year, al.year + 1):
            for q in calc.inps_trimestri(anno):
                fine_q = date(anno, 3 * q["trimestre"], 1)
                if not q["mesi"] or fine_q < dal.replace(day=1) - timedelta(days=62) or date(anno, 3 * q["trimestre"] - 2, 1) > al:
                    continue
                if q["chiuso"] and q["totale"] - q["pagato"] >= 0.01:
                    inps.append({"trimestre": q["riferimento"].replace("-Q", " – trimestre "), "totale": q["totale"],
                                 "pagato": q["pagato"], "residuo": r2(q["totale"] - q["pagato"]),
                                 "scadenza": q["scadenza"], "ritardo": max(0, (oggi - d(q["scadenza"])).days)})
        if inps:
            rep["tabelle"].append(_tabella("Contributi INPS da versare (bollettini)", [
                ["trimestre", "Trimestre", "txt"], ["totale", "Contributi", "eur"], ["pagato", "Versato", "eur"],
                ["residuo", "Da versare", "eur"], ["scadenza", "Scadenza", "data"], ["ritardo", "Giorni di ritardo", "int"]],
                inps))
            rep["sintesi"].append(["Contributi INPS da versare", r2(sum(x["residuo"] for x in inps)), "eur"])
    rep["note"].append("Il pagato tiene conto di tutti i pagamenti registrati fino a oggi, anche successivi al periodo.")
    if any(not x["scaduto"] for x in righe):
        rep["note"].append("Le voci del mese in corso non sono ancora scadute.")
    return rep


# --------------------------------------------------------------- versamenti
def _voci_saldate(calc):
    """id pagamento -> elenco delle voci che ha saldato."""
    out = defaultdict(list)
    for rif, M in calc.allocazione()["mesi"].items():
        for v in M["voci"]:
            for f in v["fonti"]:
                if f.get("tipo") == "pagamento":
                    out[f["id"]].append(f"{v['descrizione']} ({_mese_tit(rif)}) {f['importo']:.2f}".replace(".", ","))
    return out


def versamenti(calc, dal: date, al: date, raggruppa="dettaglio") -> dict:
    rep = _base("versamenti", dal, al)
    saldate = _voci_saldate(calc)
    righe = []
    senza_data = 0
    for p in calc.pagamenti:
        if not p.get("data"):
            senza_data += 1
            continue
        g = d(p["data"])
        if not dal <= g <= al:
            continue
        inps = p["tipo"] == "inps"
        rif = p.get("riferimento") or ""
        comp = rif.replace("-Q", " – trim. ") if inps else (_mese_tit(rif) if rif and "-" in rif else rif)
        righe.append({"data": p["data"], "tipo": "Contributi INPS" if inps else "Stipendio", "competenza": comp,
                      "rif_bonifico": p.get("rif_bonifico") or "",
                      "voci": "; ".join(saldate.get(p["id"], [])) if not inps else "",
                      "importo": r2(p["importo"] or 0), "nota": p.get("nota") or ""})
    for r in calc.rettifiche:
        # rettifiche negative con data di pagamento = somme pagate fuori dai cedolini
        if r["tipo"] in ("stipendio", "tredicesima") and r.get("data_pagamento") and (r["valore"] or 0) < 0:
            g = d(r["data_pagamento"])
            if dal <= g <= al:
                righe.append({"data": r["data_pagamento"], "tipo": f"Rettifica {r['tipo']}",
                              "competenza": _mese_tit(r["data"][:7]), "rif_bonifico": r.get("rif_bonifico") or "",
                              "voci": "", "importo": r2(-(r["valore"] or 0)), "nota": r.get("nota") or ""})
    righe.sort(key=lambda x: x["data"])
    stip = r2(sum(x["importo"] for x in righe if x["tipo"] != "Contributi INPS"))
    inps = r2(sum(x["importo"] for x in righe if x["tipo"] == "Contributi INPS"))
    rep["sintesi"] = [["Totale versato", r2(stip + inps), "eur"], ["alla lavoratrice", stip, "eur"],
                      ["all'INPS", inps, "eur"], ["Versamenti", len(righe), "int"]]
    if raggruppa == "mese":
        per = defaultdict(lambda: {"stipendi": 0.0, "inps": 0.0, "n": 0})
        for x in righe:
            k = x["data"][:7]
            per[k]["n"] += 1
            per[k]["inps" if x["tipo"] == "Contributi INPS" else "stipendi"] += x["importo"]
        out = [{"mese": _mese_tit(k), "n": v["n"], "stipendi": r2(v["stipendi"]), "inps": r2(v["inps"]),
                "totale": r2(v["stipendi"] + v["inps"])} for k, v in sorted(per.items())]
        rep["tabelle"].append(_tabella("Versamenti per mese di pagamento", [
            ["mese", "Mese", "txt"], ["n", "Versamenti", "int"], ["stipendi", "Alla lavoratrice", "eur"],
            ["inps", "All'INPS", "eur"], ["totale", "Totale", "eur"]], out))
    elif raggruppa == "categoria":
        per = defaultdict(lambda: [0, 0.0])
        for x in righe:
            per[x["tipo"]][0] += 1
            per[x["tipo"]][1] += x["importo"]
        out = [{"tipo": k, "n": v[0], "importo": r2(v[1])} for k, v in sorted(per.items())]
        rep["tabelle"].append(_tabella("Versamenti per tipo", [
            ["tipo", "Tipo", "txt"], ["n", "Versamenti", "int"], ["importo", "Importo", "eur"]], out))
    else:
        rep["tabelle"].append(_tabella("Versamenti", [
            ["data", "Data", "data"], ["tipo", "Tipo", "txt"], ["competenza", "Competenza", "txt"],
            ["rif_bonifico", "Riferimento", "txt"], ["voci", "Voci saldate", "txt"], ["importo", "Importo", "eur"],
            ["nota", "Nota", "txt"]], righe))
    if senza_data:
        rep["note"].append(f"{senza_data} pagamenti senza data non sono inclusi.")
    return rep


# ----------------------------------------------------------- estratto conto
def estratto(calc, dal: date, al: date, raggruppa="dettaglio") -> dict:
    """Movimenti in ordine di data: ogni cedolino è un addebito alla sua scadenza, ogni pagamento un accredito."""
    rep = _base("estratto", dal, al)
    mov = []
    for a, m in calc.mesi_servizio(max(al, calc.oggi)):
        c = calc._cedolino_base(a, m)
        scad = calc._scadenza_stipendio(a, m)
        mov.append({"data": scad.isoformat(), "descrizione": f"Cedolino {c['titolo']}", "dovuto": c["netto"],
                    "pagato": 0.0, "rif_bonifico": ""})
    for p in calc.pagamenti:
        if p["tipo"] == "stipendio" and p.get("data"):
            rif = p.get("riferimento") or ""
            mov.append({"data": p["data"], "descrizione": "Pagamento" + (f" {_mese_tit(rif)}" if "-" in rif else ""),
                        "dovuto": 0.0, "pagato": r2(p["importo"] or 0), "rif_bonifico": p.get("rif_bonifico") or ""})
    mov.sort(key=lambda x: (x["data"], x["pagato"] > 0))
    iniziale = r2(sum(x["dovuto"] - x["pagato"] for x in mov if d(x["data"]) < dal))
    saldo = iniziale
    righe = []
    for x in mov:
        g = d(x["data"])
        if dal <= g <= al:
            saldo = r2(saldo + x["dovuto"] - x["pagato"])
            righe.append(dict(x, saldo=saldo))
    rep["sintesi"] = [["Saldo iniziale", iniziale, "eur"],
                      ["Maturato nel periodo", r2(sum(x["dovuto"] for x in righe)), "eur"],
                      ["Pagato nel periodo", r2(sum(x["pagato"] for x in righe)), "eur"],
                      ["Saldo finale (da pagare)", saldo, "eur"]]
    if raggruppa == "mese":
        per = defaultdict(lambda: {"dovuto": 0.0, "pagato": 0.0, "saldo": 0.0})
        for x in righe:
            k = x["data"][:7]
            per[k]["dovuto"] += x["dovuto"]
            per[k]["pagato"] += x["pagato"]
            per[k]["saldo"] = x["saldo"]
        out = [{"mese": _mese_tit(k), "dovuto": r2(v["dovuto"]), "pagato": r2(v["pagato"]), "saldo": v["saldo"]}
               for k, v in sorted(per.items())]
        tab = _tabella("Estratto conto per mese", [["mese", "Mese", "txt"], ["dovuto", "Addebiti", "eur"],
                                                   ["pagato", "Pagamenti", "eur"], ["saldo", "Saldo", "eur"]], out)
    else:
        tab = _tabella("Movimenti", [["data", "Data", "data"], ["descrizione", "Descrizione", "txt"],
                                     ["rif_bonifico", "Riferimento", "txt"], ["dovuto", "Addebito", "eur"],
                                     ["pagato", "Pagamento", "eur"], ["saldo", "Saldo", "eur"]], righe)
    if tab["totali"]:
        tab["totali"]["saldo"] = saldo
    rep["tabelle"].append(tab)
    rep["note"].append("Ogni cedolino (netto, con tredicesima ed extra) è addebitato alla scadenza dello stipendio; "
                       "saldo positivo = da pagare alla lavoratrice, negativo = pagato in più.")
    return rep


# ------------------------------------------------------------------ presenze
def presenze(calc, dal: date, al: date, raggruppa="mese") -> dict:
    rep = _base("presenze", dal, al)
    giorni = []
    g = max(dal, calc.assunzione)
    fine = min(al, calc.cessazione) if calc.cessazione else al
    while g <= fine:
        v = calc.voci.get(g, {})
        fest = calc.nome_festivita(g)
        if v or fest:
            lav = v.get("lavoro", 0)
            giorni.append({"data": g.isoformat(), "giorno": GIORNI[g.weekday()],
                           "lavoro": lav if not calc.giorno_festivo(g) else 0,
                           "lavoro_festivo": lav if calc.giorno_festivo(g) else 0,
                           "ferie": v.get("ferie", 0), "permesso": v.get("permesso", 0),
                           "malattia": v.get("malattia", 0), "non_retribuito": v.get("non_retribuito", 0),
                           "festivita": fest or "", "fest_pagata": 1 if fest and "festivita_esclusa" not in v
                           and calc.s["mod_festivita"] else 0, "nota": calc.note.get(g) or ""})
        g += timedelta(days=1)
    num = ["lavoro", "lavoro_festivo", "ferie", "permesso", "malattia", "non_retribuito"]
    tot = _tot(giorni, num)
    rep["sintesi"] = [["Ore lavorate", r2(tot["lavoro"] + tot["lavoro_festivo"]), "num"],
                      ["Giorni lavorati", sum(1 for x in giorni if x["lavoro"] or x["lavoro_festivo"]), "int"],
                      ["Ore di ferie", tot["ferie"], "num"], ["Ore di malattia", tot["malattia"], "num"],
                      ["Ore non retribuite", tot["non_retribuito"], "num"],
                      ["Festività retribuite", sum(x["fest_pagata"] for x in giorni), "int"]]
    cols = [["lavoro", "Lavoro", "num"], ["lavoro_festivo", "Lavoro festivo", "num"], ["ferie", "Ferie", "num"],
            ["permesso", "Permessi", "num"], ["malattia", "Malattia", "num"], ["non_retribuito", "Non retribuite", "num"]]
    if raggruppa == "dettaglio":
        righe = [x for x in giorni if any(x[k] for k in num) or x["festivita"]]
        rep["tabelle"].append(_tabella("Giorni", [["data", "Data", "data"], ["giorno", "Giorno", "txt"]] + cols +
                                       [["festivita", "Festività", "txt"], ["nota", "Nota", "txt"]], righe))
    else:
        per = defaultdict(list)
        for x in giorni:
            per[x["data"][:7]].append(x)
        out = []
        for k, v in sorted(per.items()):
            r = {"mese": _mese_tit(k), **_tot(v, num)}
            r["giorni"] = sum(1 for x in v if x["lavoro"] or x["lavoro_festivo"])
            r["fest_pagate"] = sum(x["fest_pagata"] for x in v)
            out.append(r)
        rep["tabelle"].append(_tabella("Presenze per mese (ore)", [["mese", "Mese", "txt"], ["giorni", "Giorni lavorati", "int"]]
                                       + cols + [["fest_pagate", "Festività pagate", "int"]], out))
    fe = calc.ferie(min(al, calc.oggi) if al < calc.oggi else None)
    rep["sintesi"].append(["Ferie residue a fine periodo (ore)", fe["residuo"], "num"])
    return rep


# ------------------------------------------------------- contributi (730)
def _quota_pagamento(q, importo):
    """Ripartisce un versamento sul bollettino del trimestre: INPS datore, INPS lavoratrice, Cassa Colf."""
    fr = min(importo / q["totale"], 1.0) if q["totale"] else 0.0
    return {"inps_datore": r2(q["inps_datore"] * fr), "inps_lavoratore": r2(q["inps_lavoratore"] * fr),
            "cassa_colf": r2(q["cassa_colf_totale"] * fr)}


def contributi(calc, dal: date, al: date, raggruppa="anno") -> dict:
    rep = _base("contributi", dal, al)
    limite = float(calc.s.get("limite_deduzione_inps") or 1549.37)
    trimestri = {}
    righe = []
    senza_data = 0
    for p in calc.pagamenti:
        if p["tipo"] != "inps":
            continue
        if not p.get("data"):
            senza_data += 1
            continue
        g = d(p["data"])
        if not dal <= g <= al:
            continue
        rif = p.get("riferimento") or ""
        q = None
        if "-Q" in rif:
            a, n = rif.split("-Q")
            if a not in trimestri:
                trimestri[a] = {x["riferimento"]: x for x in calc.inps_trimestri(int(a))}
            q = trimestri[a].get(rif)
        imp = r2(p["importo"] or 0)
        quota = _quota_pagamento(q, imp) if q else {"inps_datore": 0.0, "inps_lavoratore": 0.0, "cassa_colf": 0.0}
        righe.append({"data": p["data"], "anno_fiscale": g.year, "trimestre": rif.replace("-Q", " – trim. "),
                      "rif_bonifico": p.get("rif_bonifico") or "", "importo": imp, **quota})
    righe.sort(key=lambda x: x["data"])
    per = defaultdict(list)
    for x in righe:
        per[x["anno_fiscale"]].append(x)
    anni = []
    for a, v in sorted(per.items()):
        dat = r2(sum(x["inps_datore"] for x in v))
        anni.append({"anno": str(a), "modello": f"730/{a + 1}", "versamenti": len(v),
                     "importo": r2(sum(x["importo"] for x in v)), "inps_datore": dat,
                     "deducibile": r2(min(dat, limite)), "inps_lavoratore": r2(sum(x["inps_lavoratore"] for x in v)),
                     "cassa_colf": r2(sum(x["cassa_colf"] for x in v)),
                     "trimestri": ", ".join(x["trimestre"] for x in v)})
    rep["sintesi"] = [["Totale versato all'INPS", r2(sum(x["importo"] for x in righe)), "eur"],
                      ["Deducibile nel 730 (rigo E23)", r2(sum(x["deducibile"] for x in anni)), "eur"],
                      ["Quota a carico della lavoratrice", r2(sum(x["inps_lavoratore"] for x in righe)), "eur"],
                      ["Cassa Colf (non deducibile)", r2(sum(x["cassa_colf"] for x in righe)), "eur"]]
    if raggruppa == "dettaglio":
        rep["tabelle"].append(_tabella("Versamenti all'INPS", [
            ["data", "Data", "data"], ["trimestre", "Trimestre", "txt"], ["rif_bonifico", "Riferimento", "txt"],
            ["importo", "Versato", "eur"], ["inps_datore", "INPS datore (deducibile)", "eur"],
            ["inps_lavoratore", "INPS lavoratrice", "eur"], ["cassa_colf", "Cassa Colf", "eur"],
            ["anno_fiscale", "Anno fiscale", "txt"]], righe))
    else:
        rep["tabelle"].append(_tabella("Per anno di pagamento", [
            ["anno", "Anno di pagamento", "txt"], ["modello", "Dichiarazione", "txt"], ["trimestri", "Trimestri pagati", "txt"],
            ["importo", "Versato", "eur"], ["inps_datore", "INPS a carico datore", "eur"],
            ["deducibile", f"Deducibile (max {limite:.2f})".replace(".", ","), "eur"],
            ["inps_lavoratore", "Quota lavoratrice", "eur"], ["cassa_colf", "Cassa Colf", "eur"]], anni))
    rep["note"] += [
        "Criterio di cassa: conta la data del pagamento, non il trimestre (il 4° trimestre pagato a gennaio va "
        "nell'anno nuovo). Deducibile solo la quota INPS a carico del datore, fino a 1.549,37 € l'anno "
        "(art. 10 c. 2 TUIR, rigo E23); la Cassa Colf non è deducibile. Fa fede la ricevuta INPS.",
        "Non spetta se il costo è sostenuto per un familiare fiscalmente a carico. I contributi domestici sono già "
        "nella dichiarazione precompilata: usa questo report per controllarli.",
        "Se la lavoratrice assiste una persona non autosufficiente, valuta con il CAF anche la detrazione del 19% "
        "sulle spese per l'assistenza (codice 15, max 2.100 €, reddito fino a 40.000 €)."]
    if senza_data:
        rep["note"].append(f"{senza_data} versamenti INPS senza data non sono inclusi.")
    if not righe:
        rep["note"].append("Nessun versamento INPS registrato nel periodo: segnali dalla Panoramica o dalla scheda "
                           "Anno con \"Segna versato\".")
    return rep


# ------------------------------------------- dichiarazione annuale compensi
def dichiarazione(calc, dal: date, al: date, raggruppa="anno") -> dict:
    """Attestazione delle somme erogate nell'anno (CCNL lavoro domestico, art. 34 c. 6 del testo 2020)."""
    rep = _base("dichiarazione", dal, al)
    s = calc.s
    cc_lav = s["cassa_colf"]["lavoratore"] if s["mod_cassa_colf"] else 0
    tfr = {x["anno"]: x for x in calc.tfr(date(al.year, 12, 31))["anni"]} if s["mod_tfr"] else {}
    for anno in range(dal.year, al.year + 1):
        mesi = [m for m in range(1, 13) if calc.in_servizio_mese(anno, m)]
        if not mesi:
            continue
        inizio = max(date(anno, 1, 1), calc.assunzione)
        fine = min(date(anno, 12, 31), calc.cessazione) if calc.cessazione else date(anno, 12, 31)
        lordo = tredi = altre = rimborsi = tfr_erog = inps_lav = cassa = netto = ore = 0.0
        for m in mesi:
            c = calc._cedolino_base(anno, m)
            lordo += c["lordo"]
            inps_lav += c["inps_lavoratore"]
            cassa += c["ore_retribuite_inps"] * cc_lav
            ore += c["ore_retribuite_inps"]
            for x in c["non_soggette"]:
                cod = x["codice"]
                if cod in ("13A", "tredicesima"):
                    tredi += x["importo"]
                elif cod == "rimborso":
                    rimborsi += x["importo"]
                elif cod in ("tfr_anticipo", "tfr_saldo"):
                    tfr_erog += x["importo"]
                else:
                    altre += x["importo"]
            netto += c["netto"]
        imponibile = lordo + tredi + altre - inps_lav - cassa
        righe = [
            {"voce": "Periodo di lavoro nell'anno", "dettaglio": f"dal {_it(inizio)} al {_it(fine)}"},
            {"voce": "Giorni del rapporto nell'anno", "dettaglio": str((fine - inizio).days + 1)},
            {"voce": "Ore retribuite", "dettaglio": f"{ore:.2f}".replace(".", ",")},
            {"voce": "Retribuzione lorda (ore, ferie, festività, permessi, malattia)", "importo": r2(lordo)},
            {"voce": "Tredicesima mensilità", "importo": r2(tredi)},
            {"voce": "Altre somme imponibili (rettifiche, altre voci)", "importo": r2(altre)},
            {"voce": "Totale compensi lordi", "importo": r2(lordo + tredi + altre)},
            {"voce": "Contributi INPS a carico della lavoratrice", "importo": r2(-inps_lav)},
            {"voce": "Contributo Cassa Colf a carico della lavoratrice", "importo": r2(-cassa)},
            {"voce": "Imponibile fiscale", "importo": r2(imponibile), "dettaglio": "da riportare nel quadro C (730)"},
        ]
        if rimborsi:
            righe.append({"voce": "Rimborsi spese (non imponibili)", "importo": r2(rimborsi)})
        if s["mod_tfr"]:
            righe.append({"voce": "TFR e anticipi TFR erogati nell'anno", "importo": r2(tfr_erog),
                          "dettaglio": "tassazione separata: quadro RM, sez. XII (modello Redditi PF)"})
            if anno in tfr:
                righe.append({"voce": "TFR maturato nell'anno", "importo": tfr[anno]["quota"]})
        righe.append({"voce": "Netto spettante nell'anno", "importo": r2(netto)})
        rep["tabelle"].append({"titolo": f"Compensi {anno}", "colonne": [
            ["voce", "Voce", "txt"], ["importo", "Importo", "eur"], ["dettaglio", "Note", "txt"]],
            "righe": righe, "totali": None})
        rep["sintesi"].append([f"Imponibile {anno}", r2(imponibile), "eur"])
        # cassa allargata: lo stipendio di dicembre pagato dopo il 12 gennaio cade nell'anno dopo
        if 12 in mesi:
            pag_dic = [p for p in calc.pagamenti if p["tipo"] == "stipendio" and p["riferimento"] == f"{anno}-12"]
            if any(p.get("data") and d(p["data"]) > date(anno + 1, 1, 12) for p in pag_dic):
                rep["note"].append(f"Lo stipendio di dicembre {anno} è stato pagato dopo il 12 gennaio: per il criterio "
                                   f"di cassa andrebbe nell'anno {anno + 1}. Verifica con il CAF.")
    datore = s.get("datore_nome") or "Il datore di lavoro"
    rep["note"] += [
        f"{datore} attesta che le somme sopra indicate sono state corrisposte alla lavoratrice nell'anno, ai sensi "
        "del CCNL lavoro domestico (art. 34 c. 6 del testo 2020). Il datore di lavoro domestico non è sostituto "
        "d'imposta: questa non è una Certificazione Unica e non va inviata all'Agenzia delle Entrate.",
        "Va consegnata almeno 30 giorni prima della scadenza della dichiarazione dei redditi e alla cessazione del "
        "rapporto. Il trattamento della Cassa Colf e del criterio di cassa va confermato con il CAF.",
        "Firma del datore di lavoro ____________________     Firma della lavoratrice per ricevuta ____________________"]
    return rep


# --------------------------------------------------------------------- TFR
def tfr(calc, dal: date, al: date, raggruppa="anno") -> dict:
    """Fondo TFR anno per anno, anticipi dati e anticipo massimo alla data di fine periodo."""
    rep = _base("tfr", dal, al)
    fino = min(al, calc.oggi)
    t = calc.tfr_riepilogo(fino)
    rep["sintesi"] += [[f"TFR maturato al {_it(fino)}", t["maturato"], "eur"],
                       ["Anticipi già dati", t["anticipi_dati"], "eur"],
                       ["Fondo residuo", t["fondo"], "eur"],
                       [f"Anticipo massimo{' dal ' + str(t['anno'] + 1) if t['anticipo_gia_quest_anno'] else ''} "
                        f"({t['base_70']})", t["anticipo_max_70"], "eur"]]
    if t["anticipi_da_pagare"] > 0.004:
        rep["sintesi"].append(["Anticipi registrati ma non ancora pagati", t["anticipi_da_pagare"], "eur"])
    anni = [x for x in t["anni"] if dal.year <= x["anno"] <= al.year]
    righe = [{"anno": str(x["anno"]) + (" (in corso)" if x["parziale"] else ""), "fondo_inizio": x["fondo_inizio"],
              "retribuzione_utile": x["retribuzione_utile"], "quota": x["quota"], "rivalutazione": x["rivalutazione"],
              "coefficiente": x["coefficiente_pct"], "anticipi": x["anticipi"], "rettifiche": x["rettifiche"],
              "fondo_fine": x["fondo_fine"]} for x in anni]
    tab = _tabella("Fondo anno per anno", [
        ["anno", "Anno", "txt"], ["fondo_inizio", "Fondo inizio", "eur"], ["retribuzione_utile", "Retribuzione utile", "eur"],
        ["quota", "Quota (/13,5)", "eur"], ["rivalutazione", "Rivalutazione", "eur"], ["coefficiente", "Coeff. %", "num"],
        ["anticipi", "Anticipi", "eur"], ["rettifiche", "Rettifiche", "eur"], ["fondo_fine", "Fondo fine", "eur"]], righe)
    if tab["totali"]:
        for k in ("fondo_inizio", "fondo_fine", "coefficiente", "retribuzione_utile"):
            tab["totali"].pop(k, None)
    rep["tabelle"].append(tab)
    ant = [a for a in t["anticipi_lista"] if (dal.year, dal.month) <= (a["anno"], a["mese"]) <= (al.year, al.month)]
    rep["tabelle"].append(_tabella("Anticipi e liquidazioni", [
        ["titolo", "Cedolino", "txt"], ["descrizione", "Voce", "txt"], ["importo", "Importo", "eur"],
        ["pagato", "Pagato", "eur"], ["residuo", "Da pagare", "eur"]], ant))
    rep["note"] += [
        "TFR = retribuzione dell'anno (tredicesima compresa) / 13,5, più la rivalutazione del fondo al 31 dicembre "
        "precedente (1,5% + 75% dell'inflazione ISTAT FOI). Gli anticipi si tolgono dal fondo.",
        "CCNL lavoro domestico: l'anticipo si può chiedere non più di una volta l'anno, fino al 70% di quanto maturato."]
    if t["anticipo_gia_quest_anno"]:
        rep["note"].append(f"Nel {t['anno']} è già stato dato un anticipo: il prossimo si può chiedere dal {t['anno'] + 1}.")
    if any(x["istat_mancante"] for x in anni):
        rep["note"].append("Manca l'indice ISTAT di qualche anno (Impostazioni): rivalutazione calcolata solo all'1,5%.")
    return rep


# ------------------------------------------------------------- tredicesima
def tredicesima(calc, dal: date, al: date, raggruppa="anno") -> dict:
    """Tredicesima per anno: maturata, in busta, pagata, da pagare; per mese i ratei."""
    rep = _base("tredicesima", dal, al)
    anni = sorted({a for a, _ in _mesi_periodo(calc, dal, al)})
    riep = [calc.tredicesima_riepilogo(a) for a in anni]
    rep["sintesi"] += [["Tredicesima maturata", r2(sum(x["maturata"] for x in riep)), "eur"],
                       ["Pagata", r2(sum(x["pagata"] for x in riep)), "eur"],
                       ["Da pagare", r2(sum(x["da_pagare"] for x in riep)), "eur"]]
    if raggruppa == "mese":
        righe = [{"mese": m["titolo"], "rateo": m["rateo"], "nota": m["motivo"]}
                 for x in riep for m in x["mesi"] if (dal.year, dal.month) <= (x["anno"], m["mese"]) <= (al.year, al.month)]
        rep["tabelle"].append(_tabella("Ratei mese per mese", [["mese", "Mese", "txt"], ["rateo", "Rateo", "eur"],
                                                               ["nota", "Nota", "txt"]], righe))
    else:
        righe = [{"anno": str(x["anno"]), "totale": x["totale"], "maturata": x["maturata"], "rettifiche": x["rettifiche"],
                  "in_busta": x["in_busta"], "pagata": x["pagata"], "da_pagare": x["da_pagare"]} for x in riep]
        rep["tabelle"].append(_tabella("Per anno", [
            ["anno", "Anno", "txt"], ["totale", "Totale anno", "eur"], ["maturata", "Maturata a oggi", "eur"],
            ["rettifiche", "di cui rettifiche", "eur"], ["in_busta", "In busta", "eur"], ["pagata", "Pagata", "eur"],
            ["da_pagare", "Da pagare", "eur"]], righe))
    pag = [p | {"anno": str(x["anno"])} for x in riep for p in x["pagamenti"]]
    rep["tabelle"].append(_tabella("Tredicesima nei cedolini", [
        ["anno", "Anno", "txt"], ["titolo", "Cedolino", "txt"], ["descrizione", "Voce", "txt"],
        ["importo", "Importo", "eur"], ["pagato", "Pagato", "eur"], ["residuo", "Da pagare", "eur"]], pag))
    rep["note"].append("Rateo mensile = paga oraria × ore settimanali × 52 / 12 / 12, nei mesi con almeno 15 giorni "
                       "di servizio. Si paga a dicembre (o alla cessazione), senza trattenute INPS.")
    return rep


REPORT = {"debiti": debiti, "versamenti": versamenti, "estratto": estratto, "presenze": presenze,
          "contributi": contributi, "dichiarazione": dichiarazione, "tfr": tfr, "tredicesima": tredicesima}


def genera(calc, tipo, dal: date, al: date, raggruppa=None) -> dict:
    if tipo not in REPORT:
        raise KeyError(f"report sconosciuto: {tipo}")
    f = REPORT[tipo]
    rep = f(calc, dal, al, raggruppa) if raggruppa else f(calc, dal, al)
    rep["lavoratore"] = f"{calc.w.get('nome') or ''} {calc.w.get('cognome') or ''}".strip()
    rep["generato"] = calc.oggi.isoformat()
    return rep
