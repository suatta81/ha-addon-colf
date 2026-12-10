"""Export Excel (openpyxl) e PDF (reportlab)."""
import base64
import io
import json
import logging
from collections import defaultdict
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from engine import MESI

log = logging.getLogger("colf")


def _font_incorporati():
    """Incorpora un font TrueType al posto di Helvetica (che nei PDF non è incorporato).

    Senza font incorporati iOS (app Home Assistant, Anteprima) sostituisce il carattere con uno di larghezze
    diverse e il testo si sovrappone. Registrando il TTF con i nomi standard vale per tutti gli stili e le tabelle.
    """
    import os

    import reportlab
    from reportlab.lib.fonts import addMapping
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    vera = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
    candidati = [  # DejaVu (pacchetto font-dejavu nell'add-on), poi Vera incluso in reportlab
        ("/usr/share/fonts/dejavu", "DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf",
         "DejaVuSans-BoldOblique.ttf"),
        (vera, "Vera.ttf", "VeraBd.ttf", "VeraIt.ttf", "VeraBI.ttf"),
    ]
    for cartella, *files in candidati:
        percorsi = [os.path.join(cartella, f) for f in files]
        if all(os.path.exists(p) for p in percorsi):
            nomi = ["Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"]
            for nome, p in zip(nomi, percorsi):
                pdfmetrics.registerFont(TTFont(nome, p))
            for (b, i), nome in zip([(0, 0), (1, 0), (0, 1), (1, 1)], nomi):
                addMapping("Helvetica", b, i, nome)
            return cartella
    return None


FONT_PDF = _font_incorporati()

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


def _a_capo(dati, larghezze, allinea_dx_da, grassetto_ultime, size=8.5):
    """I testi più larghi della colonna diventano paragrafi che vanno a capo invece di sbordare."""
    from xml.sax.saxutils import escape

    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase.pdfmetrics import stringWidth
    st = ParagraphStyle("cella", fontName="Helvetica", fontSize=size, leading=size + 2)
    n = len(dati)
    out = []
    for i, riga in enumerate(dati):
        grassetto = bool(grassetto_ultime) and i >= n - grassetto_ultime
        nuova = []
        for j, v in enumerate(riga):
            w = larghezze[j] if j < len(larghezze) else None
            if isinstance(v, str) and w and j < allinea_dx_da and "\n" not in v and \
                    stringWidth(v, "Helvetica-Bold" if grassetto else "Helvetica", size) > w - 7:
                v = Paragraph(f"<b>{escape(v)}</b>" if grassetto else escape(v), st)
            nuova.append(v)
        out.append(nuova)
    return out


def _tab_pdf(dati, larghezze, allinea_dx_da=1, grassetto_ultime=0):
    dati = _a_capo(dati, larghezze, allinea_dx_da, grassetto_ultime)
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


def _firma(calc, larghezza=45 * mm, altezza_max=18 * mm):
    """Immagine della firma del datore, se caricata e se l'apposizione automatica è attiva."""
    if not calc.s.get("firma_automatica", True):
        return None
    f = calc.store.firma() if hasattr(calc, "store") else None
    if not f:
        return None
    try:
        raw = base64.b64decode(f["b64"])
        from reportlab.lib.utils import ImageReader
        w, h = ImageReader(io.BytesIO(raw)).getSize()
        scala = min(larghezza / w, altezza_max / h)
        return Image(io.BytesIO(raw), width=w * scala, height=h * scala, hAlign="LEFT")
    except Exception:  # immagine illeggibile: il PDF esce senza firma
        log.warning("firma non leggibile, PDF senza firma")
        return None


TREDICESIMA = ("13A", "tredicesima")


def _filtra_cedolino(c, voci):
    """Cedolino ridotto alle sole voci scelte (es. la tredicesima pagata a parte): totali ricalcolati."""
    voci = set(voci)
    righe = [x for x in c["righe"] if x["chiave"] in voci]
    ns = [x for x in c["non_soggette"] if x["chiave"] in voci]
    lordo = round(sum(x["importo"] for x in righe), 2)
    tratt = round(sum(x["importo"] - x.get("netto", x["importo"]) for x in righe), 2)
    tutte_ore = len(righe) == len(c["righe"])
    netto = round(lordo - tratt + sum(x["importo"] for x in ns), 2)
    fonti = [dict(f, voce=x["descrizione"]) for x in righe + ns for f in x.get("fonti") or []]
    if all(x.get("codice") in TREDICESIMA for x in righe + ns):
        sottotitolo = "Tredicesima"
    elif not any(x.get("codice") in TREDICESIMA for x in righe + ns) and tutte_ore and \
            len(ns) == sum(1 for x in c["non_soggette"] if x.get("codice") not in TREDICESIMA):
        sottotitolo = "Stipendio"
    else:
        sottotitolo = "Voci selezionate"
    return c | {"righe": righe, "non_soggette": ns, "lordo": lordo, "trattenuta_inps": tratt,
                "ore_retribuite_inps": c["ore_retribuite_inps"] if tutte_ore else sum(x["ore"] or 0 for x in righe),
                "netto_ore": round(lordo - tratt, 2), "netto": netto, "fonti": fonti,
                "da_pagare": round(sum(max(x.get("residuo") or 0, 0) for x in righe + ns), 2),
                "giorni": c["giorni"] if righe else [], "sottotitolo": sottotitolo}


def _data_it(s):
    return f"{date.fromisoformat(s):%d/%m/%Y}" if s else ""


def pdf_cedolino(calc, anno, mese, voci=None) -> bytes:
    c = calc.cedolino(anno, mese)
    if voci:
        c = _filtra_cedolino(c, voci)
    st = _stili()
    el = _intest_pdf(calc, f"Prospetto paga – {c['titolo']}" + (f" · {c['sottotitolo']}" if voci else ""), st)
    righe = [["Voce", "Ore", "Tariffa", "Importo", "Stato"]]
    righe += [[x["descrizione"], num(x["ore"]), eur(x["tariffa"]) if x["tariffa"] else "", eur(x["importo"]),
               _stato(x)] for x in c["righe"]]
    if c["righe"] or not voci:
        righe += [["Totale lordo", "", "", eur(c["lordo"]), ""]]
        if c["trattenuta_inps"] or not voci:
            righe += [["Trattenuta contributi INPS/Cassa Colf a carico lavoratore", num(c["ore_retribuite_inps"]), "",
                       eur(-c["trattenuta_inps"]), ""]]
        righe += [["Netto ore", "", "", eur(c["netto_ore"]), ""]]
    righe += [[x["descrizione"], "", "", eur(x["importo"]), _stato(x)] for x in c["non_soggette"]]
    righe += [["NETTO DA CORRISPONDERE", "", "", eur(c["netto"]), ""]]
    el.append(_tab_pdf(righe, [88 * mm, 17 * mm, 22 * mm, 27 * mm, 26 * mm], grassetto_ultime=1))
    if voci:
        if c["fonti"] or c["da_pagare"]:
            el.append(Spacer(1, 4 * mm))
            pg = [["Pagamento", "Riferimento", "Voce", "Importo"]]
            for f in c["fonti"]:
                pg.append([_data_it(f.get("data")) if f.get("tipo") == "pagamento" else "rettifica",
                           Paragraph(f.get("rif_bonifico") or "", st["Normal"]), Paragraph(f["voce"], st["Normal"]),
                           eur(f["importo"])])
            pg.append(["Resta da pagare", "", "", eur(c["da_pagare"])])
            t = _tab_pdf(pg, [25 * mm, 70 * mm, 55 * mm, 30 * mm], allinea_dx_da=3, grassetto_ultime=1)
            t.setStyle(TableStyle([("SPAN", (0, -1), (2, -1))]))
            el.append(t)
    elif c["pagamenti"] or c["da_pagare"]:
        el.append(Spacer(1, 4 * mm))
        pg = [["Pagamento", "Riferimento", "Voci", "Importo"]]
        descr = {x.get("chiave"): x["descrizione"] for x in c["righe"] + c["non_soggette"]}
        for p in c["pagamenti"]:
            v = json.loads(p.get("voci") or "[]")
            pg.append([f"{date.fromisoformat(p['data']):%d/%m/%Y}" if p.get("data") else "", p.get("rif_bonifico") or "",
                       Paragraph(", ".join(descr.get(k, k) for k in v) if v else "tutto il mese", _stili()["Normal"]),
                       eur(p["importo"] or 0)])
        pg.append(["Resta da pagare", "", "", eur(c["da_pagare"])])
        t = _tab_pdf(pg, [25 * mm, 35 * mm, 90 * mm, 30 * mm], allinea_dx_da=3, grassetto_ultime=1)
        t.setStyle(TableStyle([("SPAN", (0, -1), (2, -1))]))
        el.append(t)
    el.append(Spacer(1, 5 * mm))
    solo_13 = voci and c["sottotitolo"] == "Tredicesima"
    if solo_13:
        tr = calc.tredicesima_riepilogo(anno)
        info = [[f"Tredicesima {anno}", ""], ["Mesi di servizio nell'anno", str(sum(1 for m in tr["mesi"] if m["matura"]))],
                ["Importo dell'anno intero", eur(tr["totale"])]]
    else:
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
           KeepTogether(_tab_pdf([["Firma datore di lavoro", "Firma lavoratore per ricevuta"],
                                  [_firma(calc) or "\n\n", "\n\n"]], [90 * mm, 90 * mm]))]
    return _pdf(el)


def pdf_anticipo_tfr(calc, eid) -> bytes:
    a = calc.anticipo_tfr(eid)
    st = _stili()
    saldo = a["tipo"] == "tfr_saldo"
    el = _intest_pdf(calc, ("Liquidazione TFR" if saldo else "Anticipo TFR") + f" – {a['titolo']}", st)
    righe = [["Descrizione", a["descrizione"]],
             ["Mese del cedolino", a["titolo"]],
             ["Importo " + ("liquidato" if saldo else "dell'anticipo"), eur(a["importo"])]]
    el.append(_tab_pdf(righe, [100 * mm, 80 * mm], grassetto_ultime=1))
    el.append(Spacer(1, 5 * mm))
    sit = [[f"Situazione del TFR a fine {a['titolo']}", ""],
           ["TFR maturato dall'assunzione (quote + rivalutazioni)", eur(a["maturato"])],
           ["Anticipi già corrisposti in precedenza", eur(-a["precedenti"]) if a["precedenti"] else eur(0)],
           ["Fondo disponibile prima di questo " + ("pagamento" if saldo else "anticipo"), eur(a["fondo_prima"])]]
    if not saldo:
        sit.append([f"Limite dell'anticipo ({a['base_70']})", eur(a["limite_70"])])
    sit += [["Importo corrisposto ora", eur(-a["importo"])],
            ["Fondo TFR residuo", eur(a["fondo_dopo"])]]
    el.append(_tab_pdf(sit, [120 * mm, 60 * mm], grassetto_ultime=1))
    if a["anticipi_precedenti"]:
        el.append(Spacer(1, 4 * mm))
        pr = [["Anticipi precedenti", "Descrizione", "Importo"]]
        pr += [[x["titolo"], x["descrizione"], eur(x["importo"])] for x in a["anticipi_precedenti"]]
        el.append(_tab_pdf(pr, [40 * mm, 100 * mm, 40 * mm], allinea_dx_da=2))
    el.append(Spacer(1, 4 * mm))
    an = [["Anno", "Retrib. utile", "Quota /13,5", "Rivalutaz.", "Anticipi", "Fondo fine"]]
    an += [[str(x["anno"]) + (" (parziale)" if x["parziale"] else ""), eur(x["retribuzione_utile"]), eur(x["quota"]),
            eur(x["rivalutazione"]), eur(x["anticipi"]), eur(x["fondo_fine"])] for x in a["anni"]]
    el.append(Paragraph("Maturazione anno per anno", st["Heading4"]))
    el.append(_tab_pdf(an, [30 * mm, 32 * mm, 30 * mm, 28 * mm, 28 * mm, 32 * mm]))
    if a["pagamenti"]:
        el.append(Spacer(1, 4 * mm))
        pg = [["Pagamento", "Riferimento", "Importo"]]
        pg += [[_data_it(f.get("data")), Paragraph(f.get("rif_bonifico") or "", st["Normal"]), eur(f["importo"])]
               for f in a["pagamenti"]]
        pg.append(["Resta da pagare", "", eur(a["residuo"])])
        t = _tab_pdf(pg, [30 * mm, 115 * mm, 35 * mm], allinea_dx_da=2, grassetto_ultime=1)
        el.append(t)
    note = ["Il TFR si calcola dividendo per 13,5 la retribuzione annua (tredicesima compresa) e rivalutando il fondo "
            "ogni anno dell'1,5% più il 75% dell'inflazione ISTAT (art. 2120 c.c.)."]
    if not saldo:
        note.append("CCNL lavoro domestico: l'anticipo può essere chiesto una volta l'anno, nel limite del 70% del TFR maturato.")
        if a["oltre_limite"]:
            note.append("Nota: l'importo supera il limite del 70% calcolato dall'app.")
        if a["altro_quest_anno"]:
            note.append(f"Nota: nel {a['anno']} era già stato dato un altro anticipo.")
    note.append("Il datore di lavoro domestico non è sostituto d'imposta: l'importo è corrisposto al lordo, "
                "senza ritenute fiscali.")
    el.append(Spacer(1, 4 * mm))
    el += [Paragraph(n, st["Normal"]) for n in note]
    el += [Spacer(1, 6 * mm),
           KeepTogether(_tab_pdf([["Firma datore di lavoro", "Firma lavoratore per ricevuta"],
                                  [_firma(calc) or "\n\n", "\n\n"]], [90 * mm, 90 * mm]))]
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
    f = _firma(calc)
    el += [Spacer(1, 10 * mm), Paragraph("Firma del datore di lavoro" + ("" if f else " ______________________________"),
                                         st["Normal"])] + ([f] if f else [])
    return _pdf(el)


def _pdf(elementi) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=10 * mm,
                      bottomMargin=10 * mm, title="Colf").build(elementi)
    return buf.getvalue()


# ------------------------------------------------------------------ report
def _valore(v, fmt, testo=True):
    """Valore di una cella: per CSV/PDF come testo italiano, per Excel come numero o data."""
    if v in (None, ""):
        return ""
    if fmt == "data":
        g = date.fromisoformat(v[:10])
        return f"{g:%d/%m/%Y}" if testo else g
    if fmt == "eur":
        return eur(v) if testo else float(v)
    if fmt == "num":
        return num(v) if testo else float(v)
    if fmt == "int":
        return str(int(v)) if testo else int(v)
    return str(v)


FORMATI_XLSX = {"eur": EUR, "num": "0.00", "int": "0", "data": "DD/MM/YYYY"}


def xlsx_report(calc, rep) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = rep["titolo"][:31]
    r = _intestazione(ws, calc, f"{rep['titolo']} – {rep['periodo']}")
    for etich, v, fmt in rep["sintesi"]:
        ws.cell(r, 1, etich).font = Font(bold=True)
        c = ws.cell(r, 2, _valore(v, fmt, testo=False))
        if fmt in FORMATI_XLSX:
            c.number_format = FORMATI_XLSX[fmt]
        r += 1
    r += 1
    larghezze = defaultdict(lambda: 10)
    for t in rep["tabelle"]:
        ws.cell(r, 1, t["titolo"]).font = Font(bold=True, size=12)
        r += 1
        cols = t["colonne"]
        righe = [[_valore(x.get(k), f, testo=False) for k, _, f in cols] for x in t["righe"]]
        formati = [FORMATI_XLSX.get(f) for _, _, f in cols]
        r = _tabella(ws, r, [e for _, e, _ in cols], righe, formati)
        if t["totali"]:
            riga = [("Totale" if i == 0 else _valore(t["totali"].get(k), f, testo=False) if k in t["totali"] else "")
                    for i, (k, _, f) in enumerate(cols)]
            for i, v in enumerate(riga, 1):
                c = ws.cell(r, i, v)
                c.font, c.fill, c.border = Font(bold=True), TOT, BOX
                if formati[i - 1]:
                    c.number_format = formati[i - 1]
            r += 1
        for i, (k, e, f) in enumerate(cols, 1):
            lung = max([len(e)] + [len(str(_valore(x.get(k), f))) for x in t["righe"]])
            larghezze[i] = max(larghezze[i], min(lung + 2, 60))
        r += 1
    for n in rep["note"]:
        ws.cell(r, 1, n).font = Font(italic=True, color="666666")
        r += 1
    from openpyxl.utils import get_column_letter
    for i, w in larghezze.items():
        ws.column_dimensions[get_column_letter(i)].width = max(w, 14 if i == 1 else w)
    ws.column_dimensions["A"].width = max(ws.column_dimensions["A"].width or 0, 28)
    return _salva(wb)


def csv_report(rep) -> bytes:
    """CSV per Excel italiano: separatore ';', decimali con la virgola, UTF-8 con BOM."""
    import csv
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow([rep["titolo"], rep["periodo"], rep.get("lavoratore", "")])
    for etich, v, fmt in rep["sintesi"]:
        w.writerow([etich, _csv(v, fmt)])
    for t in rep["tabelle"]:
        w.writerow([])
        w.writerow([t["titolo"]])
        w.writerow([e for _, e, _ in t["colonne"]])
        for x in t["righe"]:
            w.writerow([_csv(x.get(k), f) for k, _, f in t["colonne"]])
        if t["totali"]:
            w.writerow([("Totale" if i == 0 else _csv(t["totali"].get(k), f) if k in t["totali"] else "")
                        for i, (k, _, f) in enumerate(t["colonne"])])
    for n in rep["note"]:
        w.writerow([n])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def _csv(v, fmt):
    if v in (None, ""):
        return ""
    if fmt in ("eur", "num"):
        return f"{float(v):.2f}".replace(".", ",")
    return _valore(v, fmt)


def pdf_report(calc, rep) -> bytes:
    from reportlab.lib.pagesizes import landscape
    st = _stili()
    largo = max((len(t["colonne"]) for t in rep["tabelle"]), default=0) > 6 or any(
        k in ("voci", "nota") for t in rep["tabelle"] for k, _, _ in t["colonne"])
    pagina = landscape(A4) if largo else A4
    utile = pagina[0] - 30 * mm
    el = _intest_pdf(calc, f"{rep['titolo']}", st)
    el.insert(1, Paragraph(rep["periodo"], st["Heading3"]))
    if rep["sintesi"]:
        sint = [[e, _valore(v, f)] for e, v, f in rep["sintesi"]]
        t = Table(sint, colWidths=[70 * mm, 40 * mm], hAlign="LEFT")
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc"))]))
        el += [t, Spacer(1, 5 * mm)]
    cella = st["Normal"].clone("cella", fontSize=7.5, leading=9)
    for tab in rep["tabelle"]:
        cols = tab["colonne"]
        el.append(Paragraph(tab["titolo"], st["Heading4"]))
        if not tab["righe"]:
            el += [Paragraph("Nessun dato nel periodo.", st["Normal"]), Spacer(1, 4 * mm)]
            continue
        pesi = [3.2 if k in ("voci", "nota", "descrizione", "voce") else 1.6 if f == "txt" else 1.0 for k, _, f in cols]
        larg = [utile * p / sum(pesi) for p in pesi]
        dati = [[Paragraph(f"<b>{e}</b>", cella) for _, e, _ in cols]]
        for x in tab["righe"]:
            dati.append([Paragraph(_valore(x.get(k), f), cella) if f == "txt" else _valore(x.get(k), f)
                         for k, _, f in cols])
        if tab["totali"]:
            dati.append([("Totale" if i == 0 else _valore(tab["totali"].get(k), f) if k in tab["totali"] else "")
                         for i, (k, _, f) in enumerate(cols)])
        t = _tab_pdf(dati, larg, allinea_dx_da=0, grassetto_ultime=1 if tab["totali"] else 0)
        stile = [("ALIGN", (i, 1), (i, -1), "LEFT") for i, (_, _, f) in enumerate(cols) if f in ("txt", "data")]
        t.setStyle(TableStyle(stile + [("FONTSIZE", (0, 0), (-1, -1), 7.5)]))
        el += [t, Spacer(1, 5 * mm)]
    for n in rep["note"]:
        el.append(Paragraph(f"<i>{n}</i>", st["Normal"]))
    if rep["tipo"] == "dichiarazione":
        f = _firma(calc)
        if f:
            el += [Spacer(1, 2 * mm), Paragraph("Firma del datore di lavoro:", st["Normal"]), f]
    el.append(Spacer(1, 3 * mm))
    el.append(Paragraph(f"Generato il {date.fromisoformat(rep['generato']):%d/%m/%Y} con Colf per Home Assistant.",
                        st["Normal"]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=pagina, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=10 * mm,
                      bottomMargin=10 * mm, title=rep["titolo"]).build(el)
    return buf.getvalue()
