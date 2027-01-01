# Base-Image auf den Digest festgenagelt: derselbe Tag zeigt sonst morgen auf ein
# anderes Image, womit weder der Build reproduzierbar noch eine Schwachstellen-
# Aussage haltbar wäre. Bei jedem Release bewusst aktualisieren (docker buildx
# imagetools inspect python:3.12-slim) und danach neu scannen.
FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

# Von tools/release.sh gesetzt; ohne Angabe bleibt das Label leer statt zu lügen.
ARG APP_VERSION=""
ARG BUILD_DATE=""

LABEL org.opencontainers.image.title="Plan and Dispatch AI" \
      org.opencontainers.image.description="Aufgaben-Dispatching-Board mit KI-Unterstuetzung fuer Projekt- und Serviceteams - selbst gehostet, Daten bleiben im eigenen Netz." \
      org.opencontainers.image.version="$APP_VERSION" \
      org.opencontainers.image.created="$BUILD_DATE" \
      org.opencontainers.image.authors="Rene Muenz <info@dispatcher-ai.de>" \
      org.opencontainers.image.vendor="Rene Muenz" \
      org.opencontainers.image.url="https://dispatcher-ai.de" \
      org.opencontainers.image.source="https://github.com/MetroMcD/Plan-and-Dispatch-AI" \
      org.opencontainers.image.documentation="https://dispatcher-ai.de" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"

WORKDIR /app

# Sicherheitsaktualisierungen der Distribution einspielen. Das Base-Image wird
# seltener neu gebaut als Debian Patches veröffentlicht; ohne diesen Schritt
# schleppt ein veröffentlichtes Image bekannte Lücken mit, für die es längst
# einen Fix gibt (zuletzt 9 Stück in util-linux — dem Paket, aus dem wir setpriv
# verwenden). Nur Upgrades, keine neuen Pakete.
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

# Unprivilegierter Anwendungsbenutzer mit fester UID/GID — fest, weil die
# Besitzrechte im Datenvolume darauf verweisen und über Updates hinweg gleich
# bleiben müssen. Der Wert steht auch in docker-entrypoint.sh.
# Eigenes, beschreibbares Home: setpriv wechselt zwar die Benutzerkennung, lässt
# $HOME aber unverändert auf /root stehen — dort darf UID 10001 nichts anlegen.
# Siehe das ENV HOME weiter unten; /app scheidet als Home aus, weil es bewusst
# nur lesbar ist (chmod a=rX).
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid 10001 --home-dir /home/app --create-home app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py wsgi.py config.py db.py auth.py admin.py agents.py ingest.py routes.py ai_classifier.py bridges.py hubspot.py mcp.py outlook.py customer_match.py holidays_de.py backup.py offsite.py export_xlsx.py pageutil.py calendar_feed.py helpkb.py prompt_guard.py account.py twofa.py mailer.py calendars.py calendar_sources.py series.py briefings.py skills.py docread.py orders.py API_INGEST.md API_INGEST.en.md MCP.md MCP.en.md OUTLOOK_API.md OUTLOOK_API.en.md INSTALL.md INSTALL.en.md Impressum.md LICENSE LICENSE-AND-NOTICES.md LICENSE-AND-NOTICES.de.md THIRD-PARTY-NOTICES.md ./
COPY static/ static/
COPY pages/ pages/
# Outlook-Add-in (Office.js-Oberfläche) — serviert unter /outlook-addin/
COPY outlook-addin/ outlook-addin/
# Handbuch und Anleitung „So funktioniert's“ (docs/site) — serviert unter /help/ und /guide/
COPY docs/site/help/ help/
COPY docs/site/guide/ guide/

# Dateirechte vereinheitlichen. Im Repo liegen etliche Dateien und Verzeichnisse
# mit 600/700 (nur für den Eigentümer lesbar); COPY übernimmt diese Rechte
# unverändert. Solange der Container als root lief, fiel das nie auf — der
# unprivilegierte Anwendungsbenutzer könnte den eigenen Programmcode sonst nicht
# lesen. a=rX macht alles lesbar und Verzeichnisse betretbar, ohne etwas
# ausführbar zu machen; Eigentümer bleibt root, damit die Anwendung ihren
# eigenen Code nicht verändern kann.
RUN chmod -R a=rX /app

COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

# HOME muss explizit gesetzt sein: setpriv erbt die Umgebung von root, sonst
# landet $HOME bei /root und jeder Schreibversuch dorthin scheitert. gunicorn 26
# legt z.B. den Socket seines Control-Servers unter $HOME/.gunicorn an und
# protokolliert beim Start sonst "Permission denied: '/root/.gunicorn'".
ENV DATA_DIR=/data \
    PORT=5050 \
    HOME=/home/app

EXPOSE 5050

HEALTHCHECK --interval=60s --timeout=5s --start-period=15s --retries=3 \
  CMD python3 -c "import urllib.request,os;urllib.request.urlopen(f\"http://localhost:{os.environ.get('PORT','5050')}/healthz\", timeout=4)" || exit 1

# Der Entrypoint übergibt bei Bedarf die Besitzrechte am Datenvolume und wechselt
# dann auf den Benutzer "app". Er gilt auch für den backup-Service, der im Compose
# nur das CMD ersetzt (siehe docker-entrypoint.sh).
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]

# 1 Worker (SQLite = Single-Writer), viele Threads (LLM-Calls blocken lange),
# Timeout 300s damit gunicorn Classify-/Import-Requests nicht killt.
# "exec" ist wichtig: ohne das bleibt die Shell Prozess 1, bekommt beim Stoppen
# das SIGTERM und reicht es NICHT an gunicorn weiter — Docker bricht dann nach
# 10 s hart ab (Exit 137), laufende Anfragen gehen verloren. Mit exec ersetzt
# gunicorn die Shell und fährt selbst sauber herunter.
CMD ["sh", "-c", "exec gunicorn -w 1 --threads 16 --timeout 300 -b 0.0.0.0:${PORT} wsgi:app"]
