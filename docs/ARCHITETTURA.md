# ARTESIA — Architettura

## Principi

1. **Locale prima di tutto.** Il database, le foto e l'interfaccia stanno sul PC dell'utente. I servizi esterni sono moduli opzionali: se mancano, l'applicazione funziona lo stesso.
2. **Niente simulazioni.** Ogni modulo non disponibile è dichiarato tale nell'interfaccia e nell'API. Non ci sono pulsanti che fingono.
3. **Fatti e interpretazioni separati.** Ogni informazione può portare una fonte e uno statuto (documentato, attribuito, ipotesi, interpretazione).
4. **Estendibile per registro.** Tipi di entità, campi e tipi di relazione sono definiti in un registro; aggiungerne uno non richiede di riscrivere l'applicazione.

## Stack

| Livello | Scelta | Motivo |
|---|---|---|
| Frontend | React + TypeScript, Vite | Richiesto dall'utente; build statica servita dal backend |
| Routing e dati | React Router, TanStack Query | Navigazione e cache delle ricerche |
| Stile | CSS scritto a mano con variabili | Nessuna dipendenza da CDN; controllo completo su tema chiaro e scuro |
| Icone e font | Lucide, font da pacchetti npm | Tutto incorporato nella build, nessuna risorsa remota |
| Backend | Python 3.15, FastAPI | Richiesto dall'utente; API REST documentate da OpenAPI |
| ORM e migrazioni | SQLAlchemy 2, Alembic | SQLite oggi, PostgreSQL domani senza riscrivere le query |
| Database | SQLite con FTS5 | File singolo, backup semplice, ricerca full-text integrata |
| Immagini | Pillow | Ridimensionamento, rimozione dei metadati, miniature |
| Elaborazione delle immagini | Sincrona, durante il caricamento | Le miniature sono generate subito; una coda di lavori in background sarà introdotta con l'OCR |
| Test | pytest, TestClient | |

## Struttura del progetto

```
ARTESIA/
  backend/
    artesia/
      __main__.py        riga di comando (serve, migrate, backup, restore, export, import, password)
      app.py             fabbrica dell'applicazione FastAPI
      config.py          impostazioni (config.toml e variabili d'ambiente)
      db.py              motore e sessioni
      models.py          modello dati
      kinds.py           registro dei tipi di entità, dei campi e delle relazioni
      schemas.py         contratti dell'API
      errors.py          gestione uniforme degli errori
      logging_setup.py   log su file e console
      security.py        password, sessioni, controllo dell'origine
      jobs.py            coda dei lavori
      storage.py         salvataggio immagini e miniature
      search.py          indice full-text
      routers/           endpoint per area funzionale
      services/          logica di dominio
      modules/           interfacce dei moduli futuri (OCR, riconoscimento, cataloghi, IA)
    alembic/             migrazioni
    tests/
  frontend/
    src/
      api/               client HTTP, tipi, hook
      components/        componenti riutilizzabili
      pages/             pagine
      i18n/              dizionari per lingua
      styles/            variabili e stili
    public/              manifest PWA, icone, service worker
  data/                  database, foto, backup, log (non versionato)
  docs/
  scripts/               avvio, build, backup
```

## Modello dati

Tutte le entità dell'enciclopedia condividono una tabella `entities` (nome, sintesi, descrizione, date, campi aggiuntivi) e hanno un tipo (`kind`). I tipi con dati strutturati hanno una tabella collegata: `artworks`, `artists`, `museums`, `places`. Gli altri tipi (movimento, periodo, scuola, tecnica, soggetto, committente, corrente) usano i campi comuni.

Le relazioni esplicite stanno in `relations` e collegano due entità qualsiasi con un tipo dal registro (`influenced`, `teacher_of`, `commissioned_by`, `uses_technique`, `depicts`, …).

| Tabella | Contenuto |
|---|---|
| `entities` | Nodo dell'enciclopedia |
| `artworks`, `artists`, `museums`, `places` | Campi specifici |
| `relations` | Relazioni tra entità |
| `sources`, `assertions` | Fonti e informazioni con statuto e affidabilità |
| `photos` | Immagini collegate a opere o visite |
| `collections`, `collection_items` | Collezioni personali |
| `user_entries`, `notes`, `tags`, `entity_tags` | Dati personali: voto, preferito, appunti, tag |
| `visits`, `visit_items` | Diario museale |
| `app_settings` | Impostazioni interne |
| `sessions`, `auth_config` | Autenticazione |
| `search_index` | Indice full-text FTS5 |

### Fatti e interpretazioni

La scheda dell'opera separa i campi in sezioni con statuto diverso: *Descrizione documentata* (iconografia, contesto storico, curiosità) e *Analisi e interpretazione* (analisi stilistica, interpretazione critica). La tabella `assertions` registra, per ogni campo, il valore, la fonte, lo statuto e l'affidabilità; più fonti sullo stesso campo restano distinte.

## Flusso dei dati

```
Browser (React)  ──HTTP JSON──▶  FastAPI  ──▶  servizi  ──▶  SQLAlchemy  ──▶  SQLite
        ▲                             │                                    │
        │                             ├──▶  storage immagini (Pillow)       │
        │                             └──▶  coda lavori (thread)  ──────────┘
        └── file statici e immagini ───────────────────────────────────────┘
```

Il frontend compilato è servito dal backend stesso: un solo processo, un solo indirizzo, nessun CORS.

## API

REST su `/api`, JSON, errori in formato uniforme `{ "error": { "code", "message", "details" } }`. La specifica OpenAPI è esposta su `/api/openapi.json` e consultabile nella pagina **API** dell'applicazione, senza risorse esterne.

| Area | Percorso |
|---|---|
| Stato e moduli | `/api/health`, `/api/modules` |
| Registro | `/api/kinds` |
| Entità | `/api/entities`, `/api/entities/{id}`, `/api/entities/{id}/related` |
| Relazioni | `/api/relations` |
| Ricerca | `/api/search` |
| Foto | `/api/photos`, `/api/photos/{id}/image?variant=` |
| Dati personali | `/api/entities/{id}/personal`, `/api/entities/{id}/notes` |
| Collezioni | `/api/collections` |
| Diario | `/api/visits`, `/api/timeline` |
| Fonti | `/api/sources`, `/api/entities/{id}/assertions` |
| Sistema | `/api/system/backup`, `/api/system/restore`, `/api/system/export`, `/api/system/import` |
| Autenticazione | `/api/auth/*` |

## Moduli futuri

`modules/base.py` definisce le interfacce (`OcrEngine`, `ImageMatcher`, `Recognizer`, `CatalogProvider`, `AiProvider`) e un registro che espone lo stato di ciascun modulo. Nella Fase 1 nessun modulo di riconoscimento è attivo; lo stato è consultabile nella pagina Impostazioni.

## Sicurezza e dati personali

- **Autenticazione.** Password con `scrypt` e sale casuale, sessioni in database con token conservato come hash. La password è facoltativa su localhost e **obbligatoria** quando il server ascolta in rete locale.
- **CSRF.** Cookie `SameSite=Lax` e controllo dell'intestazione `Origin` sulle richieste che modificano dati.
- **Caricamenti.** Limite di dimensione, verifica dell'immagine con Pillow, nome file generato dal server (nessun percorso fornito dal client).
- **Metadati.** Le immagini mostrate sono rigenerate senza EXIF; il file originale resta privato.
- **Intestazioni.** `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
- **Log.** Nessun contenuto personale: solo metodo, percorso senza parametri, stato e durata.

## Backup

Un backup è un file ZIP con il database (copia coerente tramite l'API di backup di SQLite), le immagini e un manifest con checksum. Il ripristino verifica il manifest, crea un backup di sicurezza dello stato corrente e poi sostituisce database e immagini.

## Modalità offline

Sul PC, con il server spento, il service worker serve la pagina e le schede già consultate. Sul telefono in rete locale l'applicazione funziona solo con il PC acceso e raggiungibile (scelta dell'utente): per l'uso fuori casa servirebbe HTTPS con certificato locale.
