"""Impostazioni predefinite. Tutto è modificabile dall'interfaccia (Impostazioni)."""

TIPI_VOCE = {
    "lavoro": "Ore lavorate",
    "ferie": "Ferie",
    "malattia": "Malattia",
    "permesso": "Permesso retribuito",
    "non_retribuito": "Assenza / permesso non retribuito",
    "festivita_esclusa": "Festività non retribuita (es. durante assenza non retribuita)",
}

TIPI_EXTRA = {
    "tfr_anticipo": "Anticipo TFR",
    "tfr_saldo": "Liquidazione TFR",
    "tredicesima": "Tredicesima (pagamento manuale)",
    "rimborso": "Rimborso spese",
    "altro": "Altra voce",
}

DEFAULT_SETTINGS = {
    # Datore di lavoro (compare su cedolini e PDF)
    "datore_nome": "",
    "datore_indirizzo": "",
    "datore_cf": "",

    # Moduli attivabili
    "mod_festivita": True,          # festività retribuite automatiche (1/6 orario settimanale)
    "mod_inps": True,               # trattenute e contributi INPS
    "mod_cassa_colf": True,         # contributo Cassa Colf
    "mod_malattia": True,           # malattia a carico del datore (50% / 100%)
    "mod_permessi": True,           # monte ore permessi retribuiti
    "mod_tredicesima": True,
    "mod_tfr": True,
    "mod_multi": False,             # più lavoratori
    "mod_notifiche": True,
    "mod_sensori": True,            # sensori in Home Assistant
    "mod_report": True,             # scheda Report
    "report_debiti": True,
    "report_versamenti": True,
    "report_estratto": True,
    "report_presenze": True,
    "report_contributi": True,
    "report_dichiarazione": True,
    "report_tfr": True,
    "report_tredicesima": True,

    # Regole di calcolo
    "tredicesima_in_dicembre": True,      # aggiunge la tredicesima nel cedolino di dicembre
    "festa_4_ottobre": True,              # San Francesco (dal 2026)
    "maggiorazione_festiva_pct": 60,      # ore lavorate in festività
    "domenica_maggiorata": True,          # ore lavorate di domenica come festive
    "sospendi_maturazione_non_retribuito": True,  # mesi con >= metà orario non retribuito non maturano ferie/13a
    "ferie_giorni_annui": 26,
    "permessi_ore_annue": 12,
    "permessi_riproporziona": True,       # sotto le 30 ore settimanali: monte permessi × ore/30
    "malattia_giorni": [[6, 8], [24, 10], [None, 15]],  # [anzianità fino a N mesi, giorni pagati/anno]
    "malattia_pct_primi3": 50,
    "giorno_pagamento": 5,                # stipendio entro il giorno N del mese successivo
    "usa_eccedenze": True,                # un pagamento in eccesso salda i debiti più vecchi
    "inps_ore_settimane": True,           # ore INPS come l'INPS: orario settimanale × settimane (dom-sab) del mese
    "tfr_anticipo_su_maturato": False,    # anticipo max = 70% del maturato − anticipi (se spento: 70% del fondo residuo)
    "precompila_calendario": True,        # i giorni dell'orario contrattuale risultano già lavorati

    # Firma del datore (immagine caricata in Impostazioni)
    "pdf_cedolino_scelta": True,          # al download del PDF del cedolino chiede quali voci includere (es. tredicesima a parte)
    "firma_automatica": True,             # apponi la firma nei PDF scaricati (cedolino, riepilogo anno, dichiarazione)

    # Notifiche
    "notify_service": "",                 # es. notify.mobile_app_iphone; vuoto = notifica persistente
    "notifica_ora": 9,
    "notif_stipendio": True,
    "notif_tredicesima": True,
    "notif_inps": True,
    "notif_dichiarazione": True,          # promemoria dichiarazione compensi da consegnare alla lavoratrice
    "dichiarazione_promemoria": "03-16",  # MM-GG
    "notif_ferie": True,
    "inps_giorni_preavviso": 5,

    # Tabelle INPS lavoro domestico, tempo indeterminato, con CUAF.
    # fasce: [limite retribuzione oraria effettiva (None = oltre), contributo totale, quota lavoratore]
    "inps_tabelle": {
        "2025": {"fasce": [[9.48, 1.68, 0.42], [11.54, 1.89, 0.48], [None, 2.30, 0.58]],
                 "oltre24": [1.22, 0.31], "nota": "circolare INPS n. 29 del 30/1/2025"},
        "2026": {"fasce": [[9.61, 1.70, 0.43], [11.70, 1.92, 0.48], [None, 2.34, 0.59]],
                 "oltre24": [1.24, 0.31], "nota": "circolare INPS n. 9 del 3/2/2026 (1,92 confermato dagli avvisi pagoPA)"},
    },
    "cassa_colf": {"totale": 0.06, "lavoratore": 0.02},
    "limite_deduzione_inps": 1549.37,     # art. 10 c. 2 TUIR, rigo E23 del 730

    # Rivalutazione TFR: inflazione ISTAT (FOI) dicembre/dicembre in %, per anno
    "istat_tfr": {},
}
