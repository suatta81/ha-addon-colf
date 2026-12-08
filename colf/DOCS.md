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
| Ferie | 26 giorni l'anno riproporzionati: ore settimanali × 26 / 6 l'anno |
| Tredicesima | paga oraria × ore settimanali × 52 / 12 × mesi maturati / 12, nel cedolino di dicembre |
| Mese maturato | almeno 15 giorni di servizio e meno di metà orario non retribuito |
| TFR | retribuzione annua (compresa tredicesima, esclusa maggiorazione festiva) / 13,5 + rivalutazione 1,5% + 75% ISTAT |
| Malattia | 50% i primi 3 giorni dell'evento, poi 100%; 8/10/15 giorni l'anno per anzianità fino a 6 mesi / 2 anni / oltre |
| Contributi | trimestrali, entro il 10 di aprile, luglio, ottobre, gennaio |

Le tabelle INPS vanno aggiornate ogni anno dalla circolare di gennaio/febbraio (Impostazioni → "Aggiungi anno").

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
