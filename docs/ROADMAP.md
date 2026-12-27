# ARTESIA — Roadmap

Le fasi seguono quelle indicate dall'utente. Ogni voce è verificabile: una funzione è "completata" solo se è collegata al database e provata.

## Fase 1 — MVP funzionante (in corso)

| Funzione | Stato |
|---|---|
| Database con migrazioni | Pianificata |
| Interfaccia principale con ricerca, ultimi inserimenti, ultime visite | Pianificata |
| Archivio delle opere con scheda strutturata | Pianificata |
| Inserimento manuale per tutti i tipi di entità | Pianificata |
| Caricamento fotografie con miniature e rimozione dei metadati | Pianificata |
| Schede degli artisti | Pianificata |
| Ricerca full-text con filtri combinabili | Pianificata |
| Collezioni personali, appunti, voti, tag | Pianificata |
| Diario delle visite con opere incontrate | Pianificata |
| Fonti e affidabilità | Pianificata |
| Backup, ripristino, esportazione e importazione JSON | Pianificata |
| Autenticazione e protezione dei dati personali | Pianificata |
| PWA installabile con consultazione offline sul PC | Pianificata |

## Fase 2 — Cataloghi, OCR, riconoscimento, mappa

| Funzione | Note tecniche |
|---|---|
| OCR delle targhette | Motore OCR di Windows, lingua italiana, già provato. Chiamata tramite PowerShell. Estrae il testo; autore, titolo, data e tecnica restano da confermare a mano |
| Confronto con le immagini archiviate | Hash percettivo con Pillow: trova la stessa opera in foto quasi identiche, non opere simili |
| Riconoscimento delle opere | Modulo separato. Ogni risultato mostra l'affidabilità e richiede conferma; nessuna identificazione inventata |
| Cataloghi esterni | Un modulo per fonte (Europeana, Wikimedia Commons, Met, Art Institute of Chicago, Rijksmuseum, British Museum, Getty, ICCD). Ogni record conserva fonte, URL, data di consultazione, identificativo e licenza |
| Importazione CSV con mappatura | Stesso motore dei cataloghi: mappa le colonne sui campi di ARTESIA |
| Mappa interattiva | Musei visitati e da visitare, opere per località, luoghi degli artisti. Le tessere non possono venire da un server remoto: serve un atlante locale |

## Fase 3 — Enciclopedia interconnessa e assistente

| Funzione | Note tecniche |
|---|---|
| Contenuti dell'enciclopedia | Movimenti, periodi, scuole, tecniche, soggetti, committenti collegati alle opere |
| Assistente culturale | Risponde usando l'archivio e cita le fonti; distingue fatti, ipotesi e interpretazioni. Provider intercambiabile; LM Studio è il primo |
| Analisi storico-artistica | Confronto tra opere, influenze, percorsi di visita |
| Ricerca avanzata | Soggetto iconografico, periodo, committenza, percorsi |

## Decisioni aperte

- Se installare Tesseract o usare l'OCR di Windows.
- Quale atlante usare per la mappa offline.
- Se attivare HTTPS per l'uso del telefono fuori dalla rete locale.
