# Riconoscimento delle opere (app Android 1.4)

Risponde a SEC-06 di [PIANO-SICUREZZA-PRIVACY.md](PIANO-SICUREZZA-PRIVACY.md) e riporta che cosa
è stato provato. Scritto il 29 dicembre 2026 per la 1.1; aggiornato il 30 e il 31 dicembre per le
versioni fino alla 1.4.

**Stato: su un telefono vero la 1.3 ha scaricato un catalogo e ha riconosciuto un quadro da
un'immagine pulita, ma non da una foto con la gente davanti. La 1.4, che affronta quel caso, è
provata solo su computer.**

## Come funziona

1. Dalla pagina della visita, «Attiva il riconoscimento»: si cerca il museo per nome e si conferma
   lo scaricamento.
2. L'app chiede a Wikidata le opere del museo che hanno un'immagine (al massimo 2000, le più note)
   e ne scarica le miniature da Wikimedia Commons, due alla volta. Le miniature arrivano da
   `thumb.wikimedia.org`; se una non arriva, l'app la chiede al vecchio indirizzo
   `upload.wikimedia.org`. Se Wikimedia chiede di rallentare, lo schermo lo dice e l'app aspetta;
   dopo cinque tentativi si ferma senza scartare immagini e lo scaricamento si può riprendere.
3. Di ogni miniatura calcola fino a 500 punti caratteristici, di una foto fino a 1000, e cerca
   l'opera con più punti che combaciano secondo una stessa prospettiva. Se il risultato non è di
   affidabilità alta, ripete il confronto sul centro della foto (60% e poi 38% di ogni lato) e
   tiene il punteggio migliore di ogni opera (dalla 1.4).
4. Propone l'opera con un'affidabilità (alta, media, bassa). Sotto i 10 punti che combaciano dice
   di non averla riconosciuta. Senza «Sì, è questa» nella scheda non scrive niente.

## Le sette risposte

1. **Che cosa riconosce.** Le opere del catalogo scaricato, confrontando l'intera immagine: è
   pensato per i quadri. Non fa riconoscimento di persone, volti, testi o luoghi.
2. **Dove.** Nel telefono, in un processo separato della pagina (Web Worker). Nessun server.
3. **Che cosa parte e che cosa resta.** Vedi «Rete» e il punto 6.
4. **Librerie, modelli, licenze.** Nessuna libreria di visione e nessun modello addestrato: il
   codice è in `mobile/src/recognize/` (angoli FAST, descrittori binari sul modello di ORB,
   verifica geometrica RANSAC). Nessuna dipendenza nuova. Dati da Wikidata (CC0); immagini da
   Wikimedia Commons, ognuna con la sua licenza, mostrata con l'autore sotto l'immagine di
   confronto e copiata in «Bibliografia e fonti» quando si conferma.
5. **Dati derivati persistenti.** I punti caratteristici delle immagini di riferimento, non quelli
   delle foto di chi usa l'app. Nessun identificativo della persona o del telefono. Resta il
   collegamento fra la scheda del museo e il suo codice Wikidata.
6. **Per quanto tempo.**
   - Catalogo (`IndexedDB` «artesia-cataloghi»): finché non lo si elimina, o si elimina l'unica
     scheda museo che lo usa, o si disinstalla l'app.
   - Punti di una foto e proposte non confermate: solo in memoria, durante il confronto.
   - Proposta confermata: titolo, autore, data e fonti nella scheda (arrivano anche sul PC).
   - Copia della foto per Google Lens: nella cache privata dell'app, una sola alla volta. Non si
     cancella subito, perché l'altra app deve poterla leggere.
7. **Come si spegne.** È spento finché non si scarica un catalogo. Per spegnerlo: «Altro»,
   «Cataloghi per il riconoscimento», «Elimina». Google Lens è un pulsante a parte e chiede
   conferma ogni volta.

## Rete (SEC-03)

Le richieste partono solo dopo un gesto: «Cerca su Wikidata», «Scarica», «Riprendi lo
scaricamento», «Cerca opere nuove».

| Indirizzo | Quando | Che cosa parte |
|---|---|---|
| `www.wikidata.org` | ricerca del museo | il nome scritto nel campo e i codici delle voci trovate |
| `query-next.wikidata.org` | ricerca e scaricamento | codici Wikidata di musei |
| `query.wikidata.org` | solo se `query-next` non risponde | codici Wikidata di musei |
| `commons.wikimedia.org` | scaricamento | nomi dei file delle immagini, 50 per volta |
| `thumb.wikimedia.org` | scaricamento | la richiesta di ciascuna miniatura |
| `upload.wikimedia.org` | solo se `thumb` non dà una miniatura; se qui arriva, anche per le successive | la richiesta della miniatura |

Come qualsiasi sito, Wikimedia vede l'indirizzo IP e l'ora, e il nome con cui l'app si presenta:
`ARTESIA/1.4 (+https://github.com/defabbrifranco-crypto/artesia)`, che contiene il nome
dell'account GitHub del progetto. La pagina non manda cookie, e nel nome non c'è il modello del
telefono.

La pagina può collegarsi solo a questi sei indirizzi (regola nella pagina e controllo in
`MainActivity`), solo per chiedere dati e mai per mostrare pagine. Il permesso Internet c'era già
nella 1.0; l'app non ne chiede altri.

Con «Cerca con Google Lens», e solo dopo la conferma, la foto passa all'app scelta nel foglio di
condivisione di Android: con Google Lens va a Google.

## Ponte fra pagina e Android (SEC-01)

Metodi: `begin(nome)`, `write(dati)`, `finish(share|save|look)`, `recovered()`, `version()`,
`keepAwake(acceso)`. Nuovi nella 1.1: `keepAwake` (schermo acceso durante lo scaricamento) e
l'azione `look`.

## Prove fatte (versione 1.4)

| Che cosa | Come | Esito |
|---|---|---|
| Quadro piccolo nella foto, 1.3 contro 1.4 | pagine delle due APK, catalogo finto di 46 opere con il Tondo Doni | la 1.3 ne riconosce 2 su 3, la 1.4 3 su 3; nessuna proposta con il dipinto coperto |
| Come sopra, motore di confronto | catalogo di 927 immagini; 7 foto col quadro, 11 senza | 7 su 7; nessuna proposta sulle 11 |
| Caricamento del file del PC | pagine dell'APK; un'esportazione vera del PC e 8 file difettosi | 12 controlli su 12 |
| Archivi scritti dal telefono e dal PC di prova | pagine dell'APK | 3 su 3 caricati |
| Riconoscimento, aggiornamento da 1.1 e 1.2, errori di rete | pagine dell'APK, servizi imitati | 28 controlli su 28 |
| Funzioni già presenti, con il programma vero del PC | sulla compilazione | 15 controlli su 15 |
| APK | `apksigner`, `aapt` | firma v2 e v3, stesso certificato, solo permesso Internet |

Il codice Java non è cambiato; i suoi controlli non sono stati ripetuti. Le foto col quadro
piccolo sono elaborate al computer a partire da una sola foto, non scattate in sala.

## Prove fatte (versione 1.3)

| Che cosa | Come | Esito |
|---|---|---|
| Tipi e compilazione | `npm run build` in `mobile/` | superato |
| L'errore visto con la 1.2 (miniature bloccate), poi l'aggiornamento alla 1.3 | pagine delle due APK allo stesso indirizzo interno, servizi imitati | stesso messaggio con la 1.2; con la 1.3 il catalogo si completa (3 controlli su 3) |
| Aggiornamento dalla 1.1 con dati e catalogo fallito (errore 500) | come sopra | dati identici, catalogo completato (4 controlli su 4) |
| Ripieghi sui vecchi indirizzi (elenco e miniature) e rallentamenti | Chrome su computer, servizi imitati | 6 casi su 6 |
| Percorso del riconoscimento, sulle pagine estratte dall'APK | Chrome su computer; Wikidata, Wikimedia e ponte Android imitati | 15 controlli su 15 |
| Funzioni già presenti | come sopra, sulla compilazione | 15 controlli su 15 |
| Codice Java | componenti Android imitati | 91 controlli superati |
| APK | `apksigner`, `aapt` | firma v2 e v3, stesso certificato della 1.1 e della 1.2, solo permesso Internet |

Gli script di queste prove non sono nel repository.

### Quanto riconosce (foto simulate al computer, non scattate in un museo)

In catalogo 12 quadri veri e 200 immagini inventate; 245 foto.

| Foto | Riconosciute |
|---|---|
| normali; con luce difficile e sfocatura; con persone davanti | 36 su 36 per ciascun tipo |
| da lontano; di sbieco | 24 su 24 per ciascun tipo |
| solo un dettaglio (dal 50 al 65% del quadro) | 18 su 24 |
| quadri che non sono in catalogo (65 foto) | nessuna scambiata per un'opera |

Nessuna identificazione sbagliata. Su computer servono circa 0,8 secondi a foto con 212 opere e
circa 3 secondi con 1500; un telefono sarà più lento.

## Non verificato

- La 1.4 su un telefono vero: velocità (i ritagli allungano l'attesa nei casi difficili), memoria,
  finestra di conferma e caricamento del file del PC.
- Le miniature vere: che `thumb.wikimedia.org` risponda all'app (CORS) e accetti il nome con cui
  si presenta. Se non lo fa, c'è il ripiego su `upload.wikimedia.org`.
- La ricerca su Wikidata nei dipartimenti dei musei, e quante opere ha ciascun museo.
- Che Google Lens compaia fra le app proposte.
- Il traffico catturato su un telefono (prova di accettazione di SEC-03).

## Punti del piano ancora aperti

Il riconoscimento non li risolve; vanno corretti o accettati dal proprietario prima di una
pubblicazione.

| ID | Priorità | Stato |
|---|---|---|
| SEC-01 | P0 | Non corretto: il ponte usa ancora `addJavascriptInterface`, senza controllo dell'origine. La pagina carica solo i file dell'APK e vieta riquadri di altri siti (non provato su telefono) |
| SEC-02 | P0 | In parte, dalla 1.4: tipi, grandezze e ripetizioni controllati prima di scrivere, conferma prima di unire, foto illeggibili saltate. Manca l'operazione unica: se la memoria si riempie a metà, ne resta una parte |
| SEC-03 | P0 | Destinazioni dichiarate qui sopra e osservate su computer; non su telefono |
| SEC-04 | P1 | Non affrontato: i dati nel telefono non sono cifrati dall'app |
| SEC-05 | P1 | Non affrontato: da Android 10 le foto scattate dall'app sono copiate da sole anche in galleria (`MainActivity.keepInGallery`) |
| SEC-07 | P1 | In parte: il catalogo si elimina del tutto (provato); il resto non è stato riesaminato |
| SEC-08 | P1 | In parte: impronta qui sotto; dipendenze non controllate per vulnerabilità |

Il 31 dicembre 2026 il proprietario ha approvato la pubblicazione degli APK 1.1, 1.2 e 1.3 nella
cartella `apk/` del ramo `artesia-1.3`, accettando SEC-01 e SEC-02 ancora aperti. SEC-03 resta
verificato solo su computer. L'accettazione vale per questa pubblicazione: i punti restano da
correggere.

Il 31 dicembre 2026 il proprietario ha poi chiesto di pubblicare su GitHub ogni aggiornamento con
la sua nota, al termine del lavoro.

## L'APK consegnato

- Versione 1.4 (`versionCode` 5), Android 7 o più recente.
- Costruito dal commit `c91368e426f20d8d8ef7fda037aa99140c7317d4`.
- SHA-256: `67e9c15a028ff6d136a56f35fabda28ea67c37d02a629b19d2aa62ef6741dc8a`
- Certificato di firma (SHA-256): `2ae933edb5915d14856ec6173afbafe9f59cb130ad72512fe8ed142c5357e25a`
