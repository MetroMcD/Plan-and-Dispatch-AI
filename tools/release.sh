#!/usr/bin/env bash
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
# Release-Build: prüft, baut für amd64 + arm64 und veröffentlicht auf Wunsch.
#
# Ohne --push wird nur gebaut und geprüft — nichts verlässt den Rechner.
# Veröffentlicht wird ausschließlich mit ausdrücklichem --push.
#
#   tools/release.sh                      # bauen + prüfen (Standard, harmlos)
#   tools/release.sh --push               # hochladen (Standard: nur Docker Hub)
#   REGISTRIES="hub ghcr" tools/release.sh --push    # beide
#   REGISTRIES=ghcr       tools/release.sh --push    # nur ghcr.io
#   NAMESPACE=meinkonto   tools/release.sh --push
#
# Voraussetzung für --push: bei der jeweiligen Registry angemeldet.
#   Docker Hub:  docker login
#   ghcr.io:     docker login ghcr.io -u <github-benutzer>
#                (Passwort = GitHub-Token mit der Berechtigung write:packages)
# Die Anmeldung erfolgt einmalig von Hand — sie gehört nicht in dieses Skript.
set -euo pipefail

cd "$(dirname "$0")/.."

NAMESPACE="${NAMESPACE:-plananddispatchai}"
NAME="${NAME:-plan-and-dispatch-ai}"
PLATTFORMEN="${PLATTFORMEN:-linux/amd64,linux/arm64}"
# Standard bewusst nur Docker Hub: ghcr.io braucht eine eigene Anmeldung,
# und ein fehlgeschlagener Zweit-Push würde den geglückten ersten verschleiern.
REGISTRIES="${REGISTRIES:-hub}"
PUSH=0
[ "${1:-}" = "--push" ] && PUSH=1

VERSION="$(python3 -c 'import config; print(config.APP_VERSION)')"
MAJOR="${VERSION%%.*}"
# Das Image steht unter der AGPL; der Quellcode wird erst mit 3.0 öffentlich.
if [ "$PUSH" = 1 ] && [ "$MAJOR" -lt 3 ]; then
    echo "Abbruch: Veröffentlichen erst ab 3.0, zusammen mit dem Quellcode." >&2
    exit 1
fi
DATUM="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "── Plan and Dispatch AI ─ Release $VERSION ─────────────────────────────"
echo "   Plattformen: $PLATTFORMEN"
ZIELE=()
for r in $REGISTRIES; do
    case "$r" in
        hub)  ZIELE+=("$NAMESPACE/$NAME") ;;
        ghcr) ZIELE+=("ghcr.io/$NAMESPACE/$NAME") ;;
        *)    echo "Unbekannte Registry: $r (erlaubt: hub, ghcr)" >&2; exit 1 ;;
    esac
done
echo "   Ziele:       ${ZIELE[*]}"
echo "   Tags:        $VERSION · $MAJOR · latest"
[ "$PUSH" = 1 ] && echo "   Modus:       VERÖFFENTLICHEN" || echo "   Modus:       nur bauen (kein Upload)"
echo

echo "── Prüfungen ──────────────────────────────────────────────────────────"
python3 -c "import config, db, ai_classifier, bridges, auth, admin, agents, ingest, routes, mcp, outlook, customer_match, backup, app; print('Module laden: OK')"
python3 tools/check_api_doc.py
python3 tools/check_prompts.py
python3 tools/check_release.py --release
for f in static/*.js; do node --check "$f"; done && echo "JavaScript: OK"
echo

# Ein Builder, der mehrere Architekturen kann (der Standard-Builder kann es nicht)
if ! docker buildx inspect pnd-builder >/dev/null 2>&1; then
    echo "── Multi-Arch-Builder wird angelegt ───────────────────────────────────"
    docker buildx create --name pnd-builder --driver docker-container >/dev/null
fi

TAGS=()
for ziel in "${ZIELE[@]}"; do
    TAGS+=(-t "$ziel:$VERSION" -t "$ziel:$MAJOR" -t "$ziel:latest")
done

echo "── Bauen ──────────────────────────────────────────────────────────────"
docker buildx build --builder pnd-builder \
    --platform "$PLATTFORMEN" \
    --build-arg APP_VERSION="$VERSION" \
    --build-arg BUILD_DATE="$DATUM" \
    "${TAGS[@]}" \
    $( [ "$PUSH" = 1 ] && echo --push || echo --load=false ) \
    .

if [ "$PUSH" = 1 ]; then
    echo
    echo "── Veröffentlicht ─────────────────────────────────────────────────────"
    docker buildx imagetools inspect "${ZIELE[0]}:$VERSION" | head -20
    echo
    echo "Nicht vergessen:  git tag v$VERSION && git push origin v$VERSION"
else
    echo
    echo "Gebaut und geprüft, nichts hochgeladen. Zum Veröffentlichen: $0 --push"
fi
