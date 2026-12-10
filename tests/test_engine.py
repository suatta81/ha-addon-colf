import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "colf", "app"))

import pytest  # noqa: E402

from engine import Calcolo, precompila  # noqa: E402
from festivita import festivita_anno, pasqua  # noqa: E402
from store import Store  # noqa: E402


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "t.db"))
    lid = s.insert("lavoratori", {"nome": "Test", "cognome": "Colf", "data_assunzione": "2025-03-01",
                                  "ore_settimanali": 5, "orario": json.dumps({"3": 5}), "patrono": "06-29",
                                  "nome_patrono": "Santi Pietro e Paolo"})
    s.insert("paghe", {"lavoratore_id": lid, "dal": "2025-03-01", "paga_oraria": 10})
    # tutti i giovedì lavorati da marzo 2025 a novembre 2026, salvo festività
    g = date(2025, 3, 6)
    while g <= date(2026, 11, 30):
        s.insert("voci", {"lavoratore_id": lid, "data": g.isoformat(), "tipo": "lavoro", "ore": 5})
        g += timedelta(days=7)
    s.lid = lid
    s.save_settings({"inps_ore_settimane": False})  # i test storici usano le ore effettivamente retribuite
    return s


def calc(store, oggi=date(2026, 12, 8)):
    return Calcolo(store, store.lid, oggi)


def test_pasqua():
    assert pasqua(2025) == date(2025, 4, 20)
    assert pasqua(2026) == date(2026, 4, 5)
    assert pasqua(2027) == date(2027, 3, 28)


def test_festivita_4_ottobre():
    assert date(2026, 10, 4) in dict(festivita_anno(2026))
    assert date(2025, 10, 4) not in dict(festivita_anno(2025))
    assert date(2026, 10, 4) not in dict(festivita_anno(2026, festa_4_ottobre=False))


def test_netto_orario_950(store):
    c = calc(store)
    tot, lav = c.contributo_orario(2026, 10)
    assert lav == pytest.approx(0.50)       # 0,48 INPS + 0,02 Cassa Colf
    assert tot == pytest.approx(1.98)       # 1,92 + 0,06


def test_cedolino_novembre_2026(store):
    c = calc(store).cedolino(2026, 11)
    # 4 giovedì da 5 ore + festività 1/11 (1/6 di 5 ore)
    assert c["ore_lavorate"] == 20
    assert c["lordo"] == pytest.approx(208.33)
    assert c["trattenuta_inps"] == pytest.approx(10.42)
    assert c["netto"] == pytest.approx(197.91)


def test_festivita_lavorata_maggiorata(store):
    c = calc(store).cedolino(2025, 12)   # 25/12/2025 è giovedì ed è segnato lavorato
    codici = {r["codice"]: r for r in c["righe"]}
    assert codici["FL"]["importo"] == 50
    assert codici["MF"]["importo"] == 30
    fes = [r for r in c["righe"] if r["codice"] == "FES"]
    assert len(fes) == 3                                  # 8/12, 25/12, 26/12
    assert sum(r["importo"] for r in fes) == pytest.approx(25, abs=0.02)


def test_tredicesima(store):
    c = calc(store)
    assert c.tredicesima(2026) == pytest.approx(216.67)
    assert c.tredicesima(2025) == pytest.approx(180.56)   # mar-dic = 10 mesi
    assert calc(store).cedolino(2026, 12)["non_soggette"][0]["importo"] == pytest.approx(216.67)


def test_agosto_non_retribuito_sospende_maturazione(store):
    for g in ("2025-08-14", "2025-08-21", "2025-08-28", "2025-08-07"):
        store.set_voci_giorno(store.lid, g, {"non_retribuito": 5})
    c = calc(store)
    assert c.mese_matura(2025, 8)[0] is False
    assert c.tredicesima(2025) == pytest.approx(162.50)
    # Ferragosto durante l'assenza non retribuita non è pagato
    assert not [r for r in c.cedolino(2025, 8)["righe"] if r["codice"] == "FES"]
    store.save_settings({"sospendi_maturazione_non_retribuito": False})
    assert calc(store).tredicesima(2025) == pytest.approx(180.56)


def test_ferie(store):
    store.set_voci_giorno(store.lid, "2026-07-30", {"ferie": 5})
    f = calc(store).ferie()
    mesi = len(f["mesi"])      # mar 2025 - dic 2026
    assert mesi == 22
    assert f["maturazione_mensile"] == pytest.approx(1.81, abs=0.01)
    assert f["residuo"] == pytest.approx(22 * 5 * 26 / 72 - 5, abs=0.01)


def test_malattia_50_poi_100(store):
    store.set_voci_giorno(store.lid, "2026-11-05", {"malattia": 5})
    store.set_voci_giorno(store.lid, "2026-11-12", {"malattia": 5})
    righe = {r["descrizione"]: r for r in calc(store).cedolino(2026, 11)["righe"]}
    assert righe["Malattia al 50%"]["importo"] == 25
    assert righe["Malattia al 100%"]["importo"] == 50


def test_moduli_disattivati(store):
    store.save_settings({"mod_festivita": False, "mod_inps": False, "mod_cassa_colf": False})
    c = calc(store).cedolino(2026, 11)
    assert c["lordo"] == 200 and c["netto"] == 200


def test_tfr_e_anticipo(store):
    store.insert("extra", {"lavoratore_id": store.lid, "anno": 2026, "mese": 3, "tipo": "tfr_anticipo",
                           "descrizione": "Anticipo", "importo": 100})
    t = calc(store).tfr()
    a25 = t["anni"][0]
    assert a25["quota"] == pytest.approx(a25["retribuzione_utile"] / 13.5, abs=0.01)
    assert t["anni"][1]["anticipi"] == 100
    assert calc(store).cedolino(2026, 3)["netto"] > calc(store).cedolino(2026, 3)["netto_ore"]


def test_inps_trimestre(store):
    q = calc(store).inps_trimestri(2026)[0]
    assert q["scadenza"] == "2026-04-10"
    assert q["quota_lavoratore"] == pytest.approx(q["ore"] * 0.50, abs=0.05)
    assert q["totale"] == pytest.approx(q["ore"] * 1.98, abs=0.05)


def test_pagamenti_e_saldo(store):
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-12-05", "tipo": "stipendio",
                               "riferimento": "2026-11", "importo": 190})
    c = calc(store).cedolino(2026, 11)
    assert c["da_pagare"] == pytest.approx(7.91)


def test_rettifiche_stipendio_e_tredicesima(store):
    store.insert("rettifiche", {"lavoratore_id": store.lid, "data": "2026-11-20", "tipo": "stipendio",
                                "valore": -7.91, "nota": "festività pagata fuori busta"})
    store.insert("rettifiche", {"lavoratore_id": store.lid, "data": "2026-06-01", "tipo": "tredicesima",
                                "valore": -16.67})
    c = calc(store)
    nov = c.cedolino(2026, 11)
    assert nov["netto"] == pytest.approx(190.00)
    assert nov["non_soggette"][0]["descrizione"] == "Rettifica: festività pagata fuori busta"
    assert c.tredicesima(2026) == pytest.approx(200.00)
    assert c.tredicesima(2026, 5) == pytest.approx(5 * 216.67 / 12, abs=0.01)   # rettifica da giugno


def test_backup_restore(store, tmp_path):
    b = store.backup()
    s2 = Store(str(tmp_path / "b.db"))
    s2.restore(b)
    assert len(s2.rows("voci")) == len(store.rows("voci"))
    assert Calcolo(s2, store.lid, date(2026, 12, 8)).cedolino(2026, 11)["netto"] == pytest.approx(197.91)


def test_pagamento_per_voce_ed_eccedenza(store):
    # dicembre 2025: ore pagate con 190 generici; poi tredicesima pagata 209 invece di 180,56
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-01-05", "tipo": "stipendio",
                               "riferimento": "2025-12", "importo": 190})
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2025-12-20", "tipo": "stipendio",
                               "riferimento": "2025-12", "importo": 209, "voci": json.dumps(["13A|2025"]),
                               "rif_bonifico": "CRO123"})
    c = calc(store)
    dic = c.cedolino(2025, 12)
    t13 = next(x for x in dic["non_soggette"] if x["codice"] == "13A")
    assert t13["stato"] == "pagata" and t13["pagato"] == pytest.approx(180.56)
    assert t13["fonti"][0]["rif_bonifico"] == "CRO123"
    # la somma dei netti per voce coincide con il netto del cedolino
    assert sum(x["netto"] for x in dic["righe"] + dic["non_soggette"]) == pytest.approx(dic["netto"], abs=0.01)
    # l'eccedenza (28,44) salda prima le altre voci aperte di dicembre
    assert dic["da_pagare"] < c._cedolino_base(2025, 12)["netto"] - 190 - 180.56 + 0.01
    # il totale degli arretrati tiene conto di tutto il pagato
    tot_dovuto = sum(c._cedolino_base(a, m)["netto"] for a, m in c.mesi_servizio() if (a, m) < (2026, 12))
    assert c.saldo()["totale"] == pytest.approx(tot_dovuto - 190 - 209, abs=0.02)


def test_eccedenza_salda_mesi_vecchi(store):
    # un pagamento in eccesso a marzo 2025 salda anche aprile (il debito aperto più vecchio dopo marzo)
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2025-04-05", "tipo": "stipendio",
                               "riferimento": "2025-03", "importo": 600})
    c = calc(store)
    mar, apr = c.cedolino(2025, 3), c.cedolino(2025, 4)
    assert mar["da_pagare"] == pytest.approx(0, abs=0.01)
    assert apr["da_pagare"] == pytest.approx(0, abs=0.01)
    assert any(f.get("eccedenza") for x in apr["righe"] for f in x.get("fonti", []))
    store.save_settings({"usa_eccedenze": False})
    c2 = calc(store)
    assert c2.cedolino(2025, 4)["da_pagare"] > 0
    assert c2.cedolino(2025, 3)["credito"] > 0          # l'eccedenza resta come credito di marzo
    assert c2.saldo()["totale"] == pytest.approx(c.saldo()["totale"], abs=0.01)


def test_precompila_calendario(store):
    # dicembre 2026 non ha voci: si precompilano tutti i giovedì (il 24 non è festivo)
    n = precompila(store, store.lid, date(2026, 12, 8))
    giov = [g for g in ("2026-12-03", "2026-12-10", "2026-12-17", "2026-12-24", "2026-12-31")]
    assert n == len(giov)
    c = calc(store)
    assert all(c.voci[date.fromisoformat(g)] == {"lavoro": 5} for g in giov)
    # un giorno svuotato resta vuoto
    store.set_voci_giorno(store.lid, "2026-12-10", {})
    assert precompila(store, store.lid, date(2026, 12, 20)) == 0
    assert not calc(store).voci.get(date(2026, 12, 10))
    # il mese dopo si compila da solo
    assert precompila(store, store.lid, date(2027, 1, 5)) == 4   # 7, 14, 21, 28 gennaio 2027
    # spento: non tocca nulla
    store.save_settings({"precompila_calendario": False})
    assert precompila(store, store.lid, date(2027, 3, 1)) == 0


def test_precompila_salta_festivita(store):
    # 25/12/2025 è giovedì: senza voci non viene segnato come lavorato (la festività è pagata comunque)
    store.set_voci_giorno(store.lid, "2025-12-25", {})
    store.set_precompilato(store.lid, "2025-11-30")
    precompila(store, store.lid, date(2025, 12, 10))
    assert not calc(store).voci.get(date(2025, 12, 25))


def test_precompila_settimana_spostata(store):
    # se nella settimana ha lavorato di lunedì (vecchio orario o giorno spostato) il giovedì non si raddoppia
    store.set_voci_giorno(store.lid, "2026-12-07", {"lavoro": 5})
    precompila(store, store.lid, date(2026, 12, 8))
    c = calc(store)
    assert not c.voci.get(date(2026, 12, 10))
    assert c.voci[date(2026, 12, 3)] == {"lavoro": 5}


# ------------------------------------------------------------------ report
import report  # noqa: E402


def test_report_estratto_coincide_con_saldo(store):
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-11-05", "tipo": "stipendio",
                               "riferimento": "2026-10", "importo": 190})
    c = calc(store)
    r = report.genera(c, "estratto", c.assunzione, date(2026, 12, 8))
    finale = r["sintesi"][-1][1]
    assert finale == pytest.approx(c.saldo()["totale"], abs=0.01)
    # un periodo parziale riparte dal saldo iniziale corretto
    r2_ = report.genera(c, "estratto", date(2026, 1, 1), date(2026, 12, 8))
    assert r2_["sintesi"][-1][1] == pytest.approx(finale, abs=0.01)


def test_report_debiti_e_versamenti(store):
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-12-05", "tipo": "stipendio",
                               "riferimento": "2026-11", "importo": 190, "rif_bonifico": "CRO9"})
    c = calc(store)
    deb = report.genera(c, "debiti", date(2026, 11, 1), date(2026, 11, 30))
    voci = deb["tabelle"][0]["righe"]
    assert sum(x["residuo"] for x in voci) == pytest.approx(7.91)
    assert {x["mese"] for x in voci} == {"Novembre 2026"}
    ver = report.genera(c, "versamenti", date(2026, 12, 1), date(2026, 12, 31))
    riga = ver["tabelle"][0]["righe"][0]
    assert riga["importo"] == 190 and riga["rif_bonifico"] == "CRO9" and "Ore ordinarie" in riga["voci"]
    for rg in ("mese", "categoria"):
        assert report.genera(c, "debiti", c.assunzione, date(2026, 12, 8), rg)["tabelle"]


def test_report_presenze(store):
    store.set_voci_giorno(store.lid, "2026-07-30", {"ferie": 5})
    c = calc(store)
    r = report.genera(c, "presenze", date(2026, 7, 1), date(2026, 7, 31))
    mese = r["tabelle"][0]["righe"][0]
    assert mese["lavoro"] == 20 and mese["ferie"] == 5


def test_report_export(store):
    import exports
    c = calc(store)
    for tipo in report.REPORT:
        r = report.genera(c, tipo, date(2025, 3, 1), date(2026, 12, 8))
        assert exports.xlsx_report(c, r)[:2] == b"PK"
        assert exports.pdf_report(c, r)[:4] == b"%PDF"
        assert exports.csv_report(r).startswith("﻿".encode())


def test_report_contributi_cassa_e_cassa_colf(store):
    c = calc(store)
    q4 = next(q for q in c.inps_trimestri(2025) if q["trimestre"] == 4)
    q1 = next(q for q in c.inps_trimestri(2026) if q["trimestre"] == 1)
    # Cassa Colf esclusa dalla quota datore deducibile
    assert q1["inps_datore"] == pytest.approx(q1["quota_datore"] - (q1["cassa_colf_totale"] - q1["cassa_colf_lavoratore"]), abs=0.02)
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-01-09", "tipo": "inps",
                               "riferimento": "2025-Q4", "importo": q4["totale"]})
    store.insert("pagamenti", {"lavoratore_id": store.lid, "data": "2026-04-08", "tipo": "inps",
                               "riferimento": "2026-Q1", "importo": q1["totale"]})
    r = report.genera(calc(store), "contributi", date(2026, 1, 1), date(2026, 12, 31))
    anno = r["tabelle"][0]["righe"][0]
    assert anno["anno"] == "2026" and anno["versamenti"] == 2          # il Q4/2025 pagato a gennaio va nel 2026
    assert anno["deducibile"] == pytest.approx(q4["inps_datore"] + q1["inps_datore"], abs=0.02)
    store.save_settings({"limite_deduzione_inps": 100})
    r = report.genera(calc(store), "contributi", date(2026, 1, 1), date(2026, 12, 31))
    assert r["tabelle"][0]["righe"][0]["deducibile"] == 100


def test_report_dichiarazione(store):
    c = calc(store)
    r = report.genera(c, "dichiarazione", date(2026, 1, 1), date(2026, 12, 31))
    righe = {x["voce"]: x for x in r["tabelle"][0]["righe"]}
    assert righe["Tredicesima mensilità"]["importo"] == pytest.approx(216.67)
    lordi = righe["Totale compensi lordi"]["importo"]
    trattenute = -righe["Contributi INPS a carico della lavoratrice"]["importo"] - righe["Contributo Cassa Colf a carico della lavoratrice"]["importo"]
    assert righe["Imponibile fiscale"]["importo"] == pytest.approx(lordi - trattenute, abs=0.02)


def test_tabella_inps_2025_corretta(store):
    t = store.settings()["inps_tabelle"]["2025"]
    assert t["fasce"][1] == [11.54, 1.89, 0.48]


def test_ferie_anno_e_permessi_separati(store):
    # 2 giovedì di ferie a luglio 2025, 4 a luglio 2026 (come segnalato), un permesso a marzo 2026
    for g in ("2025-07-17", "2025-07-24", "2026-07-02", "2026-07-09", "2026-07-16", "2026-07-23"):
        store.set_voci_giorno(store.lid, g, {"ferie": 5})
    store.set_voci_giorno(store.lid, "2026-03-05", {"permesso": 2, "lavoro": 3})
    c = calc(store)
    a25 = c.ferie_anno(2025, date(2025, 12, 31))
    assert a25["residuo_iniziale"] == 0
    assert a25["godute_anno"] == 10
    assert a25["maturate_anno"] == pytest.approx(10 * 5 * 26 / 72, abs=0.06)
    assert [x["data"] for x in a25["mesi"][4]["giorni"]] == ["2025-07-17", "2025-07-24"]
    a26 = c.ferie_anno(2026)
    assert a26["residuo_iniziale"] == a25["residuo_finale"]
    assert a26["godute_anno"] == 20
    assert a26["residuo_finale"] == pytest.approx(22 * 5 * 26 / 72 - 30, abs=0.02)
    assert a26["ore_giornata"] == 5
    # le ferie non toccano i permessi; i permessi si riproporzionano sotto le 30 ore (12 × 5/30 = 2)
    p = c.permessi(2026)
    assert p["usati"] == 2 and p["spettanti"] == 2 and p["residui"] == 0
    assert c.permessi(2025)["usati"] == 0
    store.save_settings({"permessi_riproporziona": False})
    assert calc(store).permessi(2026)["spettanti"] == 12


def test_inps_ore_come_bollettino(store):
    """Metodo INPS: orario settimanale × settimane (dom-sab) del trimestre, come gli avvisi pagoPA."""
    store.save_settings({"inps_ore_settimane": True, "mod_cassa_colf": False})
    c = calc(store)
    q25 = {q["riferimento"]: q for q in c.inps_trimestri(2025)}
    q26 = {q["riferimento"]: q for q in c.inps_trimestri(2026)}
    assert q25["2025-Q1"]["ore"] == 25 and q25["2025-Q1"]["totale"] == pytest.approx(47.25)   # assunta sabato 1/3
    assert q25["2025-Q4"]["ore"] == 65 and q25["2025-Q4"]["totale"] == pytest.approx(122.85)
    for t in ("2026-Q1", "2026-Q2", "2026-Q3"):
        assert q26[t]["ore"] == 65 and q26[t]["totale"] == pytest.approx(124.80)
    # novembre 2026: 4 sabati = 20 ore INPS anche con la festività di Ognissanti pagata
    n = c.cedolino(2026, 11)
    assert n["ore_retribuite_inps"] == 20
    assert n["trattenuta_inps"] == pytest.approx(20 * 0.48)
    assert sum(x["netto"] for x in n["righe"]) == pytest.approx(n["netto_ore"], abs=0.001)


def test_inps_settimane_assenza_e_ore_extra(store):
    store.save_settings({"inps_ore_settimane": True})
    store.set_voci_giorno(store.lid, "2026-10-01", {"non_retribuito": 5})           # settimana non pagata
    store.set_voci_giorno(store.lid, "2026-10-06", {"lavoro": 3})                   # martedì in più
    sett = dict(calc(store).ore_inps_settimane(2026, 10))
    assert sett[date(2026, 10, 3)] == 0
    assert sett[date(2026, 10, 10)] == 8
    assert sett[date(2026, 10, 17)] == 5


def test_tfr_riepilogo_anticipo(store):
    store.insert("extra", {"lavoratore_id": store.lid, "anno": 2026, "mese": 3, "tipo": "tfr_anticipo",
                           "importo": 100, "descrizione": "Anticipo TFR 2025"})
    c = calc(store)
    t = c.tfr_riepilogo()
    assert t["anticipi_dati"] == 100
    assert t["fondo"] == pytest.approx(t["maturato"] - 100, abs=0.02)
    assert t["anticipo_max_70"] == pytest.approx(t["fondo"] * 0.7, abs=0.01)
    assert t["anticipo_gia_quest_anno"]
    assert t["anticipi_lista"][0]["residuo"] == 100          # non ancora pagato
    store.save_settings({"tfr_anticipo_su_maturato": True})
    t2 = calc(store).tfr_riepilogo()
    assert t2["anticipo_max_70"] == pytest.approx(t["maturato"] * 0.7 - 100, abs=0.02)
    r = report.genera(calc(store), "tfr", date(2025, 3, 1), date(2026, 12, 8))
    assert r["sintesi"][1][1] == 100 and len(r["tabelle"][1]["righe"]) == 1


def test_tredicesima_riepilogo(store):
    c = calc(store)
    r = c.tredicesima_riepilogo(2025)
    assert r["totale"] == c.tredicesima(2025)
    assert r["in_busta"] == r["totale"] and r["pagata"] == 0 and r["da_pagare"] == r["totale"]
    assert [m["mese"] for m in r["mesi"]] == list(range(3, 13))
    rep = report.genera(c, "tredicesima", date(2025, 1, 1), date(2025, 12, 31), "mese")
    assert len(rep["tabelle"][0]["righe"]) == 10


def test_firma_nei_pdf(store):
    import base64
    import io

    import exports
    from PIL import Image as PILImage
    buf = io.BytesIO()
    PILImage.new("RGB", (300, 100), "white").save(buf, "PNG")
    c = calc(store)
    senza = exports.pdf_cedolino(c, 2026, 11)
    assert b"/Subtype /Image" not in senza
    store.set_firma("image/png", base64.b64encode(buf.getvalue()).decode())
    assert store.backup()["firma"]["mime"] == "image/png"
    c = calc(store)
    assert b"/Subtype /Image" in exports.pdf_cedolino(c, 2026, 11)
    assert b"/Subtype /Image" in exports.pdf_anno(c, 2026)
    r = report.genera(c, "dichiarazione", date(2025, 1, 1), date(2025, 12, 31))
    assert b"/Subtype /Image" in exports.pdf_report(c, r)
    store.save_settings({"firma_automatica": False})
    assert b"/Subtype /Image" not in exports.pdf_cedolino(calc(store), 2026, 11)


def test_pdf_cedolino_solo_tredicesima_e_anticipo_tfr(store):
    import exports
    c = calc(store)
    ced = c.cedolino(2025, 12)
    ch13 = [x["chiave"] for x in ced["non_soggette"] if x["codice"] == "13A"]
    altre = [x["chiave"] for x in ced["righe"]]
    assert ch13 and altre
    solo = exports._filtra_cedolino(ced, ch13)
    assert solo["sottotitolo"] == "Tredicesima" and not solo["righe"] and solo["trattenuta_inps"] == 0
    assert solo["netto"] == pytest.approx(c.tredicesima(2025))
    stip = exports._filtra_cedolino(ced, altre)
    assert stip["sottotitolo"] == "Stipendio"
    assert stip["netto"] == pytest.approx(ced["netto"] - c.tredicesima(2025), abs=0.01)
    assert exports.pdf_cedolino(c, 2025, 12, ch13)[:4] == b"%PDF"
    eid = store.insert("extra", {"lavoratore_id": store.lid, "anno": 2026, "mese": 3, "tipo": "tfr_anticipo",
                                 "importo": 100, "descrizione": "Anticipo TFR"})
    a = calc(store).anticipo_tfr(eid)
    assert a["precedenti"] == 0 and a["fondo_dopo"] == pytest.approx(a["fondo_prima"] - 100)
    assert a["limite_70"] == pytest.approx(a["fondo_prima"] * 0.7, abs=0.01)
    assert exports.pdf_anticipo_tfr(calc(store), eid)[:4] == b"%PDF"
