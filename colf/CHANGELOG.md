# Changelog

## 1.9.0
- **PDF del cedolino con le voci scelte**: al download del PDF si scelgono le voci da includere, con le scorciatoie
  "Solo tredicesima" e "Stipendio senza tredicesima". Totali, trattenute e pagamenti sono ricalcolati sulle voci
  scelte. Interruttore in Impostazioni: "PDF del cedolino: scegli le voci".
- **PDF dell'anticipo TFR**: dal cedolino (accanto alla voce) e da Lavoratrice → TFR. Contiene il maturato,
  gli anticipi precedenti, il fondo prima e dopo, il limite del 70%, la maturazione anno per anno, i pagamenti
  e lo spazio per le firme (con la firma del datore se attiva).

## 1.8.1
- **Cedolino, versamenti di ogni voce**: sotto ogni versamento compaiono la nota e il testo completo del
  riferimento del bonifico, e c'è la ✕ per eliminare il pagamento anche quando arriva da un altro mese
  (eccedenza). Il pagamento viene tolto da tutti i mesi su cui era distribuito.
- Nella tabella "Pagamenti registrati" il riferimento del bonifico è mostrato per intero.

## 1.8.0
- **Firma del datore**: in Impostazioni si carica un'immagine PNG o JPG; con "Apponi la firma in automatico"
  compare nei PDF di cedolino, riepilogo annuale e dichiarazione dei compensi. Inclusa nel backup.
- **Pulsante "Oggi"** in Calendario e Cedolino (e "Anno corrente" in Anno) per tornare al mese corrente.

## 1.7.1
- **Cedolino su telefono**: la tabella sta nello schermo (voce, ore, netto, stato; tariffa e lordo nascosti),
  pulsanti a tutta larghezza, pagamenti registrati come schede.
- Riferimento del bonifico abbreviato al codice (il testo completo resta al passaggio del mouse);
  una voce pagata con più versamenti mostra il riepilogo, il dettaglio si apre toccandolo.

## 1.7.0
- **Lavoratrice → TFR**: maturato dall'assunzione, anticipi già dati (con stato di pagamento), fondo da liquidare
  e quanto si può anticipare ora (70%, un anticipo all'anno come da CCNL).
- **Lavoratrice → Tredicesima** dell'anno: totale, maturata a oggi, pagata, da pagare.
- **Panoramica**: il riquadro TFR mostra il fondo da liquidare, maturato meno anticipi e l'anticipo possibile.
- **Nuovi report** TFR (anno per anno, anticipi) e Tredicesima (per anno o ratei per mese), in Excel, CSV e PDF.
- Nuova regola facoltativa: anticipo TFR calcolato come 70% del maturato meno gli anticipi già dati.

## 1.6.2
- Impostazioni: l'interruttore della **Cassa Colf** è ora nel suo riquadro ("Versiamo la Cassa Colf");
  le tariffe compaiono solo se è attivo.

## 1.6.1
- Contributi (Panoramica e Anno): colonne separate **INPS** (l'importo dell'avviso pagoPA) e **Cassa Colf** (codice F2).
  "Segna versato" propone l'importo INPS; il versato copre prima l'INPS, poi la Cassa Colf.

## 1.6.0
- **Contributi come l'INPS**: le ore si contano per settimana (domenica-sabato, nel mese del sabato) con l'orario
  del contratto, ferie e festività comprese; si tolgono le ore non retribuite e si aggiungono quelle pagate oltre
  l'orario. I totali trimestrali coincidono con gli avvisi pagoPA. La trattenuta in busta segue le stesse ore,
  ripartita sulle voci. Interruttore in Impostazioni → Regole (spento = ore effettivamente retribuite).
- Contributo 2026 fascia intermedia (1,92 €/h) confermato dagli avvisi pagoPA.

## 1.5.0
- **Anno → Ferie**: riepilogo dell'anno (residuo al 1° gennaio, maturate, godute, residuo a fine anno o oggi,
  in ore e in giornate) e, mese per mese, i giorni di ferie segnati nel calendario.
- **Anno → Permessi**: spiegato che sono un monte separato dalle ferie (visite mediche, art. 19 CCNL), con i giorni usati.
- **Permessi riproporzionati** sotto le 30 ore settimanali (es. 5 ore: 12 × 5/30 = 2 ore l'anno),
  con interruttore in Impostazioni → Regole.
- **Panoramica**: le ferie residue mostrano anche maturate e godute dall'assunzione.
- **Calendario**: pulsante "Tutto permesso" e avviso se in un giorno lavoro + ferie/permesso superano l'orario previsto.

## 1.4.0
- **Nuova scheda Report** su un periodo a scelta, con scorciatoie (mese, anno, anno scorso, 12 mesi,
  dall'assunzione) e download in **Excel, CSV o PDF**:
  - **Debiti**: voci da pagare con scadenza e giorni di ritardo, contributi INPS non versati (per voce, mese o tipo);
  - **Versamenti**: pagamenti e rettifiche pagate, con riferimento bonifico e voci saldate;
  - **Estratto conto**: cedolini e pagamenti in ordine di data con saldo progressivo;
  - **Presenze**: ore lavorate, ferie, permessi, malattia, assenze (per mese o per giorno);
  - **Contributi INPS versati**: criterio di cassa, quota deducibile nel 730 (rigo E23, max 1.549,37 €),
    Cassa Colf esclusa;
  - **Dichiarazione annuale dei compensi** da consegnare alla lavoratrice (CCNL art. 34), con firme.
- Ogni report si attiva o disattiva in Impostazioni; promemoria per la consegna della dichiarazione (16 marzo).
- Contributi: la quota INPS è ora separata dalla Cassa Colf nei trimestri.
- **Download su iPhone e iPad**: i file non si aprono più al posto dell'app (da cui non si poteva tornare
  indietro). Compare una finestra con Condividi / Salva su File, Scarica, Anteprima (con pulsante Indietro) e Chiudi.
- **PDF leggibili su iOS**: i font sono ora incorporati nei PDF (DejaVu nell'add-on); prima iOS sostituiva il
  carattere e il testo si sovrapponeva. I testi lunghi nelle tabelle vanno a capo.
- **Corretta la tabella INPS 2025** (circolare n. 29/2025): prima riportava i valori del 2024. Cambia di
  pochi centesimi l'ora il contributo totale del 2025; la quota della lavoratrice resta uguale.

## 1.3.0
- **Calendario già compilato**: i giorni dell'orario contrattuale risultano lavorati in automatico, fino alla fine
  del mese corrente. Tocca un giorno per modificarlo o svuotarlo: resta come lo lasci e non viene ricompilato.
  Le festività non vengono segnate come lavorate (sono pagate comunque). Le settimane in cui il lavoro è già
  registrato in un altro giorno (giorno spostato o vecchio orario) non vengono raddoppiate.
  Si spegne da Impostazioni → Regole di calcolo.
- Il pulsante del calendario diventa "Riempi i giorni vuoti" quando la precompilazione è attiva.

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
