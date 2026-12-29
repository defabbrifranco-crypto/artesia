# ARTESIA — Piano tecnico di sicurezza e privacy

**Stato:** specifica di lavoro per lo sviluppo, non certificazione di sicurezza  
**Ambito iniziale:** branch `app-telefono`  
**Destinatario:** sviluppatori ARTESIA (incluso chi integra il riconoscimento)  
**Regola:** non eseguire modifiche distruttive, migrazioni irreversibili, push su altri branch o release senza approvazione del proprietario.

## 0. Obiettivo e criteri guida

Proteggere visite, fotografie, annotazioni, schede, preferenze e risultati del futuro sistema di riconoscimento, mantenendo ARTESIA utilizzabile offline.

Principi:
1. **Privacy by default:** i dati restano sul dispositivo salvo un'azione esplicita dell'utente.
2. **Minimizzazione:** raccogliere e conservare solo ciò che serve.
3. **Separazione:** interfaccia WebView, bridge nativo, archivio e motore di riconoscimento hanno responsabilità e privilegi distinti.
4. **Trasparenza:** ogni copia, esportazione o trasmissione deve essere comprensibile all'utente.
5. **Cancellabilità:** l'utente deve poter eliminare dati originali e derivati, con limiti tecnici documentati.
6. **Verificabilità:** nessuna misura è considerata completata senza test ripetibili e risultati allegati.

Non dichiarare ARTESIA "sicura", "conforme al GDPR" o pronta alla distribuzione sulla sola base di questo documento. È una specifica da implementare e verificare.

## 1. Contesto tecnico osservato

Nella branch `app-telefono` sono stati individuati:
- interfaccia mobile React distribuita nella WebView;
- archivio locale basato su IndexedDB e preferenze in `localStorage`;
- bridge JavaScript/Android;
- gestione di fotografie e trasferimento dei dati verso la versione desktop;
- esportazione/importazione di archivi ZIP;
- codice Android in `android/` e interfaccia in `mobile/`;
- manifest Android con permesso Internet e backup automatico disabilitato;
- funzione `keepInGallery()` in `MainActivity.java`, che può conservare copie nella galleria pubblica.

Queste sono osservazioni sulla versione esaminata, non garanzie sul codice successivo. Prima di intervenire, controllare il commit effettivo e aggiornare questa sezione. Il riconoscimento automatico risulta in integrazione: i relativi flussi, dipendenze e dati prodotti devono essere riesaminati quando il codice sarà disponibile.

## 2. Priorità

| ID | Area | Priorità | Risultato richiesto |
|---|---|---:|---|
| SEC-01 | Bridge WebView | P0 | Nessuna chiamata privilegiata da contenuti non fidati |
| SEC-02 | Importazione ZIP | P0 | Nessun path traversal, decompression bomb o overwrite non autorizzato |
| SEC-03 | Rete e telemetria | P0 | Nessuna trasmissione non dichiarata |
| SEC-04 | Archivio e chiavi | P1 | Protezione dei dati privati a riposo e gestione chiavi documentata |
| SEC-05 | Fotografie | P1 | Archivio privato predefinito e copie pubbliche esplicite |
| SEC-06 | Riconoscimento | P0 se tratta persone; altrimenti P1 | Flusso dati, elaborazione e conservazione trasparenti |
| SEC-07 | Cancellazione ed export | P1 | Eliminazione verificabile e backup protetti |
| SEC-08 | Dipendenze e build | P1 | Componenti aggiornati, build riproducibile e APK verificato |

P0 significa blocco al rilascio finché il rischio non è risolto o formalmente accettato. P1 significa necessario prima di una release pubblica che contenga dati reali.

## 3. Requisiti tecnici

### SEC-01 — WebView e bridge Android

Il bridge è un confine di sicurezza privilegiato.

- Inventariare ogni metodo esposto da `ArtesiaAndroid`: nome, parametri, dati restituiti, side effect e chiamanti previsti.
- Esporre il minor numero possibile di metodi. Non offrire API generiche per leggere/scrivere file, eseguire comandi o navigare liberamente nel filesystem.
- Consentire contenuti privilegiati solo dall'origine locale attesa. Bloccare navigazioni esterne nella WebView privilegiata e aprire eventuali link esterni fuori da essa.
- Non considerare un semplice controllo JavaScript dell'URL una barriera di sicurezza sufficiente.
- Valutare un canale nativo con verifica dell'origine, ad esempio le API compatibili di AndroidX WebKit (`WebViewCompat.addWebMessageListener`), invece di affidarsi a un'interfaccia JavaScript globale quando non necessaria.
- Se `addJavascriptInterface` resta indispensabile, documentarne i limiti, non caricare contenuti remoti nella stessa WebView e ridurre al minimo i metodi esposti.
- Disabilitare accesso a file, file URL cross-origin, content access, mixed content, debugging WebView e navigazioni non necessarie.
- Applicare CSP restrittiva agli asset locali e validare lato Android ogni parametro, percorso, MIME type e dimensione.
- Nessun metodo deve fidarsi di controlli eseguiti soltanto nel frontend.

**Test di accettazione:** tentare chiamate bridge da pagina esterna, iframe, URL non ammesso, input malformati e payload sovradimensionati. Tutti devono essere respinti senza side effect.

### SEC-02 — Importazione ed esportazione ZIP

Gli archivi importati sono input non fidato, anche quando provengono da un altro dispositivo dell'utente.

- Rifiutare percorsi assoluti, segmenti `..`, separatori ambigui, link simbolici e destinazioni fuori dalla directory prevista.
- Applicare limiti configurabili a dimensione compressa, dimensione estratta, numero di file, profondità e rapporto di compressione.
- Rifiutare nomi duplicati o collisioni dopo normalizzazione Unicode/case folding.
- Validare schema, versione, tipi, lunghezze e riferimenti degli oggetti JSON prima di scrivere.
- Non sovrascrivere dati esistenti senza una regola esplicita e una conferma comprensibile.
- Scrivere in area temporanea, verificare integrità e riferimenti, poi effettuare una sostituzione atomica o una transazione.
- In caso di errore o interruzione, mantenere intatto l'archivio precedente.
- Verificare che un archivio non possa introdurre HTML/JS eseguibile o file interpretati come codice.

**Test di accettazione:** ZIP con `../`, percorso assoluto, file duplicati, JSON invalido, immagini corrotte, dimensioni eccessive, rapporto di compressione anomalo, riferimenti mancanti e interruzione durante l'importazione. Nessun file deve uscire dalla directory prevista e nessun dato preesistente deve andare perso.

### SEC-03 — Rete, offline e telemetria

La dichiarazione "offline" deve essere dimostrata.

- Cercare nel codice, nelle dipendenze e nella configurazione tutti gli endpoint, SDK, analytics, crash reporter, font remoti e richieste automatiche.
- Documentare ogni destinazione, finalità, dati trasmessi e condizione che attiva la richiesta.
- Se il prodotto non necessita di rete, rimuovere il permesso Internet e le dipendenze che lo richiedono, dopo aver verificato che aggiornamento/installazione e funzioni previste continuino a funzionare.
- Se una funzione futura necessita di rete, mantenerla disattivata per default e chiedere consenso specifico prima dell'invio.
- Non inviare fotografie, identificativi, cronologia visite o risultati del riconoscimento a servizi remoti senza informativa e scelta esplicita.
- Non includere contenuti personali nei log, negli errori o nei report diagnostici.

**Test di accettazione:** acquisire il traffico di rete durante avvio, consultazione, scatto, riconoscimento, export e import. Documentare tutte le richieste osservate; traffico inatteso blocca la release.

### SEC-04 — Archivio locale e cifratura

IndexedDB e `localStorage` non devono essere descritti come cifrati solo perché risiedono nell'app.

- Mappare tutti i dati persistenti, le copie temporanee, cache, miniature e log.
- Valutare un archivio cifrato gestito dal livello nativo per i dati privati; evitare di lasciare chiavi permanenti nel bundle JavaScript o in `localStorage`.
- Generare chiavi casuali tramite API crittografiche della piattaforma e proteggerle con Android Keystore. Preferire chiavi non esportabili e algoritmi autenticati moderni (ad esempio AES-GCM) tramite librerie mantenute.
- Non inventare una crittografia proprietaria. Documentare algoritmo, parametri, rotazione, gestione nonce, versione del formato e comportamento in caso di errore.
- Distinguere protezione del dispositivo, cifratura dell'archivio e cifratura degli export: sono livelli diversi.
- Definire una strategia di recupero: se la chiave è persa, i dati potrebbero diventare irrecuperabili. Spiegare chiaramente questo rischio all'utente.
- Non registrare chiavi, token o contenuti privati nei log.

**Nota architetturale:** cifrare solo il database non protegge copie già esportate, file in galleria, backup o screenshot. La soluzione deve coprire l'intero ciclo di vita dei dati.

### SEC-05 — Fotografie e metadati

- Archivio privato ARTESIA come comportamento predefinito.
- La copia nella galleria pubblica deve essere un'azione esplicita, distinta dall'importazione nell'archivio.
- Prima della copia pubblica, informare che altre app potrebbero accedere alla fotografia secondo i permessi del dispositivo.
- Rimuovere EXIF e coordinate GPS quando non servono; conservare i metadati artistici separatamente e solo se utili.
- Verificare che miniature, cache, file temporanei e copie di lavoro siano cancellati insieme all'originale quando richiesto.
- Evitare nomi file che contengano nomi di persone, luoghi sensibili o note private.
- Non promettere cancellazione fisica garantita su memoria flash: documentare i limiti di secure deletion e fare affidamento sulla cifratura con eliminazione della chiave quando appropriato.

**Test:** dopo importazione, modifica e cancellazione, cercare le copie in directory private, galleria, cache, miniature e directory temporanee.

### SEC-06 — Sistema di riconoscimento

Prima di integrare il modulo, documentare:

1. Che cosa riconosce: opere, oggetti, testi, luoghi o persone?
2. Dove avviene l'elaborazione: dispositivo, server o combinazione?
3. Quali input vengono inviati e quali output vengono conservati?
4. Quali librerie/modelli sono usati e con quali licenze?
5. Se vengono creati embedding, template, profili o identificatori persistenti.
6. Per quanto tempo restano immagini e risultati intermedi.
7. Come si disattiva la funzione e come si eliminano input e dati derivati.

Requisiti:
- Preferire inferenza locale quando compatibile con prestazioni e qualità.
- Nessun upload silenzioso o addestramento sui contenuti dell'utente.
- Elaborare solo le immagini necessarie e cancellare i temporanei al termine.
- Non associare automaticamente un'identità personale a una fotografia senza una funzione esplicita, una base giuridica e una valutazione specifica.
- Se il riconoscimento identifica persone o usa dati biometrici per identificarle univocamente, fermare il rilascio della funzione finché non siano completate valutazione privacy, necessità, proporzionalità, informativa e verifica degli obblighi applicabili.
- Rendere visibile all'utente quando il riconoscimento è attivo e quali dati produce.

### SEC-07 — Cancellazione, export e backup

- Offrire cancellazione per singola visita, singola fotografia e intero archivio.
- Cancellare anche miniature, cache, risultati derivati, indici e collegamenti orfani.
- Rendere esplicito che export e copie in galleria sono file indipendenti e non vengono cancellati automaticamente dall'app.
- Proteggere gli export privati con cifratura autenticata e una procedura di password/chiave che non invii segreti a server.
- Non memorizzare password di export in chiaro.
- Verificare che `allowBackup=false` sia ancora impostato e che non esistano altri meccanismi di backup non documentati.
- Prevedere un controllo d'integrità e una conferma prima di cancellazioni irreversibili.

### SEC-08 — Dipendenze, build e supply chain

- Inventariare dipendenze npm, librerie Android e modelli di riconoscimento con versioni e licenze.
- Rimuovere pacchetti non usati e aggiornare quelli vulnerabili con modifiche controllate.
- Bloccare le versioni tramite lockfile e registrare la versione degli strumenti di build.
- Non includere keystore, password, token o dati reali nel repository.
- Verificare firma APK, certificato, allineamento e manifest dell'artefatto finale.
- Conservare hash SHA-256 dell'APK distribuito e collegarlo al commit sorgente.
- Ripetere i test sullo stesso APK che verrà distribuito, non soltanto sulla build di sviluppo.

## 4. Modello delle minacce

| Minaccia | Impatto | Controllo principale |
|---|---|---|
| WebView compromessa | Accesso a funzioni native o dati | Bridge minimo, origine verificata, navigazione isolata |
| ZIP ostile | Sovrascrittura o scrittura fuori directory | Validazione, limiti, staging e test |
| Furto/smarrimento dispositivo | Esposizione archivio | Cifratura e gestione chiavi |
| Copie foto in galleria | Esposizione ad altre app | Privato per default, export esplicito |
| Trasmissione inattesa | Perdita di controllo sui dati | Audit traffico e consenso |
| Dipendenza compromessa | Esecuzione di codice malevolo | Inventario, lockfile, aggiornamenti |
| Dati biometrici esposti | Rischio elevato per la persona | Evitare identificazione personale o valutazione dedicata |
| Perdita chiave | Perdita permanente dei dati | Recupero documentato e avviso all'utente |

## 5. Piano di lavoro e consegne

### Blocco A — Verifica prima di modificare
- [ ] Registrare commit e branch esaminati.
- [ ] Inventariare bridge, permessi, storage, endpoint e dipendenze.
- [ ] Mappare il ciclo di vita di una fotografia.
- [ ] Mappare import/export e cancellazione.
- [ ] Esaminare il codice effettivo del riconoscimento appena integrato.

**Consegna:** rapporto con percorsi dei file, prove, gravità e riproduzione dei problemi.

### Blocco B — Correzioni P0
- [ ] Ridurre e proteggere il bridge.
- [ ] Blindare import ZIP e validazione dei payload.
- [ ] Verificare e rimuovere eventuali connessioni non dichiarate.
- [ ] Aggiungere test di regressione per i casi critici.

**Consegna:** patch isolata, test eseguiti, risultati e rischi residui.

### Blocco C — Protezione dati P1
- [ ] Progettare cifratura e gestione chiavi.
- [ ] Separare archivio privato e copia in galleria.
- [ ] Proteggere gli export.
- [ ] Implementare cancellazione coerente di originali e derivati.
- [ ] Documentare recupero e perdita delle chiavi.

**Consegna:** migrazione compatibile, procedura di recupero e test su dati di prova.

### Blocco D — Release gate
- [ ] Testare l'APK firmato destinato alla distribuzione.
- [ ] Verificare traffico di rete e permessi effettivi.
- [ ] Verificare firma e hash.
- [ ] Pubblicare un rapporto con problemi risolti, aperti e non verificati.

Nessuna fase autorizza automaticamente push su `main`, merge o pubblicazione. Chiedere approvazione al proprietario prima di queste operazioni.

## 6. Formato obbligatorio del rapporto dello sviluppatore

Per ogni problema:
- ID requisito;
- gravità e motivazione;
- file e righe interessate;
- commit analizzato;
- scenario riproducibile;
- correzione proposta o applicata;
- test e comando effettivamente eseguito;
- risultato osservato;
- rischio residuo;
- eventuale impatto su compatibilità, migrazione o prestazioni.

Distinguere sempre tra **non verificato**, **verificato**, **corretto**, **test superato** e **rischio accettato**.

## 7. Riferimenti

- OWASP MASVS: https://mas.owasp.org/MASVS/
- OWASP MASTG: https://mas.owasp.org/MASTG/
- Android Security Best Practices: https://developer.android.com/privacy-and-security/security-best-practices
- Android Keystore: https://developer.android.com/privacy-and-security/keystore
- Android WebView guidance: https://developer.android.com/develop/ui/views/layout/webapps/webview
- GDPR, Regolamento (UE) 2016/679: https://eur-lex.europa.eu/eli/reg/2016/679/oj

Questi riferimenti sono punti di verifica, non attestano che ARTESIA li soddisfi.

---

**Messaggio allo sviluppatore:** partire dal Blocco A. Non introdurre subito una libreria di cifratura o cambiare il formato dei dati senza prima mappare tutte le copie e le dipendenze. Prima produrre evidenza dello stato attuale; poi proporre una patch piccola, testabile e compatibile. Il riconoscimento è in integrazione: non assumere che sia locale finché codice, dipendenze e traffico non lo dimostrano.
