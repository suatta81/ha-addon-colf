"""Archivio SQLite (in /data nell'add-on)."""
import copy
import json
import sqlite3
import threading

from defaults import DEFAULT_SETTINGS

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS lavoratori (
    id INTEGER PRIMARY KEY, nome TEXT, cognome TEXT, cf TEXT, indirizzo TEXT,
    data_assunzione TEXT, data_cessazione TEXT, livello TEXT, mansione TEXT,
    ore_settimanali REAL, orario TEXT, patrono TEXT DEFAULT '06-29', nome_patrono TEXT DEFAULT 'Santi Pietro e Paolo',
    note TEXT, attivo INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS paghe (
    id INTEGER PRIMARY KEY, lavoratore_id INTEGER, dal TEXT, paga_oraria REAL,
    paga_base REAL, superminimo REAL, netto_fisso REAL, nota TEXT);
CREATE TABLE IF NOT EXISTS voci (
    id INTEGER PRIMARY KEY, lavoratore_id INTEGER, data TEXT, tipo TEXT, ore REAL, nota TEXT,
    UNIQUE(lavoratore_id, data, tipo));
CREATE TABLE IF NOT EXISTS extra (
    id INTEGER PRIMARY KEY, lavoratore_id INTEGER, anno INTEGER, mese INTEGER, tipo TEXT,
    descrizione TEXT, importo REAL);
CREATE TABLE IF NOT EXISTS pagamenti (
    id INTEGER PRIMARY KEY, lavoratore_id INTEGER, data TEXT, tipo TEXT, riferimento TEXT,
    importo REAL, nota TEXT);
CREATE TABLE IF NOT EXISTS rettifiche (
    id INTEGER PRIMARY KEY, lavoratore_id INTEGER, data TEXT, tipo TEXT, valore REAL, nota TEXT);
"""

TABELLE = ["lavoratori", "paghe", "voci", "extra", "pagamenti", "rettifiche"]
CAMPI = {
    "lavoratori": ["nome", "cognome", "cf", "indirizzo", "data_assunzione", "data_cessazione", "livello",
                   "mansione", "ore_settimanali", "orario", "patrono", "nome_patrono", "note", "attivo"],
    "paghe": ["lavoratore_id", "dal", "paga_oraria", "paga_base", "superminimo", "netto_fisso", "nota"],
    "voci": ["lavoratore_id", "data", "tipo", "ore", "nota"],
    "extra": ["lavoratore_id", "anno", "mese", "tipo", "descrizione", "importo"],
    "pagamenti": ["lavoratore_id", "data", "tipo", "riferimento", "importo", "nota", "voci", "rif_bonifico"],
    "rettifiche": ["lavoratore_id", "data", "tipo", "valore", "nota", "data_pagamento", "rif_bonifico"],
}

# Colonne aggiunte dopo la 1.0: migrazione automatica dei database esistenti
MIGRAZIONI = [("pagamenti", "voci", "TEXT"), ("pagamenti", "rif_bonifico", "TEXT"),
              ("rettifiche", "data_pagamento", "TEXT"), ("rettifiche", "rif_bonifico", "TEXT")]


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        for tab, col, tipo in MIGRAZIONI:
            if col not in {r["name"] for r in self.db.execute(f"PRAGMA table_info({tab})")}:
                self.db.execute(f"ALTER TABLE {tab} ADD COLUMN {col} {tipo}")
        self.db.commit()

    # --- impostazioni -------------------------------------------------
    def settings(self) -> dict:
        s = copy.deepcopy(DEFAULT_SETTINGS)
        row = self.db.execute("SELECT v FROM meta WHERE k='settings'").fetchone()
        if row:
            saved = json.loads(row["v"])
            for k, v in saved.items():
                if isinstance(v, dict) and isinstance(s.get(k), dict) and k == "inps_tabelle":
                    s[k].update(v)
                else:
                    s[k] = v
        # la tabella 2025 fornita fino alla 1.3 riportava i valori del 2024: corretta se mai modificata
        t25 = s["inps_tabelle"].get("2025", {})
        if t25.get("fasce") == [[9.40, 1.69, 0.42], [11.44, 1.91, 0.48], [None, 2.33, 0.58]]:
            s["inps_tabelle"]["2025"] = copy.deepcopy(DEFAULT_SETTINGS["inps_tabelle"]["2025"])
        return s

    def save_settings(self, data: dict):
        cur = self.settings()
        cur.update({k: v for k, v in data.items() if k in DEFAULT_SETTINGS})
        self.set_meta("settings", json.dumps(cur))
        return cur

    def get_meta(self, k, default=None):
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return row["v"] if row else default

    def set_meta(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", (k, v))
            self.db.commit()

    def precompilato(self) -> dict:
        """{id lavoratore: ultimo giorno già precompilato}: oltre quella data i giorni svuotati restano vuoti."""
        return json.loads(self.get_meta("precompilato", "{}"))

    def set_precompilato(self, lid, data_iso):
        p = self.precompilato()
        p[str(lid)] = data_iso
        self.set_meta("precompilato", json.dumps(p))

    # --- CRUD generico -------------------------------------------------
    def rows(self, table, where="", params=()):
        q = f"SELECT * FROM {table}" + (f" WHERE {where}" if where else "")
        return [dict(r) for r in self.db.execute(q, params).fetchall()]

    def get(self, table, rid):
        r = self.db.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
        return dict(r) if r else None

    def insert(self, table, data):
        cols = [c for c in CAMPI[table] if c in data]
        with self.lock:
            cur = self.db.execute(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [data[c] for c in cols])
            self.db.commit()
            return cur.lastrowid

    def update(self, table, rid, data):
        cols = [c for c in CAMPI[table] if c in data]
        if not cols:
            return
        with self.lock:
            self.db.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE id=?",
                            [data[c] for c in cols] + [rid])
            self.db.commit()

    def delete(self, table, rid):
        with self.lock:
            self.db.execute(f"DELETE FROM {table} WHERE id=?", (rid,))
            if table == "lavoratori":
                for t in TABELLE[1:]:
                    self.db.execute(f"DELETE FROM {t} WHERE lavoratore_id=?", (rid,))
            self.db.commit()

    # --- voci calendario ----------------------------------------------
    def set_voci_giorno(self, lid, data, voci: dict):
        """voci: {tipo: ore} — sostituisce tutte le voci del giorno. ore None/0 = rimuovi."""
        with self.lock:
            self.db.execute("DELETE FROM voci WHERE lavoratore_id=? AND data=?", (lid, data))
            for tipo, v in voci.items():
                ore = v.get("ore") if isinstance(v, dict) else v
                nota = v.get("nota") if isinstance(v, dict) else None
                if tipo == "festivita_esclusa" and ore:
                    ore = 0
                elif not ore:
                    continue
                self.db.execute("INSERT INTO voci(lavoratore_id, data, tipo, ore, nota) VALUES (?,?,?,?,?)",
                                (lid, data, tipo, float(ore), nota))
            self.db.commit()

    # --- firma del datore (immagine PNG/JPG in base64) --------------------
    def firma(self) -> dict | None:
        v = self.get_meta("firma", "")
        return json.loads(v) if v else None

    def set_firma(self, mime: str | None, b64: str | None):
        self.set_meta("firma", json.dumps({"mime": mime, "b64": b64}) if b64 else "")

    # --- backup ---------------------------------------------------------
    def backup(self) -> dict:
        out = {"versione": 1, "settings": self.settings(), "precompilato": self.precompilato(), "firma": self.firma()}
        for t in TABELLE:
            out[t] = self.rows(t)
        return out

    def restore(self, data: dict):
        with self.lock:
            for t in TABELLE:
                self.db.execute(f"DELETE FROM {t}")
                for r in data.get(t, []):
                    cols = ["id"] + [c for c in CAMPI[t] if c in r]
                    self.db.execute(f"INSERT INTO {t} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                                    [r.get(c) for c in cols])
            self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('precompilato', ?)",
                            (json.dumps(data.get("precompilato", {})),))
            if "firma" in data:
                f = data["firma"]
                self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('firma', ?)", (json.dumps(f) if f else "",))
            if "settings" in data:
                self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('settings', ?)",
                                (json.dumps(data["settings"]),))
            self.db.commit()
