"""Motore di calcolo: cedolino, ferie, tredicesima, TFR, INPS (CCNL lavoro domestico)."""
import calendar
import json
from collections import defaultdict
from datetime import date, timedelta

from festivita import festivita_anno

MESI = ["", "Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto",
        "Settembre", "Ottobre", "Novembre", "Dicembre"]
GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def r2(x):
    return round(x + 1e-9, 2)


def d(s):
    return date.fromisoformat(s) if isinstance(s, str) else s


def mesi_tra(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)


class Calcolo:
    """Calcoli per un lavoratore. Costruire una nuova istanza dopo ogni modifica ai dati."""

    def __init__(self, store, lid, oggi: date | None = None):
        self.store = store
        self.s = store.settings()
        self.w = store.get("lavoratori", lid)
        if not self.w:
            raise KeyError("lavoratore inesistente")
        self.lid = lid
        self.oggi = oggi or date.today()
        self.assunzione = d(self.w["data_assunzione"])
        self.cessazione = d(self.w["data_cessazione"]) if self.w.get("data_cessazione") else None
        self.ore_sett = float(self.w.get("ore_settimanali") or 0)
        self.orario = {int(k): float(v or 0) for k, v in json.loads(self.w.get("orario") or "{}").items()}
        self.paghe = sorted(store.rows("paghe", "lavoratore_id=?", (lid,)), key=lambda p: p["dal"])
        self.voci = defaultdict(dict)  # date -> {tipo: ore}
        self.note = {}
        for v in store.rows("voci", "lavoratore_id=?", (lid,)):
            self.voci[d(v["data"])][v["tipo"]] = v["ore"] or 0
            if v.get("nota"):
                self.note[d(v["data"])] = v["nota"]
        self.extra = store.rows("extra", "lavoratore_id=?", (lid,))
        self.pagamenti = store.rows("pagamenti", "lavoratore_id=?", (lid,))
        self.rettifiche = store.rows("rettifiche", "lavoratore_id=?", (lid,))
        self._fest = {}
        self._cache_mese = {}

    # ------------------------------------------------------------------ base
    def in_servizio(self, g: date) -> bool:
        return g >= self.assunzione and (self.cessazione is None or g <= self.cessazione)

    def paga(self, g: date) -> dict:
        valida = None
        for p in self.paghe:
            if d(p["dal"]) <= g:
                valida = p
        valida = valida or (self.paghe[0] if self.paghe else None)
        if not valida:
            return {"paga_oraria": 0.0, "netto_fisso": None}
        return valida

    def festivita(self, anno) -> dict:
        if anno not in self._fest:
            self._fest[anno] = dict(festivita_anno(anno, self.w.get("patrono") or "",
                                                   self.w.get("nome_patrono") or "", self.s["festa_4_ottobre"]))
        return self._fest[anno]

    def nome_festivita(self, g: date):
        return self.festivita(g.year).get(g)

    def giorno_festivo(self, g: date) -> bool:
        return g in self.festivita(g.year) or (self.s["domenica_maggiorata"] and g.weekday() == 6)

    def ore_festivita(self):
        return self.ore_sett / 6

    def giorni_mese(self, anno, mese):
        return [date(anno, mese, i) for i in range(1, calendar.monthrange(anno, mese)[1] + 1)]

    def ore_previste_mese(self, anno, mese):
        return sum(self.orario.get(g.weekday(), 0) for g in self.giorni_mese(anno, mese) if self.in_servizio(g))

    # ------------------------------------------------------- maturazione mese
    def mese_matura(self, anno, mese) -> tuple[bool, str]:
        """Il mese matura ferie/13a/TFR? (>= 15 giorni di servizio e non per lo più non retribuito)."""
        giorni = [g for g in self.giorni_mese(anno, mese) if self.in_servizio(g)]
        if len(giorni) < 15:
            return False, "meno di 15 giorni di servizio"
        if self.s["sospendi_maturazione_non_retribuito"]:
            previste = self.ore_previste_mese(anno, mese)
            non_retr = sum(self.voci[g].get("non_retribuito", 0) for g in giorni)
            if previste and non_retr >= previste / 2:
                return False, "assenza non retribuita per almeno metà del mese"
        return True, ""

    def rateo_tredicesima(self, anno, mese):
        ok, _ = self.mese_matura(anno, mese)
        if not ok:
            return 0.0
        p = self.paga(date(anno, mese, 15))["paga_oraria"]
        return p * self.ore_sett * 52 / 12 / 12

    def tredicesima(self, anno, fino_mese=12) -> float:
        if not self.s["mod_tredicesima"]:
            return 0.0
        base = sum(self.rateo_tredicesima(anno, m) for m in range(1, fino_mese + 1))
        rett = sum(r["valore"] or 0 for r in self.rettifiche
                   if r["tipo"] == "tredicesima" and d(r["data"]).year == anno and d(r["data"]).month <= fino_mese)
        return r2(base + rett)

    def ferie_maturate_mese(self, anno, mese):
        ok, _ = self.mese_matura(anno, mese)
        return self.ore_sett * self.s["ferie_giorni_annui"] / 6 / 12 if ok else 0.0

    # --------------------------------------------------------------- malattia
    def _malattia_pct(self) -> dict:
        """data -> percentuale pagata, secondo eventi, 50%/100% e tetto annuo per anzianità."""
        if hasattr(self, "_mal"):
            return self._mal
        out = {}
        date_mal = sorted(g for g, v in self.voci.items() if v.get("malattia"))
        eventi, cur = [], []
        for g in date_mal:
            if cur:
                lavorato = any(self.voci[x].get("lavoro") or self.voci[x].get("ferie")
                               for x in self.voci if cur[-1] < x < g)
                if lavorato or g.year != cur[0].year:
                    eventi.append(cur)
                    cur = []
            cur.append(g)
        if cur:
            eventi.append(cur)
        usati = defaultdict(int)
        for ev in eventi:
            inizio = ev[0]
            anz = mesi_tra(self.assunzione, inizio)
            tetto = 15
            for lim, gg in self.s["malattia_giorni"]:
                if lim is None or anz <= lim:
                    tetto = gg
                    break
            base = usati[inizio.year]
            for g in ev:
                idx = (g - inizio).days + 1
                if base + idx > tetto:
                    out[g] = 0
                elif idx <= 3:
                    out[g] = self.s["malattia_pct_primi3"]
                else:
                    out[g] = 100
            usati[inizio.year] = base + (ev[-1] - inizio).days + 1
        self._mal = out
        return out

    # --------------------------------------------------------------- INPS
    def tabella_inps(self, anno):
        tab = self.s["inps_tabelle"]
        anni = sorted(int(a) for a in tab)
        scelto = None
        for a in anni:
            if a <= anno:
                scelto = a
        scelto = scelto or anni[0]
        return tab[str(scelto)], scelto

    def contributo_inps(self, anno, paga_oraria):
        """(totale, quota lavoratore) per ora, solo INPS (senza Cassa Colf)."""
        tot = lav = 0.0
        if self.s["mod_inps"]:
            t, _ = self.tabella_inps(anno)
            if self.ore_sett > 24:
                tot, lav = t["oltre24"]
            else:
                effettiva = paga_oraria * (13 / 12 if self.s["mod_tredicesima"] else 1)
                for lim, c_tot, c_lav in t["fasce"]:
                    if lim is None or effettiva <= lim:
                        tot, lav = c_tot, c_lav
                        break
        return tot, lav

    def contributo_orario(self, anno, paga_oraria):
        """(totale, quota lavoratore) per ora, INPS + Cassa Colf secondo i moduli attivi."""
        tot, lav = self.contributo_inps(anno, paga_oraria)
        if self.s["mod_cassa_colf"]:
            tot += self.s["cassa_colf"]["totale"]
            lav += self.s["cassa_colf"]["lavoratore"]
        return tot, lav

    def ore_inps_settimane(self, anno, mese) -> list[tuple[date, float]]:
        """Ore da versare all'INPS come le conta l'INPS: settimane da domenica a sabato, ciascuna nel mese
        del suo sabato, con l'orario settimanale del contratto (ferie e festività comprese). Si tolgono le ore
        non retribuite della settimana e si aggiungono le ore pagate oltre l'orario."""
        sabati = [g for g in self.giorni_mese(anno, mese) if g.weekday() == 5]
        ces = self.cessazione
        if ces and (ces.year, ces.month) == (anno, mese):
            sab_ces = ces + timedelta(days=(5 - ces.weekday()) % 7)
            if sab_ces.month != mese:
                sabati.append(sab_ces)
        mal = self._malattia_pct() if self.s["mod_malattia"] else {}
        out = []
        for sab in sabati:
            sett = [sab - timedelta(days=6 - i) for i in range(7)]
            if not (self.in_servizio(sab) or (ces and ces in sett and self.in_servizio(ces))):
                continue
            pagate = non_pagate = 0.0
            for x in sett:
                if not self.in_servizio(x):
                    continue
                v = self.voci.get(x, {})
                non_pagate += v.get("non_retribuito", 0)
                pagate += v.get("lavoro", 0) + v.get("ferie", 0) + v.get("permesso", 0)
                if v.get("malattia"):
                    if self.s["mod_malattia"] and mal.get(x, 100) > 0:
                        pagate += v["malattia"]
                    else:
                        non_pagate += v["malattia"]
            base = self.ore_sett
            out.append((sab, r2(max(0.0, base - non_pagate) + max(0.0, pagate - base))))
        return out

    # --------------------------------------------------------------- cedolino
    def _cedolino_base(self, anno, mese) -> dict:
        """Cedolino senza lo stato dei pagamenti."""
        key = (anno, mese)
        if key in self._cache_mese:
            return self._cache_mese[key]
        S = self.s
        righe = []
        ore_inps = 0.0
        trattenuta = 0.0
        contrib_tot = 0.0
        solo_inps = [0.0, 0.0]   # solo INPS da tabella (totale, lavoratore): per 730 e dichiarazione
        giorni = []
        mal = self._malattia_pct() if S["mod_malattia"] else {}
        magg = S["maggiorazione_festiva_pct"] / 100
        acc = defaultdict(lambda: {"ore": 0.0, "importo": 0.0, "tariffa": None, "tratt": 0.0, "inps": False})

        def add(codice, descr, ore, tariffa, importo, inps_ore):
            nonlocal ore_inps, trattenuta, contrib_tot
            k = (codice, descr, tariffa)
            acc[k]["ore"] += ore
            acc[k]["importo"] += importo
            acc[k]["tariffa"] = tariffa
            acc[k]["inps"] = inps_ore
            if inps_ore:
                ore_inps += ore
                i_tot, i_lav = self.contributo_inps(anno, paga["paga_oraria"])
                solo_inps[0] += ore * i_tot
                solo_inps[1] += ore * i_lav
                c_tot, c_lav = self.contributo_orario(anno, paga["paga_oraria"])
                if paga.get("netto_fisso"):
                    c_lav = paga["paga_oraria"] - paga["netto_fisso"]
                trattenuta += ore * c_lav
                contrib_tot += ore * c_tot
                acc[k]["tratt"] += ore * c_lav

        for g in self.giorni_mese(anno, mese):
            if not self.in_servizio(g):
                continue
            paga = self.paga(g)
            po = paga["paga_oraria"]
            v = self.voci.get(g, {})
            nome_f = self.nome_festivita(g)
            info = {"data": g.isoformat(), "voci": dict(v), "festivita": nome_f}
            if v:
                giorni.append(info)
            ore_l = v.get("lavoro", 0)
            if ore_l:
                if self.giorno_festivo(g):
                    add("FL", "Ore lavorate in giorno festivo", ore_l, po, ore_l * po, True)
                    add("MF", f"Maggiorazione festiva {S['maggiorazione_festiva_pct']}%", ore_l, r2(po * magg),
                        ore_l * po * magg, False)
                else:
                    add("ORD", "Ore ordinarie", ore_l, po, ore_l * po, True)
            if v.get("ferie"):
                add("FER", "Ferie godute", v["ferie"], po, v["ferie"] * po, True)
            if v.get("permesso"):
                add("PER", "Permessi retribuiti", v["permesso"], po, v["permesso"] * po, True)
            if v.get("malattia"):
                if S["mod_malattia"]:
                    pct = mal.get(g, 100)
                    add("MAL", f"Malattia al {pct}%", v["malattia"], r2(po * pct / 100),
                        v["malattia"] * po * pct / 100, pct > 0)
                else:
                    add("MAL", "Malattia (non retribuita)", v["malattia"], 0, 0, False)
            if v.get("non_retribuito"):
                add("NR", "Assenza non retribuita", v["non_retribuito"], 0, 0, False)
            if nome_f and S["mod_festivita"] and "festivita_esclusa" not in v:
                ok, _ = self.mese_matura(anno, mese)
                if ok or not S["sospendi_maturazione_non_retribuito"]:
                    of = self.ore_festivita()
                    add("FES", f"Festività retribuita – {nome_f} {g.day:02d}/{g.month:02d}", of, po, of * po, True)

        soggetti = [a for a in acc.values() if a["inps"] and a["importo"] > 0.004]
        if S.get("inps_ore_settimane", True) and (S["mod_inps"] or S["mod_cassa_colf"]):
            # metodo INPS: ore per settimana (domenica-sabato) invece che ore effettivamente retribuite
            ore_inps = trattenuta = contrib_tot = 0.0
            solo_inps = [0.0, 0.0]
            for sab, ore in (self.ore_inps_settimane(anno, mese) if soggetti else []):
                pg = self.paga(min(sab, self.cessazione) if self.cessazione else sab)
                i_tot, i_lav = self.contributo_inps(anno, pg["paga_oraria"])
                c_tot, c_lav = self.contributo_orario(anno, pg["paga_oraria"])
                if pg.get("netto_fisso"):
                    c_lav = pg["paga_oraria"] - pg["netto_fisso"]
                ore_inps += ore
                solo_inps[0] += ore * i_tot
                solo_inps[1] += ore * i_lav
                trattenuta += ore * c_lav
                contrib_tot += ore * c_tot
            base = sum(a["importo"] for a in soggetti)
            for a in acc.values():  # la trattenuta si ripartisce sulle voci in proporzione all'importo
                a["tratt"] = trattenuta * a["importo"] / base if any(a is x for x in soggetti) else 0.0

        ordine = ["ORD", "FL", "MF", "FER", "FES", "PER", "MAL", "NR"]
        for (codice, descr, tariffa), a in sorted(acc.items(), key=lambda x: (ordine.index(x[0][0]), x[0][1])):
            righe.append({"codice": codice, "descrizione": descr, "ore": r2(a["ore"]), "tariffa": tariffa,
                          "importo": r2(a["importo"]), "inps": codice not in ("MF", "NR"),
                          "netto": r2(a["importo"] - a["tratt"]), "chiave": f"{codice}|{descr}|{tariffa}"})
        lordo = r2(sum(x["importo"] for x in righe))

        non_soggette = []
        if S["mod_tredicesima"] and S["tredicesima_in_dicembre"] and mese == 12:
            t = self.tredicesima(anno)
            if t:
                non_soggette.append({"codice": "13A", "descrizione": f"Tredicesima {anno}", "importo": t,
                                     "chiave": f"13A|{anno}"})
        elif S["mod_tredicesima"] and self.cessazione and (self.cessazione.year, self.cessazione.month) == (anno, mese):
            t = self.tredicesima(anno, mese)
            if t:
                non_soggette.append({"codice": "13A", "descrizione": f"Ratei tredicesima {anno}", "importo": t,
                                     "chiave": f"13A|{anno}"})
        for r in self.rettifiche:
            g = d(r["data"])
            if r["tipo"] == "stipendio" and (g.year, g.month) == (anno, mese):
                non_soggette.append({"codice": "RET", "descrizione": "Rettifica" + (f": {r['nota']}" if r.get("nota") else ""),
                                     "importo": r2(r["valore"] or 0), "chiave": f"RET|{r['id']}",
                                     "rif_bonifico": r.get("rif_bonifico"), "data_pagamento": r.get("data_pagamento")})
        for e in self.extra:
            if e["anno"] == anno and e["mese"] == mese:
                non_soggette.append({"codice": e["tipo"], "descrizione": e["descrizione"] or e["tipo"],
                                     "importo": r2(e["importo"] or 0), "id": e["id"], "chiave": f"EXT|{e['id']}"})

        trattenuta = r2(trattenuta)
        netto_ore = r2(lordo - trattenuta)
        soggette = [x for x in righe if x["inps"] and x["importo"]]
        if soggette:  # i centesimi di arrotondamento vanno sull'ultima voce (di solito le festività)
            diff = r2(netto_ore - sum(x["netto"] for x in righe))
            soggette[-1]["netto"] = r2(soggette[-1]["netto"] + diff)
        for x in non_soggette:
            x["netto"] = x["importo"]
        tot_non_sogg = r2(sum(x["importo"] for x in non_soggette))
        netto = r2(netto_ore + tot_non_sogg)
        rif = f"{anno}-{mese:02d}"
        pagato = r2(sum(p["importo"] or 0 for p in self.pagamenti if p["tipo"] == "stipendio" and p["riferimento"] == rif))
        res = {
            "anno": anno, "mese": mese, "titolo": f"{MESI[mese]} {anno}", "riferimento": rif,
            "righe": righe, "non_soggette": non_soggette, "giorni": giorni,
            "ore_lavorate": r2(sum(x["ore"] for x in righe if x["codice"] in ("ORD", "FL"))),
            "ore_retribuite_inps": r2(ore_inps),
            "lordo": lordo, "trattenuta_inps": trattenuta, "contributi_totali": r2(contrib_tot),
            "inps_totale": r2(solo_inps[0]), "inps_lavoratore": r2(solo_inps[1]),
            "netto_ore": netto_ore, "netto": netto, "pagato": pagato, "da_pagare": r2(netto - pagato),
            "scadenza_pagamento": self._scadenza_stipendio(anno, mese).isoformat(),
            "pagamenti": [p for p in self.pagamenti if p["tipo"] == "stipendio" and p["riferimento"] == rif],
        }
        self._cache_mese[key] = res
        return res

    # -------------------------------------------------- pagamenti per voce
    def allocazione(self) -> dict:
        """Assegna i pagamenti alle singole voci dei cedolini.

        Ordine: 1) pagamenti con voci selezionate, sulle voci indicate; 2) pagamenti generici (e rettifiche
        negative) sulle voci ancora aperte del mese, in ordine; 3) se attivo `usa_eccedenze`, quanto avanza
        salda le voci aperte dei mesi più vecchi. Il resto è credito a favore del datore.
        """
        if hasattr(self, "_alloc"):
            return self._alloc
        rif_mesi = {f"{a}-{m:02d}": (a, m) for a, m in self.mesi_servizio()}
        for p in self.pagamenti:  # pagamenti riferiti a mesi futuri
            if p["tipo"] == "stipendio" and p["riferimento"] and p["riferimento"] not in rif_mesi:
                try:
                    a, m = (int(x) for x in p["riferimento"].split("-"))
                    if self.in_servizio_mese(a, m):
                        rif_mesi[p["riferimento"]] = (a, m)
                except ValueError:
                    pass
        mesi = {}
        for rif, (a, m) in sorted(rif_mesi.items()):
            c = self._cedolino_base(a, m)
            voci = []
            crediti_mese = []
            for x in c["righe"] + c["non_soggette"]:
                if x["netto"] > 0.004:
                    voci.append({"chiave": x["chiave"], "descrizione": x["descrizione"], "netto": x["netto"],
                                 "pagato": 0.0, "fonti": []})
                elif x["netto"] < -0.004:
                    crediti_mese.append((-x["netto"], {"tipo": "rettifica", "descrizione": x["descrizione"],
                                                       "data": x.get("data_pagamento"), "rif_bonifico": x.get("rif_bonifico"),
                                                       "mese": rif}))
            mesi[rif] = {"voci": voci, "titolo": c["titolo"], "crediti": crediti_mese}

        def applica(v, importo, fonte):
            q = min(r2(v["netto"] - v["pagato"]), importo)
            if q > 0.004:
                v["pagato"] = r2(v["pagato"] + q)
                v["fonti"].append(dict(fonte, importo=r2(q)))
                return q
            return 0.0

        def a_cascata(voci, importo, fonte):
            for v in voci:
                if importo <= 0.004:
                    break
                importo = r2(importo - applica(v, importo, fonte))
            return importo

        eccedenze = []
        pag = sorted((p for p in self.pagamenti if p["tipo"] == "stipendio"), key=lambda p: (p["data"] or "", p["id"]))
        for rif, M in mesi.items():
            generici = []
            for p in pag:
                if p["riferimento"] != rif:
                    continue
                fonte = {"tipo": "pagamento", "id": p["id"], "data": p["data"], "rif_bonifico": p.get("rif_bonifico"),
                         "nota": p.get("nota"), "totale": float(p["importo"] or 0), "mese": rif}
                resto = float(p["importo"] or 0)
                scelte = json.loads(p.get("voci") or "[]")
                if scelte:
                    resto = a_cascata([v for v in M["voci"] if v["chiave"] in scelte], resto, fonte)
                generici.append((resto, fonte))
            for imp, fonte in M["crediti"] + generici:
                resto = a_cascata(M["voci"], imp, fonte)
                if resto > 0.004:
                    eccedenze.append([resto, fonte])
        if self.s["usa_eccedenze"]:
            tutte = [v for M in mesi.values() for v in M["voci"]]
            for e in eccedenze:
                fonte = dict(e[1], eccedenza=True)
                e[0] = a_cascata(tutte, e[0], fonte)
        credito_per_mese = defaultdict(float)
        for imp, fonte in eccedenze:
            credito_per_mese[fonte["mese"]] += imp
        for rif, M in mesi.items():
            for v in M["voci"]:
                v["residuo"] = r2(v["netto"] - v["pagato"])
                v["stato"] = "pagata" if v["residuo"] < 0.01 else ("parziale" if v["pagato"] > 0 else "da_pagare")
            M["credito"] = r2(credito_per_mese.get(rif, 0))
            M["da_pagare"] = r2(sum(v["residuo"] for v in M["voci"]) - M["credito"])
        self._alloc = {"mesi": mesi, "credito": r2(sum(credito_per_mese.values()))}
        return self._alloc

    def cedolino(self, anno, mese) -> dict:
        c = dict(self._cedolino_base(anno, mese))
        M = self.allocazione()["mesi"].get(c["riferimento"])
        stato = {v["chiave"]: v for v in M["voci"]} if M else {}
        for lista in ("righe", "non_soggette"):
            c[lista] = [dict(x, **{k: stato[x["chiave"]][k] for k in ("pagato", "residuo", "stato", "fonti")})
                        if x.get("chiave") in stato else x for x in c[lista]]
        if M:
            c["da_pagare"] = M["da_pagare"]
            c["credito"] = M["credito"]
        return c

    def _scadenza_stipendio(self, anno, mese):
        a, m = (anno + 1, 1) if mese == 12 else (anno, mese + 1)
        return date(a, m, min(int(self.s["giorno_pagamento"]), 28))

    # --------------------------------------------------------------- periodi
    def mesi_servizio(self, fino: date | None = None):
        fino = fino or self.oggi
        if self.cessazione and self.cessazione < fino:
            fino = self.cessazione
        a, m = self.assunzione.year, self.assunzione.month
        out = []
        while (a, m) <= (fino.year, fino.month):
            out.append((a, m))
            a, m = (a + 1, 1) if m == 12 else (a, m + 1)
        return out

    # ----------------------------------------------------------------- ferie
    def ferie(self, fino: date | None = None) -> dict:
        """Movimenti ferie mese per mese, residuo e permessi."""
        mesi = []
        residuo = 0.0
        for a, m in self.mesi_servizio(fino):
            mat = self.ferie_maturate_mese(a, m)
            giorni_fer = sorted(g for g, v in self.voci.items() if (g.year, g.month) == (a, m) and v.get("ferie"))
            god = sum(self.voci[g]["ferie"] for g in giorni_fer)
            rett = sum(r["valore"] or 0 for r in self.rettifiche
                       if r["tipo"] == "ferie_ore" and (d(r["data"]).year, d(r["data"]).month) == (a, m))
            residuo += mat - god + rett
            ok, perche = self.mese_matura(a, m)
            mesi.append({"anno": a, "mese": m, "titolo": f"{MESI[m]} {a}", "maturate": r2(mat), "godute": r2(god),
                         "rettifiche": r2(rett), "residuo": r2(residuo), "matura": ok, "motivo": perche,
                         "giorni": [{"data": g.isoformat(), "ore": r2(self.voci[g]["ferie"])} for g in giorni_fer]})
        annue = self.ore_sett * self.s["ferie_giorni_annui"] / 6
        return {"mesi": mesi, "residuo": r2(residuo), "ore_annue": r2(annue),
                "maturazione_mensile": r2(annue / 12), "settimane_residue": r2(residuo / self.ore_sett) if self.ore_sett else 0}

    def ferie_anno(self, anno, fino: date | None = None) -> dict:
        """Riepilogo ferie di un anno: residuo iniziale, maturate, godute, rettifiche, residuo finale."""
        f = self.ferie(fino)
        prima = [x for x in f["mesi"] if x["anno"] < anno]
        mesi = [x for x in f["mesi"] if x["anno"] == anno]
        iniziale = prima[-1]["residuo"] if prima else 0.0
        mat = sum(x["maturate"] for x in mesi)
        god = sum(x["godute"] for x in mesi)
        rett = sum(x["rettifiche"] for x in mesi)
        finale = mesi[-1]["residuo"] if mesi else iniziale
        orario = [o for o in self.orario.values() if o]
        giornata = sum(orario) / len(orario) if orario else 0
        return f | {"mesi": mesi, "anno": anno, "residuo_iniziale": r2(iniziale), "maturate_anno": r2(mat),
                    "godute_anno": r2(god), "rettifiche_anno": r2(rett), "residuo_finale": r2(finale),
                    "ore_giornata": r2(giornata), "giorni_residui": r2(finale / giornata) if giornata else 0}

    def permessi_spettanti(self) -> float:
        """Monte ore annuo di permessi retribuiti (CCNL: sotto le 30 ore settimanali si riproporziona)."""
        tot = float(self.s["permessi_ore_annue"])
        if self.s.get("permessi_riproporziona", True) and 0 < self.ore_sett < 30:
            tot = tot * self.ore_sett / 30
        return r2(tot)

    def permessi(self, anno) -> dict:
        giorni = sorted(g for g, v in self.voci.items() if g.year == anno and v.get("permesso"))
        usati = sum(self.voci[g]["permesso"] for g in giorni)
        rett = sum(r["valore"] or 0 for r in self.rettifiche if r["tipo"] == "permessi_ore" and d(r["data"]).year == anno)
        tot = self.permessi_spettanti()
        return {"anno": anno, "spettanti": tot, "usati": r2(usati), "rettifiche": r2(rett),
                "residui": r2(tot - usati + rett),
                "giorni": [{"data": g.isoformat(), "ore": r2(self.voci[g]["permesso"])} for g in giorni]}

    # ------------------------------------------------------------------- TFR
    def tfr(self, fino: date | None = None) -> dict:
        fino = fino or self.oggi
        anni = sorted({a for a, _ in self.mesi_servizio(fino)})
        fondo = 0.0
        righe = []
        for anno in anni:
            ultimo_mese = 12 if anno < fino.year else fino.month
            retr = 0.0
            for m in range(1, ultimo_mese + 1):
                if not self.in_servizio_mese(anno, m):
                    continue
                c = self._cedolino_base(anno, m)
                retr += sum(x["importo"] for x in c["righe"] if x["codice"] != "MF")
            tredi = self.tredicesima(anno, ultimo_mese)
            retr += tredi
            quota = retr / 13.5
            istat = self.s["istat_tfr"].get(str(anno - 1)) if anno > anni[0] else None
            coeff = (1.5 + 0.75 * float(istat)) / 100 if istat not in (None, "") else 0.015
            rival = fondo * coeff if anno > anni[0] else 0.0
            anticipi = sum(e["importo"] or 0 for e in self.extra
                           if e["tipo"] in ("tfr_anticipo", "tfr_saldo") and e["anno"] == anno)
            rett = sum(r["valore"] or 0 for r in self.rettifiche if r["tipo"] == "tfr_fondo" and d(r["data"]).year == anno)
            inizio = fondo
            fondo = fondo + rival + quota - anticipi + rett
            righe.append({"anno": anno, "fondo_inizio": r2(inizio), "retribuzione_utile": r2(retr),
                          "tredicesima": tredi, "quota": r2(quota), "rivalutazione": r2(rival),
                          "coefficiente_pct": r2(coeff * 100), "istat_mancante": anno > anni[0] and istat in (None, ""),
                          "anticipi": r2(anticipi), "rettifiche": r2(rett), "fondo_fine": r2(fondo),
                          "parziale": anno == fino.year and ultimo_mese < 12})
        return {"anni": righe, "fondo": r2(fondo), "anticipo_max_70": r2(max(fondo, 0) * 0.7)}

    def _stato_extra(self, e) -> dict:
        """Pagato e residuo di una voce aggiunta a mano (anticipo TFR, tredicesima manuale...)."""
        M = self.allocazione()["mesi"].get(f"{e['anno']}-{e['mese']:02d}") or {"voci": []}
        v = next((x for x in M["voci"] if x["chiave"] == f"EXT|{e['id']}"), None)
        pagato = v["pagato"] if v else 0.0
        return {"pagato": r2(pagato), "residuo": r2((e["importo"] or 0) - pagato)}

    def tfr_riepilogo(self, fino: date | None = None) -> dict:
        """TFR: maturato, anticipi già dati, fondo residuo e anticipo massimo (70%)."""
        fino = fino or self.oggi
        t = self.tfr(fino)
        maturato = sum(x["quota"] + x["rivalutazione"] + x["rettifiche"] for x in t["anni"])
        anticipi = []
        for e in sorted(self.extra, key=lambda e: (e["anno"], e["mese"], e["id"])):
            if e["tipo"] in ("tfr_anticipo", "tfr_saldo") and (e["anno"], e["mese"]) <= (fino.year, fino.month):
                anticipi.append({"id": e["id"], "anno": e["anno"], "mese": e["mese"], "titolo": f"{MESI[e['mese']]} {e['anno']}",
                                 "tipo": e["tipo"], "descrizione": e["descrizione"] or e["tipo"],
                                 "importo": r2(e["importo"] or 0)} | self._stato_extra(e))
        dati = sum(a["importo"] for a in anticipi)
        if self.s.get("tfr_anticipo_su_maturato"):
            massimo, base = 0.7 * maturato - dati, "70% del maturato meno gli anticipi già dati"
        else:
            massimo, base = 0.7 * t["fondo"], "70% del fondo residuo"
        quest_anno = [a for a in anticipi if a["tipo"] == "tfr_anticipo" and a["anno"] == fino.year]
        return t | {"maturato": r2(maturato), "anticipi_lista": anticipi, "anticipi_dati": r2(dati),
                    "anticipi_da_pagare": r2(sum(a["residuo"] for a in anticipi)),
                    "anticipo_max_70": r2(max(massimo, 0.0)), "base_70": base,
                    "anticipo_gia_quest_anno": bool(quest_anno), "anno": fino.year}

    def anticipo_tfr(self, eid) -> dict:
        """Dettaglio di un anticipo (o saldo) TFR per la ricevuta: fondo prima e dopo, limite del 70%, pagamenti."""
        e = next((x for x in self.extra if x["id"] == eid and x["tipo"] in ("tfr_anticipo", "tfr_saldo")), None)
        if not e:
            raise KeyError(eid)
        fino = date(e["anno"], e["mese"], calendar.monthrange(e["anno"], e["mese"])[1])
        r = self.tfr_riepilogo(fino)
        prima = [a for a in r["anticipi_lista"] if (a["anno"], a["mese"], a["id"]) < (e["anno"], e["mese"], e["id"])]
        precedenti = r2(sum(a["importo"] for a in prima))
        importo = r2(e["importo"] or 0)
        fondo_prima = r2(r["maturato"] - precedenti)
        if self.s.get("tfr_anticipo_su_maturato"):
            limite = 0.7 * r["maturato"] - precedenti
        else:
            limite = 0.7 * fondo_prima
        rif = f"{e['anno']}-{e['mese']:02d}"
        M = self.allocazione()["mesi"].get(rif) or {"voci": []}
        v = next((x for x in M["voci"] if x["chiave"] == f"EXT|{eid}"), None)
        anni = [a for a in r["anni"]]
        return {"id": eid, "tipo": e["tipo"], "descrizione": e["descrizione"] or ("Anticipo TFR" if e["tipo"] == "tfr_anticipo" else "Saldo TFR"),
                "anno": e["anno"], "mese": e["mese"], "titolo": f"{MESI[e['mese']]} {e['anno']}", "importo": importo,
                "maturato": r["maturato"], "anticipi_precedenti": prima, "precedenti": precedenti,
                "fondo_prima": fondo_prima, "fondo_dopo": r2(fondo_prima - importo),
                "limite_70": r2(max(limite, 0.0)), "base_70": r["base_70"], "oltre_limite": importo > max(limite, 0.0) + 0.005,
                "percentuale": r2(importo / fondo_prima * 100) if fondo_prima > 0 else None,
                "altro_quest_anno": any(a["tipo"] == "tfr_anticipo" and a["anno"] == e["anno"] for a in prima),
                "pagamenti": (v or {}).get("fonti", []), "pagato": r2((v or {}).get("pagato", 0.0)),
                "residuo": r2(importo - (v or {}).get("pagato", 0.0)), "anni": anni}

    def tredicesima_riepilogo(self, anno) -> dict:
        """Tredicesima di un anno: ratei mese per mese, quanto è stato pagato e quanto resta."""
        mesi = [{"mese": m, "titolo": f"{MESI[m]} {anno}", "rateo": r2(self.rateo_tredicesima(anno, m)),
                 "matura": self.mese_matura(anno, m)[0], "motivo": self.mese_matura(anno, m)[1]}
                for m in range(1, 13) if self.in_servizio_mese(anno, m)]
        rett = r2(sum(r["valore"] or 0 for r in self.rettifiche
                      if r["tipo"] == "tredicesima" and d(r["data"]).year == anno))
        totale = self.tredicesima(anno)
        ultimo = min(12, self.oggi.month) if anno == self.oggi.year else 12
        maturata = self.tredicesima(anno, ultimo) if anno <= self.oggi.year else 0.0
        pagamenti = []
        for rif, M in self.allocazione()["mesi"].items():
            a, m = (int(x) for x in rif.split("-"))
            for v in M["voci"]:
                if v["chiave"] == f"13A|{anno}":
                    pagamenti.append({"titolo": f"{MESI[m]} {a}", "descrizione": v["descrizione"],
                                      "importo": r2(v["netto"]), "pagato": r2(v["pagato"]), "residuo": r2(v["residuo"])})
        for e in self.extra:
            if e["tipo"] == "tredicesima" and e["anno"] == anno:
                pagamenti.append({"titolo": f"{MESI[e['mese']]} {e['anno']}", "descrizione": e["descrizione"] or "Tredicesima",
                                  "importo": r2(e["importo"] or 0)} | self._stato_extra(e))
        in_busta = r2(sum(p["importo"] for p in pagamenti))
        pagata = r2(sum(p["pagato"] for p in pagamenti))
        return {"anno": anno, "mesi": mesi, "rettifiche": rett, "totale": totale, "maturata": r2(maturata),
                "in_busta": in_busta, "pagata": pagata, "da_pagare": r2(max(totale, in_busta) - pagata),
                "pagamenti": pagamenti}

    def in_servizio_mese(self, anno, mese):
        return any(self.in_servizio(g) for g in self.giorni_mese(anno, mese))

    # ------------------------------------------------------------------ INPS
    def inps_trimestri(self, anno) -> list[dict]:
        out = []
        for q in range(1, 5):
            ore = tot = lav = i_tot = i_lav = 0.0
            mesi = []
            for m in range(3 * q - 2, 3 * q + 1):
                if date(anno, m, 1) > self.oggi.replace(day=1) + timedelta(days=31) or not self.in_servizio_mese(anno, m):
                    continue
                c = self._cedolino_base(anno, m)
                ore += c["ore_retribuite_inps"]
                tot += c["contributi_totali"]
                lav += c["trattenuta_inps"]
                i_tot += c["inps_totale"]
                i_lav += c["inps_lavoratore"]
                mesi.append(m)
            scad = date(anno + 1, 1, 10) if q == 4 else date(anno, 3 * q + 1, 10)
            rif = f"{anno}-Q{q}"
            pagato = r2(sum(p["importo"] or 0 for p in self.pagamenti if p["tipo"] == "inps" and p["riferimento"] == rif))
            cc = self.s["cassa_colf"] if self.s["mod_cassa_colf"] else {"totale": 0, "lavoratore": 0}
            out.append({"cassa_colf_totale": r2(ore * cc["totale"]), "cassa_colf_lavoratore": r2(ore * cc["lavoratore"]),
                        "inps_totale": r2(i_tot), "inps_lavoratore": r2(i_lav), "inps_datore": r2(i_tot - i_lav),
                        "trimestre": q, "riferimento": rif, "mesi": mesi, "ore": r2(ore), "totale": r2(tot),
                        "quota_lavoratore": r2(lav), "quota_datore": r2(tot - lav), "scadenza": scad.isoformat(),
                        "pagato": pagato, "chiuso": bool(mesi) and date(anno, 3 * q, 28) < self.oggi})
        return out

    # ------------------------------------------------------------- riepiloghi
    def anno(self, anno) -> dict:
        mesi = []
        for m in range(1, 13):
            if not self.in_servizio_mese(anno, m) or date(anno, m, 1) > self.oggi:
                continue
            c = self.cedolino(anno, m)
            mesi.append({k: c[k] for k in ("mese", "titolo", "ore_lavorate", "ore_retribuite_inps", "lordo",
                                            "trattenuta_inps", "netto", "pagato", "da_pagare")}
                        | {"non_soggette": r2(sum(x["importo"] for x in c["non_soggette"]))})
        tot = {k: r2(sum(x[k] for x in mesi)) for k in ("ore_lavorate", "lordo", "trattenuta_inps", "netto", "pagato",
                                                       "da_pagare", "non_soggette")}
        fest = []
        for g, nome in self.festivita(anno).items():
            if self.in_servizio(g):
                fest.append({"data": g.isoformat(), "giorno": GIORNI[g.weekday()], "nome": nome,
                             "lavorata": bool(self.voci.get(g, {}).get("lavoro")),
                             "esclusa": "festivita_esclusa" in self.voci.get(g, {})})
        return {"anno": anno, "mesi": mesi, "totali": tot, "tredicesima": self.tredicesima(anno),
                "tredicesima_mesi": [{"mese": m, "rateo": r2(self.rateo_tredicesima(anno, m))} for m in range(1, 13)
                                     if self.in_servizio_mese(anno, m)],
                "inps": self.inps_trimestri(anno) if (self.s["mod_inps"] or self.s["mod_cassa_colf"]) else [],
                "permessi": self.permessi(anno), "festivita": fest}

    def saldo(self) -> dict:
        """Quanto resta da pagare (somma dei cedolini fino al mese corrente)."""
        arretrati = []
        for a, m in self.mesi_servizio():
            if (a, m) >= (self.oggi.year, self.oggi.month):
                continue  # il mese in corso non è ancora scaduto
            c = self.cedolino(a, m)
            if abs(c["da_pagare"]) >= 0.01:
                arretrati.append({"riferimento": c["riferimento"], "titolo": c["titolo"], "netto": c["netto"],
                                  "pagato": c["pagato"], "da_pagare": c["da_pagare"],
                                  "scadenza": c["scadenza_pagamento"]})
        return {"totale": r2(sum(x["da_pagare"] for x in arretrati)), "mesi": arretrati}

    def panoramica(self) -> dict:
        o = self.oggi
        ferie = self.ferie()
        out = {"lavoratore": self.w, "oggi": o.isoformat(), "saldo": self.saldo(),
               "ferie_residue": ferie["residuo"], "ferie_settimane": ferie["settimane_residue"],
               "ferie_maturate": r2(sum(x["maturate"] for x in ferie["mesi"])),
               "ferie_godute": r2(sum(x["godute"] for x in ferie["mesi"])),
               "mese_corrente": self.cedolino(o.year, o.month) if self.in_servizio_mese(o.year, o.month) else None,
               "paga": self.paga(o), "avvisi": []}
        if self.s["mod_tredicesima"]:
            out["tredicesima"] = {"anno": o.year, "maturata": self.tredicesima(o.year, o.month),
                                  "totale_anno": self.tredicesima(o.year)}
        if self.s["mod_tfr"]:
            out["tfr"] = self.tfr_riepilogo()
        if self.s["mod_permessi"]:
            out["permessi"] = self.permessi(o.year)
        if self.s["mod_inps"] or self.s["mod_cassa_colf"]:
            prossimi = [q for y in (o.year - 1, o.year) for q in self.inps_trimestri(y)
                        if q["chiuso"] and q["pagato"] < q["totale"] - 0.01]
            out["inps_da_pagare"] = prossimi
        # avvisi
        if ferie["residuo"] > ferie["ore_annue"]:
            out["avvisi"].append(f"Ferie residue ({ferie['residuo']} h) oltre il monte annuo: vanno fatte godere.")
        t = self.tfr() if self.s["mod_tfr"] else None
        if t and any(x["istat_mancante"] for x in t["anni"]):
            out["avvisi"].append("Rivalutazione TFR: manca l'indice ISTAT di qualche anno (Impostazioni). "
                                 "Calcolata solo la parte fissa 1,5%.")
        _, anno_tab = self.tabella_inps(o.year)
        if self.s["mod_inps"] and anno_tab < o.year:
            out["avvisi"].append(f"Tabella contributi INPS {o.year} non inserita: uso quella {anno_tab}.")
        if self.paghe:
            anz = mesi_tra(self.assunzione, o)
            prossimo = 24 * (anz // 24 + 1)
            data_scatto = date(self.assunzione.year + prossimo // 12, self.assunzione.month, 1)
            if 0 <= (data_scatto - o).days <= 90:
                out["avvisi"].append(f"Dal {data_scatto:%d/%m/%Y} scatta un aumento di anzianità (+4% della paga "
                                     "base minima): aggiungi la nuova paga in Lavoratrice → Paghe.")
        return out


def precompila(store, lid, oggi=None) -> int:
    """Segna come lavorati i giorni dell'orario contrattuale fino alla fine del mese corrente.

    Ogni giorno viene precompilato una sola volta: se poi lo svuoti o lo cambi, resta come lo hai lasciato.
    Salta festività, giorni fuori servizio, giorni che hanno già delle voci e settimane in cui il lavoro
    è già registrato in un altro giorno (es. prima lavorava di lunedì).
    """
    if not store.settings().get("precompila_calendario", True):
        return 0
    c = Calcolo(store, lid, oggi)
    oggi = c.oggi
    fine = date(oggi.year, oggi.month, calendar.monthrange(oggi.year, oggi.month)[1])
    if c.cessazione:
        fine = min(fine, c.cessazione)
    fatto = store.precompilato().get(str(lid))
    inizio = max(c.assunzione, d(fatto) + timedelta(days=1)) if fatto else c.assunzione
    def spostato(g):
        # nella stessa settimana c'è già lavoro in un giorno fuori orario (giorno spostato, vecchio orario):
        # quella settimana è già registrata e non va raddoppiata
        lun = g - timedelta(days=g.weekday())
        return any(c.voci.get(lun + timedelta(days=i)) and not c.orario.get(i) for i in range(7))

    n = 0
    g = inizio
    while g <= fine:
        ore = c.orario.get(g.weekday(), 0)
        if ore and c.in_servizio(g) and not c.nome_festivita(g) and not c.voci.get(g) and not spostato(g):
            store.set_voci_giorno(lid, g.isoformat(), {"lavoro": ore})
            n += 1
        g += timedelta(days=1)
    if inizio <= fine:
        store.set_precompilato(lid, fine.isoformat())
    return n
