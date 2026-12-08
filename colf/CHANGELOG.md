# Changelog

## 1.2.0
- **Controllo accesso** dalla scheda Configurazione dell'app: elenco degli utenti consentiti e degli utenti
  in sola lettura (nome utente o nome visualizzato di Home Assistant).
- Modalità sola lettura: banner in alto, pulsanti di modifica nascosti, scheda Impostazioni non visibile;
  il server rifiuta comunque ogni modifica.

## 1.1.1
- Il pannello Colf è visibile anche agli utenti di Home Assistant non amministratori (`panel_admin: false`).

## 1.1.0
- **Pagamento per singola voce**: nel cedolino ogni voce ha una casella; "Paga voci selezionate" registra il pagamento
  delle sole voci scelte (anche con importo diverso). Ogni voce mostra lo stato: pagata, parziale, da pagare.
- **Eccedenze**: quanto pagato in più salda le altre voci aperte del mese e poi i debiti più vecchi
  (disattivabile in Impostazioni → Regole di calcolo); altrimenti resta come credito.
- Pagamenti e rettifiche hanno i campi facoltativi **data pagamento** e **riferimento bonifico**.
- PDF ed Excel del cedolino mostrano lo stato di ogni voce e l'elenco dei pagamenti.
- Corretto: "Annulla" non chiudeva le finestre con campi obbligatori vuoti.

## 1.0.2
- Interfaccia adatta a iPhone e iPad: tabelle come schede su telefono, cedolino compatto, schede di
  navigazione scorrevoli, calendario compatto, finestre dal basso, niente zoom automatico di iOS sui campi,
  pulsanti più grandi sui dispositivi touch.

## 1.0.1
- Rettifiche manuali anche per **stipendio del mese** (compare nel cedolino come "Rettifica") e
  **tredicesima dell'anno** (si riflette anche su cedolino di dicembre e TFR).

## 1.0.0
- Prima versione: calendario ore, cedolino mensile con trattenute, festività automatiche, ferie, permessi,
  malattia, tredicesima, TFR con anticipi e rivalutazione, contributi INPS trimestrali, sensori e notifiche
  in Home Assistant, export PDF ed Excel, backup/ripristino JSON. Ogni funzione si attiva o disattiva
  da Impostazioni.
