"""Integrazione con Home Assistant tramite Supervisor: sensori e notifiche."""
import json
import logging
import os
import re
import threading
import time
import urllib.request
from datetime import date, datetime, timedelta

from engine import MESI, Calcolo, precompila

log = logging.getLogger("colf.ha")
TOKEN = os.environ.get("SUPERVISOR_TOKEN")
API = "http://supervisor/core/api"


def disponibile():
    return bool(TOKEN)


def _post(path, data):
    if not TOKEN:
        return
    req = urllib.request.Request(API + path, data=json.dumps(data).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:  # noqa: BLE001
        log.warning("Chiamata HA %s fallita: %s", path, e)


def slug(w):
    return re.sub(r"[^a-z0-9]+", "_", f"{w.get('nome', '')}_{w.get('cognome', '')}".lower()).strip("_") or f"w{w['id']}"


def _sensore(eid, stato, nome, unita=None, icona=None, classe=None, attr=None):
    a = {"friendly_name": nome}
    if unita:
        a["unit_of_measurement"] = unita
    if icona:
        a["icon"] = icona
    if classe:
        a["device_class"] = classe
        if classe == "monetary":
            a["state_class"] = "total"
    a.update(attr or {})
    _post(f"/states/sensor.{eid}", {"state": stato, "attributes": a})


def aggiorna_sensori(store):
    s = store.settings()
    if not s["mod_sensori"]:
        return
    for w in store.rows("lavoratori", "attivo=1"):
        precompila(store, w["id"])
        c = Calcolo(store, w["id"])
        p = c.panoramica()
        n = f"Colf {w.get('nome') or ''}".strip()
        sl = f"colf_{slug(w)}"
        _sensore(f"{sl}_da_pagare", p["saldo"]["totale"], f"{n} arretrati da pagare", "€", "mdi:cash-clock", "monetary",
                 {"mesi": [m["titolo"] for m in p["saldo"]["mesi"]]})
        mc = p["mese_corrente"]
        if mc:
            _sensore(f"{sl}_mese_corrente", mc["netto"], f"{n} netto {mc['titolo']}", "€", "mdi:cash", "monetary",
                     {"ore_lavorate": mc["ore_lavorate"], "scadenza": mc["scadenza_pagamento"]})
            _sensore(f"{sl}_ore_mese", mc["ore_lavorate"], f"{n} ore lavorate {mc['titolo']}", "h", "mdi:clock-outline")
        _sensore(f"{sl}_ferie_residue", p["ferie_residue"], f"{n} ferie residue", "h", "mdi:beach",
                 attr={"settimane": p["ferie_settimane"]})
        if "tredicesima" in p:
            _sensore(f"{sl}_tredicesima", p["tredicesima"]["maturata"], f"{n} tredicesima maturata", "€",
                     "mdi:gift-outline", "monetary", {"totale_anno": p["tredicesima"]["totale_anno"]})
        if "tfr" in p:
            _sensore(f"{sl}_tfr", p["tfr"]["fondo"], f"{n} TFR maturato", "€", "mdi:piggy-bank-outline", "monetary")
        if "inps_da_pagare" in p:
            q = p["inps_da_pagare"][0] if p["inps_da_pagare"] else None
            _sensore(f"{sl}_inps", q["totale"] - q["pagato"] if q else 0, f"{n} contributi INPS da pagare", "€",
                     "mdi:bank-outline", "monetary",
                     {"trimestre": q["riferimento"] if q else None, "scadenza": q["scadenza"] if q else None})


def notifica(store, titolo, messaggio):
    s = store.settings()
    svc = (s.get("notify_service") or "").strip()
    if svc:
        dominio, _, nome = svc.partition(".")
        if not nome:
            dominio, nome = "notify", dominio
        _post(f"/services/{dominio}/{nome}", {"title": titolo, "message": messaggio})
    else:
        _post("/services/persistent_notification/create",
              {"title": titolo, "message": messaggio, "notification_id": f"colf_{abs(hash(titolo)) % 10**8}"})


def _una_volta(store, chiave, titolo, messaggio):
    inviate = json.loads(store.get_meta("notifiche_inviate", "[]"))
    if chiave in inviate:
        return
    notifica(store, titolo, messaggio)
    inviate = (inviate + [chiave])[-300:]
    store.set_meta("notifiche_inviate", json.dumps(inviate))


def controlla_notifiche(store, oggi: date | None = None):
    s = store.settings()
    if not s["mod_notifiche"]:
        return
    oggi = oggi or date.today()
    for w in store.rows("lavoratori", "attivo=1"):
        c = Calcolo(store, w["id"], oggi)
        n = w.get("nome") or "colf"
        if s["notif_stipendio"]:
            a, m = (oggi.year - 1, 12) if oggi.month == 1 else (oggi.year, oggi.month - 1)
            ced = c.cedolino(a, m)
            if ced["da_pagare"] > 0.01:
                _una_volta(store, f"stip-{w['id']}-{a}-{m}", f"Stipendio {n} – {MESI[m]} {a}",
                           f"Da pagare € {ced['da_pagare']:.2f} entro il "
                           f"{date.fromisoformat(ced['scadenza_pagamento']):%d/%m/%Y}.")
                if oggi.day >= int(s["giorno_pagamento"]):
                    _una_volta(store, f"stip-scad-{w['id']}-{a}-{m}", f"Stipendio {n} in scadenza",
                               f"Lo stipendio di {MESI[m]} ({ced['da_pagare']:.2f} €) risulta ancora da pagare.")
        if s["notif_tredicesima"] and s["mod_tredicesima"] and oggi.month == 12 and oggi.day >= 10:
            _una_volta(store, f"13a-{w['id']}-{oggi.year}", f"Tredicesima {n}",
                       f"Tredicesima {oggi.year}: € {c.tredicesima(oggi.year):.2f}, da pagare entro Natale.")
        if s["notif_inps"] and (s["mod_inps"] or s["mod_cassa_colf"]):
            for y in (oggi.year - 1, oggi.year):
                for q in c.inps_trimestri(y):
                    giorni = (date.fromisoformat(q["scadenza"]) - oggi).days
                    if q["chiuso"] and q["pagato"] < q["totale"] - 0.01 and giorni <= s["inps_giorni_preavviso"] \
                            and giorni >= -60:
                        _una_volta(store, f"inps-{w['id']}-{q['riferimento']}", f"Contributi INPS {n} {q['riferimento']}",
                                   f"Da versare € {q['totale'] - q['pagato']:.2f} entro il "
                                   f"{date.fromisoformat(q['scadenza']):%d/%m/%Y} (Portale Pagamenti INPS).")
        if s.get("notif_dichiarazione") and s.get("mod_report") and s.get("report_dichiarazione"):
            try:
                mm, gg = (int(x) for x in str(s.get("dichiarazione_promemoria") or "03-16").split("-"))
                giorno = date(oggi.year, mm, gg)
            except ValueError:
                giorno = date(oggi.year, 3, 16)
            if giorno <= oggi <= giorno + timedelta(days=30) and c.in_servizio_mese(oggi.year - 1, 12):
                _una_volta(store, f"dich-{w['id']}-{oggi.year - 1}", f"Dichiarazione compensi {n} {oggi.year - 1}",
                           f"Consegna a {n} la dichiarazione dei compensi {oggi.year - 1} (Colf → Report → "
                           f"Dichiarazione annuale, PDF): le serve per la dichiarazione dei redditi.")
        if s["notif_ferie"] and oggi.month == 11:
            f = c.ferie()
            if f["residuo"] > f["ore_annue"] / 2:
                _una_volta(store, f"ferie-{w['id']}-{oggi.year}", f"Ferie {n}",
                           f"Ha ancora {f['residuo']:.1f} ore di ferie: pianificale prima di fine anno.")


def avvia(store):
    if not TOKEN:
        log.info("SUPERVISOR_TOKEN assente: sensori e notifiche disattivati (modalità sviluppo)")
        return

    def ciclo():
        ultimo_giorno = None
        while True:
            try:
                aggiorna_sensori(store)
                s = store.settings()
                ora = datetime.now()
                if ora.hour >= int(s["notifica_ora"]) and ultimo_giorno != ora.date():
                    controlla_notifiche(store)
                    ultimo_giorno = ora.date()
            except Exception:  # noqa: BLE001
                log.exception("Errore nel ciclo HA")
            time.sleep(600)

    threading.Thread(target=ciclo, daemon=True).start()
