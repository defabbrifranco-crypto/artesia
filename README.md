# artesia

## ARTESIA

Enciclopedia personale dell'arte e diario delle visite ai musei. Funziona sul proprio computer:
i dati restano nella cartella `data`.

### Avvio su Windows

1. Serve Python 3.12 o più recente.
2. Scarica il progetto (pulsante **Code**, poi **Download ZIP**) ed estrailo.
3. Doppio clic su `Avvia ARTESIA.bat`. La prima volta scarica i componenti.

Altre istruzioni, anche per usarla dal telefono, sono in `LEGGIMI AVVIO.txt`.

### App per Android

Per i musei c'è un'app che funziona sul telefono, senza computer e senza rete:
visite, foto, appunti, schede e voti. Si scarica da
<https://defabbrifranco-crypto.github.io/artesia/> (Android 7 o più recente) e le visite
si portano poi sul PC con «Importa dal telefono» nelle Impostazioni.

I sorgenti sono in `mobile/` (l'interfaccia) e `android/` (il guscio che la rende
installabile; per ricostruire l'APK vedi `android/build.sh`).
