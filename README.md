# Add-on Colf per Home Assistant

Add-on per Home Assistant OS che gestisce una collaboratrice domestica (CCNL lavoro domestico): calendario delle ore,
cedolino e netto da pagare, festività, ferie, permessi, malattia, tredicesima, TFR, contributi INPS trimestrali,
sensori e notifiche in Home Assistant, export PDF ed Excel. Ogni funzione si attiva o disattiva da Impostazioni.

Documentazione d'uso: [colf/DOCS.md](colf/DOCS.md).

[![Dona con PayPal](https://img.shields.io/badge/Dona-PayPal-00457C?logo=paypal&logoColor=white)](https://www.paypal.com/paypalme/suatta)

## Struttura

```
colf/                add-on (config.yaml, Dockerfile, app/)
  app/engine.py      calcoli (cedolino, ferie, 13a, TFR, INPS)
  app/server.py      server web (Flask) servito via Ingress
  app/exports.py     PDF ed Excel
  app/ha.py          sensori e notifiche tramite Supervisor
  app/static/        interfaccia
tests/               test del motore di calcolo
tools/import_excel.py  converte i vecchi fogli Excel in un backup JSON
private/             dati personali (escluso da git)
```

## Installazione su Home Assistant OS

1. In Home Assistant: **Impostazioni → Componenti aggiuntivi → Raccolta di componenti aggiuntivi → ⋮ → Repository**.
2. Aggiungi `https://github.com/suatta81/ha-addon-colf` e chiudi.
3. Cerca **Colf** nella raccolta, **Installa** (la prima compilazione richiede qualche minuto), poi **Avvia** e attiva
   **Mostra nella barra laterale**.
4. Apri **Colf → Impostazioni → Ripristina da file** e carica il tuo backup JSON (es. `private/backup_storico.json`).

Aggiornamenti: a ogni nuova `version` in `colf/config.yaml` Home Assistant propone **Aggiorna**.

In alternativa (add-on locale) copia la cartella `colf` nella condivisione Samba `addons` e usa
**⋮ → Controlla aggiornamenti** → *Componenti aggiuntivi locali*.

## Sviluppo in locale

```bash
python3 -m venv .venv && .venv/bin/pip install flask openpyxl reportlab pytest
.venv/bin/python -m pytest tests
COLF_DATA=private/devdata .venv/bin/python colf/app/server.py   # http://localhost:8099
```

## Importare i vecchi Excel

```bash
.venv/bin/python tools/import_excel.py "Cedolino Busta Paga.xlsx" private/anagrafica.json > private/backup_storico.json
```

## Supporta il progetto

Se l'add-on ti è utile puoi offrirmi un caffè: [paypal.me/suatta](https://www.paypal.com/paypalme/suatta) ☕
