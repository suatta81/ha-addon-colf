"""Converte i vecchi fogli "Cedolino Busta Paga.xlsx" in un backup JSON da caricare nell'add-on
(Impostazioni → Backup → Ripristina).

Uso:  python tools/import_excel.py "Cedolino Busta Paga.xlsx" anagrafica.json  > backup.json

anagrafica.json contiene lavoratore, paga e datore, ad esempio:
{"datore": {"datore_nome": "...", "datore_indirizzo": "...", "datore_cf": ""},
 "lavoratore": {"nome": "...", "cognome": "...", "cf": "...", "indirizzo": "...",
                "data_assunzione": "2025-03-01", "livello": "B", "ore_settimanali": 5,
                "orario": {"3": 5}},
 "paga": {"dal": "2025-03-01", "paga_oraria": 10, "paga_base": 6.68, "superminimo": 3.32}}
"""
import datetime as dt
import json
import sys

import openpyxl

MESI = {"gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5, "giu": 6, "lug": 7, "ago": 8, "set": 9,
        "ott": 10, "nov": 11, "dic": 12}


def mese_foglio(ws):
    titolo = str(ws["B1"].value or "")
    for p in titolo.lower().split():
        if p[:3] in MESI:
            mese = MESI[p[:3]]
            anno = int([x for x in titolo.split() if x[:4].isdigit()][0][:4])
            return anno, mese
    return None


def leggi(path, ore_giorno):
    wb = openpyxl.load_workbook(path, data_only=True)
    voci, extra, pagamenti, avvisi = [], [], [], []
    for ws in wb.worksheets:
        am = mese_foglio(ws)
        if not am:
            avvisi.append(f"foglio '{ws.title}' ignorato: mese non riconosciuto")
            continue
        anno, mese = am
        col = {}
        riga_h = None
        totale = None
        for r in range(1, 30):
            for c in range(1, 8):
                v = ws.cell(r, c).value
                if isinstance(v, str):
                    t = v.strip().lower()
                    if t.startswith("data prestazione"):
                        riga_h = r
                    if riga_h == r:
                        col[t] = c
                    if t.startswith("totale cedolino"):
                        totale = ws.cell(r + 1, c).value
                    if t.startswith("anticipo tfr"):
                        imp = next((ws.cell(r, cc).value for cc in range(6, 1, -1)
                                    if isinstance(ws.cell(r, cc).value, (int, float))), None)
                        if imp:
                            extra.append({"anno": anno, "mese": mese, "tipo": "tfr_anticipo",
                                          "descrizione": v.strip(), "importo": float(imp)})
        c_ore = col.get("ore lavorate")
        c_fer = col.get("ferie godute")
        giorni = []
        for r in range(riga_h + 1, riga_h + 10):
            g = ws.cell(r, 1).value
            if isinstance(g, dt.datetime):
                giorni.append((g.date(), ws.cell(r, c_ore).value or 0, (ws.cell(r, c_fer).value or 0) if c_fer else 0))
        # date fuori dal mese (errori di battitura): sposta sul primo giorno lavorativo mancante
        presenti = {g for g, _, _ in giorni if (g.year, g.month) == (anno, mese)}
        wd = {g.weekday() for g in presenti}
        liberi = [dt.date(anno, mese, i) for i in range(1, 32) if _ok(anno, mese, i)
                  and dt.date(anno, mese, i).weekday() in wd and dt.date(anno, mese, i) not in presenti]
        for i, (g, o, f) in enumerate(giorni):
            if (g.year, g.month) != (anno, mese):
                nuovo = liberi.pop(0)
                avvisi.append(f"{ws.title}: data {g:%d/%m/%Y} fuori mese, spostata al {nuovo:%d/%m/%Y}")
                giorni[i] = (nuovo, o, f)
        for g, o, f in giorni:
            if o:
                voci.append({"data": g.isoformat(), "tipo": "lavoro", "ore": float(o)})
            if f:
                voci.append({"data": g.isoformat(), "tipo": "ferie", "ore": float(f)})
            mancanti = ore_giorno - float(o) - float(f)
            if mancanti > 0.001:
                voci.append({"data": g.isoformat(), "tipo": "non_retribuito", "ore": round(mancanti, 2),
                             "nota": "importato: ore non pagate"})
        if totale:
            a, m = (anno + 1, 1) if mese == 12 else (anno, mese + 1)
            pagamenti.append({"data": dt.date(a, m, 5).isoformat(), "tipo": "stipendio",
                              "riferimento": f"{anno}-{mese:02d}", "importo": float(totale),
                              "nota": "importato da Excel"})
    return voci, extra, pagamenti, avvisi


def _ok(a, m, g):
    try:
        dt.date(a, m, g)
        return True
    except ValueError:
        return False


def main():
    xlsx, anag = sys.argv[1], json.load(open(sys.argv[2]))
    w = dict(anag["lavoratore"])
    w["orario"] = json.dumps(w.get("orario", {}))
    w.setdefault("patrono", "06-29")
    w.setdefault("nome_patrono", "Santi Pietro e Paolo")
    w["id"] = 1
    ore_giorno = max(float(x) for x in anag["lavoratore"]["orario"].values())
    voci, extra, pag, avvisi = leggi(xlsx, ore_giorno)
    for i, x in enumerate(voci, 1):
        x.update(id=i, lavoratore_id=1)
    for i, x in enumerate(extra, 1):
        x.update(id=i, lavoratore_id=1)
    for i, x in enumerate(pag, 1):
        x.update(id=i, lavoratore_id=1)
    paga = dict(anag["paga"], id=1, lavoratore_id=1)
    out = {"versione": 1, "settings": anag.get("datore", {}), "lavoratori": [w], "paghe": [paga],
           "voci": voci, "extra": extra, "pagamenti": pag, "rettifiche": []}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    for a in avvisi:
        print("AVVISO:", a, file=sys.stderr)
    print(f"Importate {len(voci)} voci, {len(pag)} pagamenti, {len(extra)} voci extra", file=sys.stderr)


if __name__ == "__main__":
    main()
