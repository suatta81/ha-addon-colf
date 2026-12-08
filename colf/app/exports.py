"""Export Excel (openpyxl) e PDF (reportlab)."""
import io
import json
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from engine import MESI

EUR = '#,##0.00 "€"'
HEAD = PatternFill("solid", fgColor="D9E1F2")
TOT = PatternFill("solid", fgColor="E2EFDA")
THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def eur(x):
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if x < -0.004 else ''}€ {s}"


def num(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _stato(x):
    st = x.get("stato")
    if st == "pagata":
        return "pagata"
    if st == "parziale":
        return f"resta {eur(x['residuo'])}"
    return "da pagare" if st else ""


def nome_lav(w):
    return f"{w.get('nome') or ''} {w.get('cognome') or ''}".strip()


# ------------------------------------------------------------------ Excel
def _intestazione(ws, calc, titolo):
    s, w = calc.s, calc.w
    ws["A1"] = titolo
    ws["A1"].font = Font(bold=True, size=14)
    ws["A3"], ws["B3"] = "Datore di lavoro", s.get("datore_nome")
    ws["A4"], ws["B4"] = "Lavoratore", nome_lav(w)
    ws["A5"], ws["B5"] = "Codice fiscale", w.get("cf")
    ws["A6"], ws["B6"] = "Livello / ore settimanali", f"{w.get('livello') or ''} / {num(calc.ore_sett)}"
    for r in range(3, 7):
        ws.cell(r, 1).font = Font(bold=True)
    return 8


def _tabella(ws, r, intest, righe, formati=None):
    for i, h in enumerate(intest, 1):
        c = ws.cell(r, i, h)
        c.font, c.fill, c.border = Font(bold=True), HEAD, BOX
        c.alignment = Alignment(wrap_text=True)
    for riga in righe:
        r += 1
        for i, v in enumerate(riga, 1):
            c = ws.cell(r, i, v)
            c.border = BOX
            if formati and formati[i - 1]:
                c.number_format = formati[i - 1]
    return r + 1


def _foglio_cedolino(ws, calc, c):
    r = _intestazione(ws, calc, f"Prospetto paga – {c['titolo']}")
    r = _tabella(ws, r, ["Voce", "Ore", "Tariffa", "Importo", "Netto", "Stato"],
                 [[x["descrizione"], x.get("ore"), x.get("tariffa"), x["importo"], x.get("netto"), _stato(x)]
                  for x in c["righe"] + c["non_soggette"]],
                 [None, "0.00", EUR, EUR, EUR, None])
    riepilogo = [("Totale lordo", c["lordo"]), ("Trattenuta contributi a carico lavoratore", -c["trattenuta_inps"]),
                 ("Netto ore", c["netto_ore"])]
    riepilogo += [(x["descrizione"], x["importo"]) for x in c["non_soggette"]]
    riepilogo += [(f"Pagamento {p.get('data') or ''} {p.get('rif_bonifico') or ''}".strip(), p["importo"] or 0)
                  for p in c["pagamenti"]]
    riepilogo += [("NETTO DA PAGARE", c["netto"]), ("Pagato per il mese", c["pagato"]), ("Resta da pagare", c["da_pagare"])]
    r += 1
    for k, v in riepilogo:
        ws.cell(r, 1, k).font = Font(bold=k.isupper())
        cell = ws.cell(r, 4, v)
        cell.number_format = EUR
        cell.fill = TOT
        r += 1
    ws.cell(r + 1, 1, f"Ore retribuite ai fini INPS: {num(c['ore_retribuite_inps'])}")
    ws.cell(r + 2, 1, f"Pagamento entro il {date.fromisoformat(c['scadenza_pagamento']):%d/%m/%Y}")
    r += 4
    r = _tabella(ws, r, ["Data", "Lavoro", "Ferie", "Permesso", "Malattia", "Non retrib.", "Festività"],
                 [[date.fromisoformat(g["data"]), g["voci"].get("lavoro"), g["voci"].get("ferie"),
                   g["voci"].get("permesso"), g["voci"].get("malattia"), g["voci"].get("non_retribuito"),
                   g["festivita"] or ""] for g in c["giorni"]],
                 ["DD/MM/YYYY", "0.00", "0.00", "0.00", "0.00", "0.00", None])
    for col, wd in zip("ABCDEFG", [46, 12, 12, 14, 12, 14, 26]):
        ws.column_dimensions[col].width = wd


def xlsx_cedolino(calc, anno, mese) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = f"{MESI[mese][:3]} {anno}"
    _foglio_cedolino(ws, calc, calc.cedolino(anno, mese))
    return _salva(wb)


def xlsx_anno(calc, anno) -> bytes:
    a = calc.anno(anno)
    wb = Workbook()
    ws = wb.active
    ws.title = "Riepilogo"
    r = _intestazione(ws, calc, f"Riepilogo anno {anno}")
    r = _tabella(ws, r, ["Mese", "Ore lavorate", "Lordo", "Trattenute", "Tredicesima/extra", "Netto", "Pagato",
                         "Da pagare"],
                 [[m["titolo"], m["ore_lavorate"], m["lordo"], m["trattenuta_inps"], m["non_soggette"], m["netto"],
                   m["pagato"], m["da_pagare"]] for m in a["mesi"]],
                 [None, "0.00", EUR, EUR, EUR, EUR, EUR, EUR])
    t = a["totali"]
    for i, v in enumerate(["Totale", t["ore_lavorate"], t["lordo"], t["trattenuta_inps"], t["non_soggette"],
                           t["netto"], t["pagato"], t["da_pagare"]], 1):
        c = ws.cell(r, i, v)
        c.font, c.fill = Font(bold=True), TOT
        if i > 2:
            c.number_format = EUR
    for col in "ABCDEFGH":
        ws.column_dimensions[col].width = 18
    for m in a["mesi"]:
        _foglio_cedolino(wb.create_sheet(f"{MESI[m['mese']][:3]} {anno}"), calc, calc.cedolino(anno, m["mese"]))
    # ferie
    f = calc.ferie(date(anno, 12, 31))
    ws = wb.create_sheet("Ferie")
    _tabella(ws, 1, ["Mese", "Maturate (h)", "Godute (h)", "Rettifiche (h)", "Residuo (h)", "Note"],
             [[m["titolo"], m["maturate"], m["godute"], m["rettifiche"], m["residuo"], m["motivo"]]
              for m in f["mesi"]], [None, "0.00", "0.00", "0.00", "0.00", None])
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["F"].width = 50
    # festività
    if calc.s["mod_festivita"]:
        ws = wb.create_sheet("Festività")
        _tabella(ws, 1, ["Data", "Giorno", "Festività", "Lavorata", "Esclusa"],
                 [[date.fromisoformat(x["data"]), x["giorno"], x["nome"], "sì" if x["lavorata"] else "",
                   "sì" if x["esclusa"] else ""] for x in a["festivita"]], ["DD/MM/YYYY", None, None, None, None])
        ws.column_dimensions["C"].width = 30
    # INPS
    if a["inps"]:
        ws = wb.create_sheet("Contributi")
        _tabella(ws, 1, ["Trimestre", "Ore", "Totale", "Quota lavoratore", "Quota datore", "Scadenza", "Pagato"],
                 [[q["riferimento"], q["ore"], q["totale"], q["quota_lavoratore"], q["quota_datore"],
                   date.fromisoformat(q["scadenza"]), q["pagato"]] for q in a["inps"]],
                 [None, "0.00", EUR, EUR, EUR, "DD/MM/YYYY", EUR])
    # TFR e tredicesima
    if calc.s["mod_tfr"]:
        ws = wb.create_sheet("TFR")
        tf = calc.tfr(date(anno, 12, 31) if anno < calc.oggi.year else None)
        _tabella(ws, 1, ["Anno", "Fondo inizio", "Retribuzione utile", "Quota (/13,5)", "Rivalutazione", "Anticipi",
                         "Rettifiche", "Fondo fine"],
                 [[x["anno"], x["fondo_inizio"], x["retribuzione_utile"], x["quota"], x["rivalutazione"],
                   x["anticipi"], x["rettifiche"], x["fondo_fine"]] for x in tf["anni"]],
                 [None] + [EUR] * 7)
    if calc.s["mod_tredicesima"]:
        ws = wb.create_sheet("Tredicesima")
        r = _tabella(ws, 1, ["Mese", "Rateo"], [[MESI[x["mese"]], x["rateo"]] for x in a["tredicesima_mesi"]],
                     [None, EUR])
        ws.cell(r, 1, "Totale").font = Font(bold=True)
        ws.cell(r, 2, a["tredicesima"]).number_format = EUR
    return _salva(wb)


def _salva(wb):
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# -------------------------------------------------------------------- PDF
def _stili():
    st = getSampleStyleSheet()
    st["Normal"].fontSize = 9
    st["Normal"].leading = 11
    return st


def _tab_pdf(dati, larghezze, allinea_dx_da=1, grassetto_ultime=0):
    t = Table(dati, colWidths=larghezze, repeatRows=1)
    stile = [("FONTSIZE", (0, 0), (-1, -1), 8.5), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E1F2")),
             ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#999999")),
             ("ALIGN", (allinea_dx_da, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    if grassetto_ultime:
        stile += [("FONTNAME", (0, -grassetto_ultime), (-1, -1), "Helvetica-Bold"),
                  ("BACKGROUND", (0, -grassetto_ultime), (-1, -1), colors.HexColor("#E2EFDA"))]
    t.setStyle(TableStyle(stile))
    return t


def _intest_pdf(calc, titolo, st):
    s, w = calc.s, calc.w
    dati = [["Datore di lavoro", "Lavoratore"],
            [s.get("datore_nome") or "", nome_lav(w)],
            [s.get("datore_indirizzo") or "", w.get("indirizzo") or ""],
            [f"C.F. {s.get('datore_cf')}" if s.get("datore_cf") else "", f"C.F. {w.get('cf') or ''}"],
            ["", f"Livello {w.get('livello') or '-'} · {num(calc.ore_sett)} ore/settimana · "
                 f"assunta il {calc.assunzione:%d/%m/%Y}"]]
    t = Table(dati, colWidths=[90 * mm, 90 * mm])
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                           ("BOX", (0, 0), (0, -1), 0.4, colors.grey), ("BOX", (1, 0), (1, -1), 0.4, colors.grey)]))
    return [Paragraph(titolo, st["Title"]),
            Paragraph("CCNL Lavoro domestico", st["Normal"]), Spacer(1, 4 * mm), t, Spacer(1, 5 * mm)]


def pdf_cedolino(calc, anno, mese) -> bytes:
    c = calc.cedolino(anno, mese)
    st = _stili()
    el = _intest_pdf(calc, f"Prospetto paga – {c['titolo']}", st)
    righe = [["Voce", "Ore", "Tariffa", "Importo", "Stato"]]
    righe += [[x["descrizione"], num(x["ore"]), eur(x["tariffa"]) if x["tariffa"] else "", eur(x["importo"]),
               _stato(x)] for x in c["righe"]]
    righe += [["Totale lordo", "", "", eur(c["lordo"]), ""],
              ["Trattenuta contributi INPS/Cassa Colf a carico lavoratore", num(c["ore_retribuite_inps"]), "",
               eur(-c["trattenuta_inps"]), ""],
              ["Netto ore", "", "", eur(c["netto_ore"]), ""]]
    righe += [[x["descrizione"], "", "", eur(x["importo"]), _stato(x)] for x in c["non_soggette"]]
    righe += [["NETTO DA CORRISPONDERE", "", "", eur(c["netto"]), ""]]
    el.append(_tab_pdf(righe, [88 * mm, 17 * mm, 22 * mm, 27 * mm, 26 * mm], grassetto_ultime=1))
    if c["pagamenti"] or c["da_pagare"]:
        el.append(Spacer(1, 4 * mm))
        pg = [["Pagamento", "Riferimento", "Voci", "Importo"]]
        descr = {x.get("chiave"): x["descrizione"] for x in c["righe"] + c["non_soggette"]}
        for p in c["pagamenti"]:
            v = json.loads(p.get("voci") or "[]")
            pg.append([f"{date.fromisoformat(p['data']):%d/%m/%Y}" if p.get("data") else "", p.get("rif_bonifico") or "",
                       Paragraph(", ".join(descr.get(k, k) for k in v) if v else "tutto il mese", _stili()["Normal"]),
                       eur(p["importo"] or 0)])
        pg.append(["Resta da pagare", "", "", eur(c["da_pagare"])])
        el.append(_tab_pdf(pg, [25 * mm, 35 * mm, 90 * mm, 30 * mm], allinea_dx_da=3, grassetto_ultime=1))
    el.append(Spacer(1, 5 * mm))
    f = calc.ferie(date(anno, mese, 28))
    info = [["Situazione a fine mese", ""],
            ["Ferie residue", f"{num(f['residuo'])} ore"]]
    if calc.s["mod_tredicesima"]:
        info.append([f"Tredicesima {anno} maturata", eur(calc.tredicesima(anno, mese))])
    if calc.s["mod_tfr"]:
        info.append(["TFR maturato (stima)", eur(calc.tfr(date(anno, mese, 28))["fondo"])])
    if calc.s["mod_permessi"]:
        p = calc.permessi(anno)
        info.append([f"Permessi retribuiti {anno} residui", f"{num(p['residui'])} ore"])
    info.append(["Pagamento entro il", f"{date.fromisoformat(c['scadenza_pagamento']):%d/%m/%Y}"])
    el.append(_tab_pdf(info, [100 * mm, 80 * mm]))
    if c["giorni"]:
        el.append(Spacer(1, 5 * mm))
        dett = [["Data", "Lavoro", "Ferie", "Permesso", "Malattia", "Non retr.", "Festività"]]
        for g in c["giorni"]:
            v = g["voci"]
            dett.append([f"{date.fromisoformat(g['data']):%d/%m/%Y}"] +
                        [num(v[k]) if v.get(k) else "" for k in ("lavoro", "ferie", "permesso", "malattia",
                                                                  "non_retribuito")] + [g["festivita"] or ""])
        el.append(_tab_pdf(dett, [24 * mm, 18 * mm, 18 * mm, 20 * mm, 20 * mm, 20 * mm, 60 * mm]))
    el += [Spacer(1, 6 * mm),
           KeepTogether(_tab_pdf([["Firma datore di lavoro", "Firma lavoratore per ricevuta"], ["\n\n", "\n\n"]],
                                 [90 * mm, 90 * mm]))]
    return _pdf(el)


def pdf_anno(calc, anno) -> bytes:
    a = calc.anno(anno)
    st = _stili()
    el = _intest_pdf(calc, f"Riepilogo annuale {anno}", st)
    righe = [["Mese", "Ore lav.", "Lordo", "Trattenute", "13ª/extra", "Netto", "Pagato"]]
    righe += [[m["titolo"], num(m["ore_lavorate"]), eur(m["lordo"]), eur(m["trattenuta_inps"]), eur(m["non_soggette"]),
               eur(m["netto"]), eur(m["pagato"])] for m in a["mesi"]]
    t = a["totali"]
    righe.append(["Totale", num(t["ore_lavorate"]), eur(t["lordo"]), eur(t["trattenuta_inps"]), eur(t["non_soggette"]),
                  eur(t["netto"]), eur(t["pagato"])])
    el.append(_tab_pdf(righe, [30 * mm, 18 * mm, 27 * mm, 25 * mm, 25 * mm, 27 * mm, 27 * mm], grassetto_ultime=1))
    el.append(Spacer(1, 5 * mm))
    info = [["Dati per la dichiarazione dei redditi del lavoratore", ""],
            ["Retribuzione lorda corrisposta (ore + tredicesima)", eur(t["lordo"] + (a["tredicesima"] if calc.s[
                "tredicesima_in_dicembre"] and any(m["mese"] == 12 for m in a["mesi"]) else 0))],
            ["Contributi a carico del lavoratore trattenuti", eur(t["trattenuta_inps"])]]
    if a["inps"]:
        info.append(["Contributi totali dell'anno (INPS + Cassa Colf)", eur(sum(q["totale"] for q in a["inps"]))])
    if calc.s["mod_tfr"]:
        info.append(["TFR maturato a fine anno", eur(calc.tfr(date(anno, 12, 31))["fondo"])])
    info.append(["Ferie residue a fine anno", f"{num(calc.ferie(date(anno, 12, 31))['residuo'])} ore"])
    el.append(_tab_pdf(info, [120 * mm, 60 * mm]))
    if a["inps"]:
        el.append(Spacer(1, 5 * mm))
        q = [["Trimestre", "Ore", "Totale", "Lavoratore", "Datore", "Scadenza", "Pagato"]]
        q += [[x["riferimento"], num(x["ore"]), eur(x["totale"]), eur(x["quota_lavoratore"]), eur(x["quota_datore"]),
               f"{date.fromisoformat(x['scadenza']):%d/%m/%Y}", eur(x["pagato"])] for x in a["inps"]]
        el.append(_tab_pdf(q, [22 * mm, 18 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm]))
    el += [Spacer(1, 14 * mm), Paragraph("Firma del datore di lavoro ______________________________", st["Normal"])]
    return _pdf(el)


def _pdf(elementi) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=10 * mm,
                      bottomMargin=10 * mm, title="Colf").build(elementi)
    return buf.getvalue()
