# Colf

Gestione della collaboratrice domestica secondo il CCNL lavoro domestico. Si apre dalla barra laterale
di Home Assistant (voce **Colf**).

## Schede

- **Panoramica**: arretrati da pagare, netto del mese, ferie residue, tredicesima, TFR, contributi da versare, avvisi.
- **Calendario**: clicca un giorno per inserire ore lavorate, ferie, permessi, malattia o assenze non retribuite.
  I giorni dell'orario contrattuale sono già compilati come lavorati fino alla fine del mese corrente: tocca un
  giorno per modificarlo o svuotarlo (resta come lo lasci). Si può spegnere in Impostazioni → Regole di calcolo.
  "Compila con orario contrattuale" riempie il mese con l'orario settimanale, saltando le festività.
- **Cedolino**: prospetto paga del mese (lordo, trattenute, netto), pagamenti registrati, voci extra
  (anticipo TFR, rimborsi), export PDF ed Excel.
- **Anno**: riepilogo mensile, ferie, tredicesima, TFR, contributi trimestrali, festività; export PDF ed Excel.
- **Lavoratrice**: anagrafica, orario, paghe e scatti di anzianità, rettifiche manuali.
- **Impostazioni**: dati del datore, interruttori di ogni funzione, regole di calcolo, notifiche, tabelle INPS,
  inflazione ISTAT per il TFR, backup e ripristino.

## Regole di calcolo (modificabili)

| Voce | Regola |
|---|---|
| Netto | lordo − ore retribuite × quota contributi a carico lavoratrice (INPS per fascia + Cassa Colf) |
| Fascia INPS | paga oraria × 13/12 (comprende la tredicesima); oltre 24 h/settimana importo fisso |
| Festività | 1/6 dell'orario settimanale per ogni festività nazionale e il patrono, anche se non è giorno di lavoro |
| Festività lavorata | ore normali + maggiorazione 60% + festività |
| Ferie | 26 giorni l'anno riproporzionati: ore settimanali × 26 / 6 l'anno, maturate mese per mese; si scalano i giorni segnati come Ferie |
| Contributi INPS | Ore come l'INPS: orario settimanale × settimane (domenica-sabato) del trimestre, meno le ore non retribuite, più quelle pagate oltre l'orario (interruttore). Più la Cassa Colf se attiva |
| Permessi retribuiti | Monte separato dalle ferie (visite mediche, art. 19): ore annue da Impostazioni, riproporzionate sotto le 30 ore settimanali (interruttore); non maturano mese per mese |
| Tredicesima | paga oraria × ore settimanali × 52 / 12 × mesi maturati / 12, nel cedolino di dicembre |
| Mese maturato | almeno 15 giorni di servizio e meno di metà orario non retribuito |
| TFR | retribuzione annua (compresa tredicesima, esclusa maggiorazione festiva) / 13,5 + rivalutazione 1,5% + 75% ISTAT |
| Malattia | 50% i primi 3 giorni dell'evento, poi 100%; 8/10/15 giorni l'anno per anzianità fino a 6 mesi / 2 anni / oltre |
| Contributi | trimestrali, entro il 10 di aprile, luglio, ottobre, gennaio |

Le tabelle INPS vanno aggiornate ogni anno dalla circolare di gennaio/febbraio (Impostazioni → "Aggiungi anno").

## Report

La scheda **Report** (attivabile in Impostazioni → Funzioni) calcola un report su un periodo a scelta. Ci sono
scorciatoie per mese corrente, quest'anno, anno scorso, ultimi 12 mesi e dall'assunzione. Ogni report si scarica in
**Excel**, **CSV** (separatore `;`, si apre direttamente in Excel italiano) o **PDF**. Ogni report si può disattivare
singolarmente in Impostazioni → Report disponibili.

| Report | Cosa mostra | Viste |
|---|---|---|
| **Debiti** | Voci ancora da pagare (residuo, scadenza, giorni di ritardo) e contributi INPS non versati | per voce, per mese, per tipo di voce |
| **Versamenti** | Pagamenti e rettifiche pagate nel periodo, con riferimento del bonifico e voci saldate | ogni versamento, per mese, per tipo |
| **Estratto conto** | Ogni cedolino addebitato alla sua scadenza, ogni pagamento accreditato, saldo progressivo | movimenti, per mese |
| **TFR** | Fondo anno per anno, anticipi e liquidazioni, anticipo massimo (70%) | per anno |
| **Tredicesima** | Totale, maturata, in busta, pagata e da pagare | per anno, ratei per mese |
| **Presenze** | Ore lavorate, in festività, ferie, permessi, malattia, non retribuite, festività pagate | per mese, per giorno |
| **Contributi INPS versati** | Contributi pagati nell'anno (criterio di cassa) e quota deducibile nel 730 | per anno, ogni versamento |
| **Dichiarazione annuale dei compensi** | Riepilogo annuo da consegnare alla lavoratrice | per anno |

Il report **Contributi INPS versati** usa il limite di deduzione impostabile in Impostazioni → Report disponibili
(predefinito 1.549,37 €). Con le notifiche attive, dal 16 marzo (data modificabile) arriva il promemoria per consegnare
la dichiarazione dei compensi dell'anno precedente.

Su iPhone e iPad i download aprono una finestra con **Condividi / Salva su File**, **Scarica**, **Anteprima** e
**Chiudi**: l'app non viene mai sostituita dal file.

## Pagamenti

Nel **Cedolino** puoi:
- spuntare una o più voci e premere **Paga voci selezionate**: l'importo proposto è il netto delle voci scelte, ma puoi
  cambiarlo (es. tredicesima pagata 209 € invece di 180,56 €);
- usare **Registra pagamento del mese** per un pagamento generico, che salda le voci in ordine.

Ogni pagamento ha data, importo, riferimento del bonifico (facoltativo) e nota. Se paghi più del dovuto, la differenza
salda prima le altre voci aperte dello stesso mese e poi quelle dei mesi più vecchi (opzione *Un pagamento in eccesso
salda i debiti più vecchi*); se l'opzione è spenta resta come credito.

## Rettifiche manuali

In **Lavoratrice → Rettifiche** puoi correggere, con segno + o −: stipendio del mese (cambia il dovuto del mese
della data), tredicesima dell'anno, ore di ferie, ore di permesso, fondo TFR. Anche le rettifiche hanno i campi
facoltativi data pagamento e riferimento bonifico.

## Sensori creati (se attivi)

`sensor.colf_<nome>_da_pagare`, `_mese_corrente`, `_ore_mese`, `_ferie_residue`, `_tredicesima`, `_tfr`, `_inps`.
Si aggiornano ogni 10 minuti e dopo ogni modifica. Nota: sono sensori creati via API, non hanno un ID univoco
e non si possono rinominare dall'interfaccia; tornano dopo il riavvio dell'add-on.

## Notifiche

Se "Servizio notifiche" è vuoto arrivano come notifica persistente in Home Assistant; altrimenti indica ad esempio
`notify.mobile_app_iphone`. Ogni promemoria viene inviato una sola volta.

## Utenti

Il pannello **Colf** compare nella barra laterale di tutti gli utenti di Home Assistant, anche non amministratori.
Chi può aprirlo e cosa può fare si decide in **Impostazioni → App → Colf → Configurazione**:

| Opzione | Effetto |
|---|---|
| **Utenti consentiti** | Solo questi utenti possono aprire Colf. Vuota = tutti. Se la compili, **metti anche te stesso**. |
| **Utenti in sola lettura** | Vedono tutto (cedolini, ferie, export Excel/PDF) ma non possono modificare nulla. |

Scrivi il **nome utente** di Home Assistant (quello di accesso) oppure il **nome visualizzato**; maiuscole e minuscole
non contano. Dopo aver salvato, l'app si riavvia. Gli utenti non consentiti vedono "Accesso non consentito".
Ogni utente può anche nascondere la voce dalla propria barra laterale (Profilo → Modifica barra laterale).

## Dati e backup

I dati sono in `/data/colf.db` e sono inclusi nei backup di Home Assistant. Da Impostazioni puoi scaricare un backup
JSON e ripristinarlo.

I calcoli sono un supporto: per casi particolari (cessazione, malattie lunghe, maternità) verifica con un CAF
o un consulente del lavoro.

## Supporta il progetto

Se l'add-on ti è utile puoi offrirmi un caffè: [paypal.me/suatta](https://www.paypal.com/paypalme/suatta) ☕

## Firma

In Impostazioni → Firma del datore di lavoro carica un'immagine della tua firma (PNG o JPG, meglio su sfondo
bianco o trasparente e ritagliata). Con "Apponi la firma in automatico" attivo, la firma compare nei PDF di
cedolino, riepilogo annuale e dichiarazione dei compensi; spento, i PDF lasciano lo spazio per firmare a mano.
