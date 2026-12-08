# Add-on Colf per Home Assistant

Add-on per Home Assistant OS che gestisce una collaboratrice domestica (CCNL lavoro domestico): calendario delle ore,
cedolino e netto da pagare, festività, ferie, permessi, malattia, tredicesima, TFR, contributi INPS trimestrali,
sensori e notifiche in Home Assistant, export PDF ed Excel. Ogni funzione si attiva o disattiva da Impostazioni.

Documentazione d'uso: [colf/DOCS.md](colf/DOCS.md).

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

## Installazione su Home Assistant OS (add-on locale)

1. Installa l'add-on **Samba share** (o **Studio Code Server**) se non c'è già.
2. Dal Mac apri la condivisione `addons` (Finder → Vai → Connessione al server → `smb://homeassistant.local/addons`).
3. Copia la cartella `colf` dentro `addons`, così da avere `addons/colf/config.yaml`.
4. In Home Assistant: **Impostazioni → Componenti aggiuntivi → Raccolta di componenti aggiuntivi →
   ⋮ → Controlla aggiornamenti**. Compare la sezione **Componenti aggiuntivi locali** con **Colf**.
5. Installa (la prima compilazione richiede qualche minuto), avvia e attiva **Mostra nella barra laterale**.
6. Apri **Colf → Impostazioni → Ripristina da file** e carica `private/backup_storico.json` per importare lo storico.

Per aggiornare: ricopia la cartella `colf`, aumenta `version` in `colf/config.yaml` e da Home Assistant premi
**Ricostruisci**/**Aggiorna**.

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
