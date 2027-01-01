#!/bin/sh
# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
# Startskript des Containers — sorgt dafür, dass die Anwendung als
# unprivilegierter Benutzer läuft, ohne dass bestehende Installationen
# von Hand angefasst werden müssen.
#
# Ablauf, wenn der Container (wie üblich) als root startet:
#   1. Datenverzeichnis anlegen, falls es noch nicht existiert.
#   2. Gehört darin noch etwas root — der Fall bei jeder Installation, die vor
#      dieser Version angelegt wurde —, werden die Besitzrechte EINMALIG an den
#      Anwendungsbenutzer übergeben. Danach ist der Test negativ und es passiert
#      nichts mehr.
#   3. Rechte ablegen und den eigentlichen Befehl ausführen.
#
# Wurde der Container bereits unprivilegiert gestartet (docker run --user,
# `user:` im Compose), ist nichts zu tun: dann fehlen die Rechte für Schritt 2
# ohnehin, und der Aufruf läuft unverändert durch.
#
# Der Befehl kommt als Argument herein (CMD im Dockerfile bzw. `command:` im
# Compose — der backup-Service überschreibt ihn mit "python backup.py"), deshalb
# wird er unverändert durchgereicht.
set -e

VERZEICHNIS="${DATA_DIR:-/data}"
BENUTZER_UID=10001
BENUTZER_GID=10001

if [ "$(id -u)" = "0" ]; then
    mkdir -p "$VERZEICHNIS"

    # -quit bricht beim ersten Treffer ab: der Normalfall (nichts zu tun) kostet
    # so auch bei vielen Sicherungsdateien im Volume kaum Zeit.
    if [ -n "$(find "$VERZEICHNIS" ! -user "$BENUTZER_UID" -print -quit 2>/dev/null)" ]; then
        echo "entrypoint: Besitzrechte an $VERZEICHNIS werden einmalig auf app übergeben ..."
        # Schlägt fehl, wenn jemand ein Verzeichnis vom Host einbindet, dessen
        # Rechte der Container nicht ändern darf. Das ist kein Abbruchgrund:
        # stimmt die UID auf dem Host bereits, läuft alles; stimmt sie nicht,
        # ist die Fehlermeldung der Anwendung aussagekräftiger als unsere.
        chown -R "$BENUTZER_UID:$BENUTZER_GID" "$VERZEICHNIS" || \
            echo "entrypoint: WARNUNG — Besitzrechte an $VERZEICHNIS ließen sich nicht ändern."
    fi

    # setpriv statt gosu/su-exec: liegt als Teil von util-linux bereits im
    # Base-Image, spart also ein zusätzliches Paket. Es ersetzt sich selbst durch
    # den Zielprozess (kein Zwischen-Elternprozess), damit Signale und der
    # Exit-Code unverändert bei Docker ankommen.
    # Es wechselt nur die Benutzerkennung — die Umgebung bleibt die von root,
    # $HOME also bei /root, wo UID 10001 nichts schreiben darf. Deshalb setzt das
    # Dockerfile HOME=/home/app; hier nichts nachbessern, sonst stehen zwei
    # Quellen für denselben Wert.
    exec setpriv --reuid="$BENUTZER_UID" --regid="$BENUTZER_GID" \
                 --init-groups --inh-caps=-all --no-new-privs -- "$@"
fi

exec "$@"
