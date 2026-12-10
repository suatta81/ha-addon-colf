"""Server web dell'add-on (interfaccia via Ingress di Home Assistant)."""
import base64
import binascii
import json
import logging
import os
import threading
from datetime import date

from flask import Flask, Response, jsonify, request, send_from_directory

import exports
import report
import ha
from defaults import DEFAULT_SETTINGS, TIPI_EXTRA, TIPI_VOCE
from engine import MESI, Calcolo, precompila
from store import Store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
DATA = os.environ.get("COLF_DATA", "/data")
os.makedirs(DATA, exist_ok=True)
store = Store(os.path.join(DATA, "colf.db"))
app = Flask(__name__, static_folder="static", static_url_path="")
OGGI = os.environ.get("COLF_OGGI")  # solo per test: data fissa AAAA-MM-GG


def oggi():
    return date.fromisoformat(OGGI) if OGGI else date.today()


def calc(lid):
    precompila(store, lid, oggi())
    return Calcolo(store, lid, oggi())


def dopo_modifica():
    if ha.disponibile():
        threading.Thread(target=ha.aggiorna_sensori, args=(store,), daemon=True).start()


def opzioni_addon():
    """Opzioni della scheda Configurazione dell'add-on (scritte dal Supervisor in /data/options.json)."""
    try:
        with open(os.path.join(DATA, "options.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _norm(lista):
    return {str(x).strip().lower() for x in (lista or []) if str(x).strip()}


def utente_corrente():
    """Utente Home Assistant che apre il pannello (header inviati dal proxy Ingress)."""
    nome = request.headers.get("X-Remote-User-Name", "")
    visual = request.headers.get("X-Remote-User-Display-Name", "")
    uid = request.headers.get("X-Remote-User-Id", "")
    if not (nome or visual or uid):
        return None
    return {"id": uid, "nome": nome, "visualizzato": visual}


def permessi():
    """(consentito, sola_lettura) per l'utente della richiesta."""
    opz = opzioni_addon()
    consentiti, sola = _norm(opz.get("utenti_consentiti")), _norm(opz.get("utenti_sola_lettura"))
    u = utente_corrente()
    if u is None:                       # nessun header: sviluppo locale o accesso diretto
        return True, False
    chiavi = {v.strip().lower() for v in u.values() if v}
    consentito = not consentiti or bool(chiavi & consentiti) or bool(chiavi & sola)
    return consentito, bool(chiavi & sola)


PAGINA_NEGATA = """<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Colf</title>
<style>body{font:16px system-ui,sans-serif;display:flex;align-items:center;justify-content:center;min-height:90vh;
margin:0;color:#444;text-align:center;padding:20px}@media(prefers-color-scheme:dark){body{background:#111418;color:#ccc}}</style>
</head><body><div><h2>Accesso non consentito</h2><p>Il tuo utente (%s) non è abilitato ad aprire Colf.<br>
Chiedi all'amministratore di aggiungerlo in Impostazioni → App → Colf → Configurazione.</p></div></body></html>"""


@app.before_request
def solo_ingress():
    # Nell'add-on accetta solo il proxy Ingress di Home Assistant (utente già autenticato)
    if ha.disponibile() and request.remote_addr not in ("172.30.32.2", "127.0.0.1"):
        return jsonify({"errore": "accesso consentito solo da Home Assistant"}), 403
    consentito, sola_lettura = permessi()
    if not consentito:
        u = utente_corrente() or {}
        if request.path.startswith("/api/"):
            return jsonify({"errore": "utente non abilitato ad aprire Colf"}), 403
        from html import escape
        return Response(PAGINA_NEGATA % escape(u.get("visualizzato") or u.get("nome") or "?"),
                        status=403, mimetype="text/html")
    if sola_lettura and request.method not in ("GET", "HEAD", "OPTIONS"):
        return jsonify({"errore": "utente in sola lettura: modifiche non consentite"}), 403


@app.after_request
def no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    if request.method in ("POST", "PUT", "DELETE") and resp.status_code < 400:
        dopo_modifica()
    return resp


@app.errorhandler(Exception)
def errore(e):
    logging.exception("Errore")
    code = getattr(e, "code", 500)
    return jsonify({"errore": str(e)}), code if isinstance(code, int) else 500


# ----------------------------------------------------------------- pagine
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/meta")
def meta():
    return jsonify({"tipi_voce": TIPI_VOCE, "tipi_extra": TIPI_EXTRA, "mesi": MESI, "oggi": oggi().isoformat(),
                    "ha": ha.disponibile(), "default": DEFAULT_SETTINGS,
                    "utente": utente_corrente(), "sola_lettura": permessi()[1], "firma": bool(store.firma())})


# ---------------------------------------------------------- impostazioni
@app.get("/api/impostazioni")
def get_settings():
    return jsonify(store.settings())


@app.put("/api/impostazioni")
def put_settings():
    return jsonify(store.save_settings(request.get_json()))


# ----------------------------------------------------------------- firma
FIRMA_MAX = 1_500_000  # byte


@app.get("/api/firma")
def get_firma():
    f = store.firma()
    if not f:
        return jsonify({"errore": "nessuna firma caricata"}), 404
    return Response(base64.b64decode(f["b64"]), mimetype=f["mime"], headers={"Cache-Control": "no-store"})


@app.put("/api/firma")
def put_firma():
    dati = request.get_json(silent=True) or {}
    try:
        raw = base64.b64decode(str(dati.get("b64", "")).split(",")[-1], validate=True)
    except (ValueError, binascii.Error):
        return jsonify({"errore": "file non valido"}), 400
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    elif raw[:3] == b"\xff\xd8\xff":
        mime = "image/jpeg"
    else:
        return jsonify({"errore": "serve un'immagine PNG o JPG"}), 400
    if len(raw) > FIRMA_MAX:
        return jsonify({"errore": "immagine troppo grande (max 1,5 MB)"}), 400
    store.set_firma(mime, base64.b64encode(raw).decode())
    return jsonify({"ok": True, "mime": mime})


@app.delete("/api/firma")
def del_firma():
    store.set_firma(None, None)
    return jsonify({"ok": True})


# ------------------------------------------------------------- lavoratori
@app.get("/api/lavoratori")
def lavoratori():
    return jsonify(store.rows("lavoratori"))


@app.post("/api/lavoratori")
def nuovo_lavoratore():
    d = request.get_json()
    d.setdefault("orario", "{}")
    if isinstance(d["orario"], dict):
        d["orario"] = json.dumps(d["orario"])
    lid = store.insert("lavoratori", d)
    if d.get("paga_oraria"):
        store.insert("paghe", {"lavoratore_id": lid, "dal": d.get("data_assunzione"), "paga_oraria": d["paga_oraria"]})
    return jsonify({"id": lid})


@app.put("/api/lavoratori/<int:lid>")
def mod_lavoratore(lid):
    d = request.get_json()
    if isinstance(d.get("orario"), dict):
        d["orario"] = json.dumps(d["orario"])
    store.update("lavoratori", lid, d)
    return jsonify(store.get("lavoratori", lid))


@app.delete("/api/lavoratori/<int:lid>")
def del_lavoratore(lid):
    store.delete("lavoratori", lid)
    return jsonify({"ok": True})


# --------------------------------------- tabelle figlie (paghe, extra, ...)
FIGLIE = {"paghe": "dal", "extra": "anno, mese", "pagamenti": "data", "rettifiche": "data"}


@app.get("/api/lavoratori/<int:lid>/<tab>")
def lista(lid, tab):
    if tab not in FIGLIE:
        return jsonify({"errore": "tabella sconosciuta"}), 404
    return jsonify(store.rows(tab, f"lavoratore_id=? ORDER BY {FIGLIE[tab]}", (lid,)))


@app.post("/api/lavoratori/<int:lid>/<tab>")
def aggiungi(lid, tab):
    if tab not in FIGLIE:
        return jsonify({"errore": "tabella sconosciuta"}), 404
    d = request.get_json()
    d["lavoratore_id"] = lid
    if isinstance(d.get("voci"), list):
        d["voci"] = json.dumps(d["voci"])
    return jsonify({"id": store.insert(tab, d)})


@app.put("/api/<tab>/<int:rid>")
def modifica(tab, rid):
    if tab not in FIGLIE:
        return jsonify({"errore": "tabella sconosciuta"}), 404
    d = request.get_json()
    if isinstance(d.get("voci"), list):
        d["voci"] = json.dumps(d["voci"])
    store.update(tab, rid, d)
    return jsonify(store.get(tab, rid))


@app.delete("/api/<tab>/<int:rid>")
def elimina(tab, rid):
    if tab not in FIGLIE:
        return jsonify({"errore": "tabella sconosciuta"}), 404
    store.delete(tab, rid)
    return jsonify({"ok": True})


# -------------------------------------------------------------- calendario
@app.get("/api/lavoratori/<int:lid>/calendario")
def calendario(lid):
    a, m = int(request.args["anno"]), int(request.args["mese"])
    c = calc(lid)
    giorni = []
    for g in c.giorni_mese(a, m):
        giorni.append({"data": g.isoformat(), "voci": c.voci.get(g, {}), "nota": c.note.get(g),
                       "festivita": c.nome_festivita(g), "previste": c.orario.get(g.weekday(), 0),
                       "in_servizio": c.in_servizio(g)})
    ced = c.cedolino(a, m) if c.in_servizio_mese(a, m) else None
    return jsonify({"giorni": giorni, "cedolino": ced})


@app.put("/api/lavoratori/<int:lid>/giorno/<data>")
def set_giorno(lid, data):
    store.set_voci_giorno(lid, data, request.get_json() or {})
    return jsonify({"ok": True})


@app.post("/api/lavoratori/<int:lid>/compila")
def compila(lid):
    """Compila il mese con l'orario contrattuale (salta festività e giorni già compilati)."""
    d = request.get_json()
    c = calc(lid)
    n = 0
    for g in c.giorni_mese(int(d["anno"]), int(d["mese"])):
        ore = c.orario.get(g.weekday(), 0)
        if not ore or not c.in_servizio(g) or c.nome_festivita(g):
            continue
        if c.voci.get(g) and not d.get("sovrascrivi"):
            continue
        store.set_voci_giorno(lid, g.isoformat(), {"lavoro": ore})
        n += 1
    return jsonify({"compilati": n})


# --------------------------------------------------------------- calcoli
@app.get("/api/lavoratori/<int:lid>/panoramica")
def panoramica(lid):
    return jsonify(calc(lid).panoramica())


@app.get("/api/lavoratori/<int:lid>/cedolino")
def cedolino(lid):
    return jsonify(calc(lid).cedolino(int(request.args["anno"]), int(request.args["mese"])))


@app.get("/api/lavoratori/<int:lid>/anno")
def anno(lid):
    c = calc(lid)
    a = int(request.args["anno"])
    fine = date(a, 12, 31) if a < c.oggi.year else None
    out = c.anno(a)
    out["ferie"] = c.ferie_anno(a, fine)
    if c.s["mod_tfr"]:
        out["tfr"] = c.tfr(fine)
    return jsonify(out)


@app.get("/api/lavoratori/<int:lid>/tfr")
def tfr_riepilogo(lid):
    return jsonify(calc(lid).tfr_riepilogo())


@app.get("/api/lavoratori/<int:lid>/tredicesima")
def tredicesima_riepilogo(lid):
    c = calc(lid)
    return jsonify(c.tredicesima_riepilogo(int(request.args.get("anno") or c.oggi.year)))


# ----------------------------------------------------------------- export
def _file(dati, nome, tipo):
    return Response(dati, mimetype=tipo, headers={"Content-Disposition": f'attachment; filename="{nome}"'})


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.get("/api/lavoratori/<int:lid>/export/<cosa>.<fmt>")
def export(lid, cosa, fmt):
    c = calc(lid)
    nome = (c.w.get("cognome") or "colf").replace(" ", "_")
    if cosa == "anticipo_tfr" and fmt == "pdf":
        try:
            pdf = exports.pdf_anticipo_tfr(c, int(request.args["id"]))
        except KeyError:
            return jsonify({"errore": "anticipo non trovato"}), 404
        e = next(x for x in c.extra if x["id"] == int(request.args["id"]))
        return _file(pdf, f"Anticipo_TFR_{nome}_{e['anno']}-{e['mese']:02d}.pdf", "application/pdf")
    a = int(request.args["anno"])
    if cosa == "cedolino":
        m = int(request.args["mese"])
        base = f"Cedolino_{nome}_{a}-{m:02d}"
        voci = [v for v in (request.args.get("voci") or "").split(",") if v]
        if fmt == "pdf":
            if voci:
                tipo = "Tredicesima" if all(v.startswith("13A|") for v in voci) else "parziale"
                return _file(exports.pdf_cedolino(c, a, m, voci), f"{base}_{tipo}.pdf", "application/pdf")
            return _file(exports.pdf_cedolino(c, a, m), base + ".pdf", "application/pdf")
        return _file(exports.xlsx_cedolino(c, a, m), base + ".xlsx", XLSX)
    base = f"Riepilogo_{nome}_{a}"
    if fmt == "pdf":
        return _file(exports.pdf_anno(c, a), base + ".pdf", "application/pdf")
    return _file(exports.xlsx_anno(c, a), base + ".xlsx", XLSX)


# ----------------------------------------------------------------- report
@app.get("/api/lavoratori/<int:lid>/report/<tipo>")
def get_report(lid, tipo):
    s = store.settings()
    if not s.get("mod_report") or not s.get(f"report_{tipo}", False):
        return jsonify({"errore": "report non attivo (Impostazioni → Funzioni)"}), 404
    c = calc(lid)
    try:
        dal = date.fromisoformat(request.args.get("dal") or c.assunzione.isoformat())
        al = date.fromisoformat(request.args.get("al") or oggi().isoformat())
    except ValueError:
        return jsonify({"errore": "data non valida"}), 400
    if al < dal:
        dal, al = al, dal
    rep = report.genera(c, tipo, dal, al, request.args.get("raggruppa") or None)
    fmt = request.args.get("formato")
    if not fmt:
        return jsonify(rep)
    if fmt not in ("xlsx", "csv", "pdf"):
        return jsonify({"errore": "formato non supportato"}), 400
    nome = (c.w.get("cognome") or "colf").replace(" ", "_")
    base = f"{rep['titolo'].replace(' ', '_')}_{nome}_{dal.isoformat()}_{al.isoformat()}"
    if fmt == "pdf":
        return _file(exports.pdf_report(c, rep), base + ".pdf", "application/pdf")
    if fmt == "csv":
        return _file(exports.csv_report(rep), base + ".csv", "text/csv")
    return _file(exports.xlsx_report(c, rep), base + ".xlsx", XLSX)


# ----------------------------------------------------------------- backup
@app.get("/api/backup")
def backup():
    return _file(json.dumps(store.backup(), ensure_ascii=False, indent=1), f"colf_backup_{oggi()}.json",
                 "application/json")


@app.post("/api/ripristina")
def ripristina():
    f = request.files.get("file")
    dati = json.load(f) if f else request.get_json()
    store.restore(dati)
    return jsonify({"ok": True, "lavoratori": len(dati.get("lavoratori", []))})


@app.post("/api/notifica-test")
def notifica_test():
    if not ha.disponibile():
        return jsonify({"errore": "Home Assistant non raggiungibile (modalità sviluppo)"}), 400
    ha.notifica(store, "Colf – prova", "Le notifiche funzionano.")
    return jsonify({"ok": True})


if __name__ == "__main__":
    ha.avvia(store)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8099)), threaded=True)
