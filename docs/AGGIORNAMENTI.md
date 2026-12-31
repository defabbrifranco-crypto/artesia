# Note di aggiornamento dell'app Android

La 1.0 è quella scaricabile dal sito. Tutte le versioni sono firmate con lo stesso certificato e si
installano sopra la precedente senza perdere i dati. Unico permesso: Internet. Android 7 o più
recente. I file dalla versione 1.1 in poi sono nella cartella [apk](../apk/).

## 1.4 (`versionCode` 5)

Riconosce i quadri che nella foto sono piccoli e controlla meglio il file del PC.

**Riconoscimento.** Se la foto intera non basta, l'app riprova da sola guardando il centro, due
volte e sempre più da vicino. Il quadro deve stare più o meno al centro. Nei casi difficili
l'attesa può arrivare a circa il triplo.

**Caricamento del file del PC.**

- Prima di unire i dati chiede conferma e dice che cosa contiene il file.
- Il file si controlla prima di scrivere: se è danneggiato, è troppo grande o ripete gli stessi
  elementi, non viene caricato nulla.
- Una foto che non si legge viene saltata e segnalata; le altre arrivano.
- Se un dato inatteso blocca una pagina, compaiono i pulsanti per andare altrove.

**Come aggiornare.** Installa l'APK sopra l'app che hai, senza disinstallarla. Il catalogo già
scaricato resta.

**Prove.** Fatte su computer, con servizi imitati e con il programma vero del PC. La 1.4 non è
ancora stata provata su un telefono vero.

**Problemi aperti** (dettagli in [RICONOSCIMENTO.md](RICONOSCIMENTO.md)):

- SEC-01: il collegamento interno fra la pagina e Android non controlla da dove arriva una
  richiesta. Riesaminato: la pagina carica solo i file dell'app, il rischio pratico pare basso.
- SEC-02, in parte: il caricamento non è ancora un'operazione unica. Se la memoria del telefono
  si riempie a metà, ne resta caricata solo una parte.
- I dati nel telefono non sono cifrati dall'app.
- Da Android 10 le foto scattate dall'app vengono copiate anche in galleria.
- Le librerie usate non sono state controllate per vulnerabilità note.

- Commit sorgente: `c91368e426f20d8d8ef7fda037aa99140c7317d4`
- SHA-256 dell'APK: `67e9c15a028ff6d136a56f35fabda28ea67c37d02a629b19d2aa62ef6741dc8a`

## 1.3 (`versionCode` 4)

Corregge lo scaricamento delle immagini delle opere.

**Cosa cambia rispetto alla 1.2.** Wikimedia ha spostato le miniature su `thumb.wikimedia.org`, che
le versioni precedenti bloccavano. Ora l'app lo ammette e, se da lì un'immagine non arriva, prova il
vecchio indirizzo (`upload.wikimedia.org`).

**Come aggiornare.** Installa l'APK sopra l'app che hai, senza disinstallarla. Poi, nel catalogo
rimasto incompleto, tocca «Riprendi lo scaricamento».

**Prove.** Fatte su computer, con servizi imitati. La 1.3 non è ancora stata provata su un telefono
vero.

**Problemi aperti** (dettagli in [PIANO-SICUREZZA-PRIVACY.md](PIANO-SICUREZZA-PRIVACY.md) e
[RICONOSCIMENTO.md](RICONOSCIMENTO.md)):

- SEC-01, priorità massima: il collegamento interno fra la pagina e Android non controlla da dove
  arriva una richiesta (la pagina carica solo i file dell'app).
- SEC-02, priorità massima: l'importazione degli archivi ZIP non è stata riesaminata.
- I dati nel telefono non sono cifrati dall'app.
- Da Android 10 le foto scattate dall'app vengono copiate anche in galleria.
- Le librerie usate non sono state controllate per vulnerabilità note.

- Commit sorgente: `f38d61667506335f3fec9e51e8f024a4e5d15826`
- SHA-256 dell'APK: `44b7dd481cdf2c52956644e7b66c5d1bb32e298253c73b94ad18325a0e62d4b5`

## 1.2 (`versionCode` 3), superata dalla 1.3

**Cosa cambia rispetto alla 1.1.** L'elenco delle opere si chiede al nuovo servizio di Wikidata
(`query-next`), con il vecchio come riserva; su un telefono vero è arrivato l'elenco di un museo con
927 opere. Messaggi di errore più chiari. Quando Wikimedia chiede di rallentare, lo schermo lo dice,
l'app aspetta e non scarta le immagini. Le immagini si scaricano due alla volta.

**Problemi noti.** Le immagini delle opere non si scaricano: le miniature stanno su
`thumb.wikimedia.org`, che questa versione blocca. Restano aperti anche i punti elencati per la 1.3.

- Commit sorgente: `673714995d350c44ee62ac66209ab6e7363a2f41`
- SHA-256 dell'APK: `dfcf1ea0d5b6f7ee8bb2c63a130b20b157e3f1896822018fb5952ecfe578a8f8`

## 1.1 (`versionCode` 2), superata dalla 1.3

**Cosa cambia rispetto alla 1.0.** Riconoscimento delle opere da una foto: si scarica il catalogo di
un museo, si fotografa un quadro e l'app propone l'opera, da confermare. Google Lens è disponibile a
parte, dopo conferma.

**Problemi noti.** L'elenco delle opere di un museo può non arrivare (Wikidata risponde con l'errore
500). Le immagini delle opere non si scaricano (`thumb.wikimedia.org` bloccato), quindi il
riconoscimento non si può usare. Restano aperti anche i punti elencati per la 1.3.

- Commit sorgente: `fad3fccd122af8cbeffc02d14b11a3ccafb92a69`
- SHA-256 dell'APK: `85b913a982e2a18383b613ea68dd3557ff7e48bad4ca5beb73de059f4fd99acc`
