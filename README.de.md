<img src="https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/assets/plan-and-dispatch-ai-icon.png" alt="Plan and Dispatch AI" width="120" align="right">

# Plan and Dispatch AI

*[English version](README.md)*

Aufgaben-Dispatching-Board für Projekt- und Serviceteams — als Docker-Container
für das eigene Netz. Kein Cloud-Zwang: die Daten bleiben in einem SQLite-Volume
auf Ihrem Server, die KI-Anbindung ist optional und kann lokal laufen.

## Schnellstart

```bash
mkdir plan-and-dispatch-ai && cd plan-and-dispatch-ai
curl -O https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/docker-compose.yml
curl -O https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/Caddyfile
curl -o .env.example https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/.env.example
cp .env.example .env
nano .env          # ADMIN_PASSWORD eintragen — ohne den Wert startet nichts

# ADMIN_PASSWORD in der .env setzen — ohne das startet der Stack nicht
docker compose up -d
```

Danach `http://<server>:5050` bzw. `https://<server>:5443` öffnen und anmelden.
Vollständige Anleitung inklusive Offline-Installation, KI-Anbindung, Sicherung
und Updates: **[INSTALL.md](INSTALL.md)**

## Was es kann

- **Kanban-Board** mit einer Spalte je Mitarbeiter, Mehrbenutzer-Login,
  Team-Filter und persönlichem Spalten-Layout
- **KI-Dispatching:** neue Aufgaben werden klassifiziert, im Aufwand geschätzt und
  dem passenden Mitarbeiter zugeordnet — mit Kapazitätsprüfung, damit niemand
  überbucht wird
- **Auslastungssicht** als Matrix Mitarbeiter × Woche
- **Projektplan** mit Meilensteinen und **Soll/Ist-Vergleich** gegen die erfasste Zeit
- **Zeiterfassung** je Ticket mit Budgetprüfung
- **Anbindungen:** Push-API für ERP-/Ticketsysteme, HubSpot, Outlook-Add-in
  (E-Mail → Aufgabe), Excel-/CSV-Import, MCP-Server für KI-Clients
- **Betrieb:** nächtliche Sicherung, Sicherung und Rücksicherung im Admin-Bereich,
  HTTPS über Caddy, Healthcheck, Login-Sperre nach Fehlversuchen

## KI ist optional

Ohne KI-Anbindung funktioniert das Board vollständig; die Klassifizierung fällt
dann auf eine Stichwortlogik zurück. Wer KI nutzt, hat die Wahl zwischen einem
lokalen Modell (LM Studio, Ollama — die Daten verlassen den Rechner nicht) und
einem Anbieter (OpenAI, Azure, Anthropic).

## Aus dem Quellcode bauen

Flask und SQLite, reines JavaScript, kein Build-Schritt und kein npm.

```bash
git clone https://github.com/MetroMcD/Plan-and-Dispatch-AI.git
cd Plan-and-Dispatch-AI
cp .env.example .env                      # ADMIN_PASSWORD eintragen
docker build -t plan-and-dispatch-ai:local .
IMAGE=plan-and-dispatch-ai:local docker compose up -d
```

Tests (Python 3.12, Wegwerf-Datenbank): `pip install -r requirements.txt`, dann
`python3 tests/run_all.py`.

Wer eine geänderte Fassung betreibt, trägt in der `.env` unter `SOURCE_CODE_URL` die
Adresse des eigenen Quellcodes ein. Sie erscheint für alle Benutzer unter „Über diese App“.

## Lizenz und Status

Freie Software unter der **GNU Affero General Public License, Version 3 oder
später** ([LICENSE](LICENSE)): nutzen, ändern und weitergeben ist erlaubt, auch
gewerblich. Wer eine geänderte Fassung weitergibt oder über ein Netzwerk anbietet,
muss deren Quellcode unter derselben Lizenz bereitstellen. Name und Logo sind davon
ausgenommen. Einzelheiten: **[LICENSE-AND-NOTICES.de.md](LICENSE-AND-NOTICES.de.md)**.

Dies ist ein privates Nebenprojekt einer Privatperson, kein Unternehmen. Es gibt
keine Zusicherung von Verfügbarkeit oder Unterstützung. Fehlerberichte und Beiträge
sind willkommen (siehe [CONTRIBUTING.de.md](CONTRIBUTING.de.md)). Entwickelt gemeinsam mit
Claude (Anthropic).

Änderungen je Version: **[CHANGELOG.md](CHANGELOG.md)**
