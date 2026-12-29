#!/usr/bin/env bash
# Costruisce e firma ARTESIA B senza Gradle, con gli strumenti Android dei pacchetti Ubuntu:
#   apt-get install aapt zipalign apksigner dalvik-exchange android-sdk-platform-23 default-jdk
#
#   KEYSTORE=/percorso/artesia-b.jks KEYSTORE_PASS=... ./build.sh
#
# La chiave di firma resta FUORI dal repository e va conservata per gli aggiornamenti.
set -euo pipefail
cd "$(dirname "$0")"

ANDROID_JAR="${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}"
: "${KEYSTORE:?indica il file delle chiavi}"
: "${KEYSTORE_PASS:?indica la password delle chiavi}"

(cd ../mobile && npm run build)

mkdir -p build
work="$(mktemp -d build/lavoro.XXXXXX)"
mkdir -p "$work/gen" "$work/classes" "$work/assets/www"
cp -R ../mobile/dist/. "$work/assets/www/"

aapt package -f -m -J "$work/gen" -M AndroidManifest.xml -S res -I "$ANDROID_JAR"
find src "$work/gen" -name '*.java' >"$work/sources.txt"
javac -Xlint:-options -encoding utf-8 -source 8 -target 8 \
  -bootclasspath "$ANDROID_JAR" -d "$work/classes" "@$work/sources.txt"
dalvik-exchange --dex --min-sdk-version=24 --output="$work/classes.dex" "$work/classes"

# resources.arsc non compresso: Android 11 e successivi lo pretendono
aapt package -f -M AndroidManifest.xml -S res -A "$work/assets" -0 arsc -I "$ANDROID_JAR" -F "$work/unsigned.apk"
(cd "$work" && aapt add unsigned.apk classes.dex >/dev/null)
zipalign -f -p 4 "$work/unsigned.apk" "$work/aligned.apk"
apksigner sign --ks "$KEYSTORE" --ks-pass env:KEYSTORE_PASS --key-pass env:KEYSTORE_PASS \
  --out build/ARTESIA-B.apk "$work/aligned.apk"
apksigner verify build/ARTESIA-B.apk
rm -rf "$work"
echo "APK pronto: $(pwd)/build/ARTESIA-B.apk"
