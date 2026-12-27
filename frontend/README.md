# Interfaccia di ARTESIA

React e TypeScript, compilati con Vite. La versione compilata (`dist/`) è già inclusa ed è servita dal
backend: per usare ARTESIA non serve Node.

## Modificarla

```
npm install
npm run dev     # con il backend acceso su http://127.0.0.1:8000
npm run build   # controlla i tipi e aggiorna dist/
```

Dopo una modifica va rifatto `npm run build`, altrimenti ARTESIA continua a mostrare la versione vecchia.

## Struttura

| Percorso | Contenuto |
|---|---|
| `src/api` | client HTTP, tipi e hook |
| `src/components` | componenti riutilizzati da più pagine |
| `src/pages` | una pagina per file |
| `src/styles/app.css` | colori (chiaro e scuro), caratteri e impaginazione |
| `pwa/sw.js` | modello del service worker; l'elenco dei file lo inserisce `vite.config.ts` |
| `public` | manifest e icone |

I campi delle schede, le etichette e i tipi di relazione arrivano da `GET /api/kinds`: un campo aggiunto nel
registro del backend compare da solo in modulo e scheda.

## Differenze rispetto ad ARCHITETTURA.md

- I testi sono scritti in italiano direttamente nei componenti: non ci sono i dizionari in `src/i18n`.
  Per una seconda lingua andranno estratti.
- Il service worker sta in `pwa/`, non in `public/`, perché viene completato durante la compilazione.
- L'avvio è `avvia.py` nella cartella principale (con i due file `.bat`), non in `scripts/`.
