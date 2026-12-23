#!/bin/bash
# Masal APK: ./derle.sh SÜRÜM KOD [ANAHTAR.jks]  (şifre: MASAL_KS_PASS) → cikti/Masal-SÜRÜM.apk. İmza anahtarı bu depoya KONMAZ.
set -eo pipefail
cd "$(dirname "$0")"; V=$1; C=$2; KS=$3
SDK=${ANDROID_HOME:-/opt/sdk}; BT=$SDK/build-tools/35.0.0; JAR=$SDK/platforms/android-35/android.jar
W=$(mktemp -d); mkdir -p cikti "$W/cls" "$W/gen"
"$BT/aapt2" compile --dir res -o "$W/res.zip"
"$BT/aapt2" link -o "$W/a.apk" -I "$JAR" --manifest AndroidManifest.xml --java "$W/gen" --min-sdk-version 26 --target-sdk-version 35 --version-code "$C" --version-name "$V" "$W/res.zip"
javac -nowarn -source 17 -target 17 -classpath "$JAR" -d "$W/cls" $(find src "$W/gen" -name '*.java') 2>&1 | grep -v "warning\|Note\|Picked" || true
"$BT/d8" --release --min-api 26 --lib "$JAR" --output "$W" $(find "$W/cls" -name '*.class')
(cd "$W" && zip -q a.apk classes.dex)
"$BT/zipalign" -f 4 "$W/a.apk" "$W/b.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass env:MASAL_KS_PASS --v4-signing-enabled false --out "cikti/Masal-$V.apk" "$W/b.apk"
"$BT/apksigner" verify --print-certs "cikti/Masal-$V.apk" | head -2; ls -l cikti
