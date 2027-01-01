<img src="https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/assets/plan-and-dispatch-ai-icon.png" alt="Plan and Dispatch AI" width="120" align="right">

# Plan and Dispatch AI

*[Deutsche Fassung](README.de.md)*

A task dispatching board for project and service teams, packaged as a Docker
container for your own network. No cloud dependency: your data stays in a SQLite
volume on your server, and the AI features are optional and can run locally.

## Quick start

```bash
mkdir plan-and-dispatch-ai && cd plan-and-dispatch-ai
curl -O https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/docker-compose.yml
curl -O https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/Caddyfile
curl -o .env.example https://raw.githubusercontent.com/MetroMcD/Plan-and-Dispatch-AI/main/.env.example
cp .env.example .env
nano .env          # set ADMIN_PASSWORD — nothing starts without it

# Set ADMIN_PASSWORD in .env — the stack refuses to start without it
docker compose up -d
```

Then open `http://<server>:5050` or `https://<server>:5443` and sign in. Full
instructions, including offline installation, AI setup, backups and updates:
**[INSTALL.en.md](INSTALL.en.md)**

Available for **linux/amd64** and **linux/arm64**.

## What it does

- **Kanban board** with one column per team member, multi-user login, team
  filtering and a per-account column layout
- **AI dispatching:** incoming tasks get classified, estimated and assigned to
  the right person — with a capacity check, so nobody gets overbooked
- **Workload view** as a matrix of people against weeks
- **Project plan** with milestones and a **planned/actual comparison** against
  recorded time
- **Time tracking** per ticket, with budget checks
- **Integrations:** push API for ERP and ticketing systems, HubSpot connector,
  Outlook add-in (turn an email into a task), Excel/CSV import, MCP server for
  AI clients
- **Operations:** nightly backups, backup and restore from the admin area,
  HTTPS via Caddy, health check, login lockout after failed attempts

The interface is available in English and German, switchable per user.

## AI is optional

The board works fully without an AI endpoint; classification then falls back to
keyword matching. If you do use AI, you choose the provider: a local model
(LM Studio, Ollama — nothing leaves your machine) or a hosted one (OpenAI, Azure,
Anthropic).

## Build from source

Flask and SQLite, plain JavaScript, no build step and no npm.

```bash
git clone https://github.com/MetroMcD/Plan-and-Dispatch-AI.git
cd Plan-and-Dispatch-AI
cp .env.example .env                      # set ADMIN_PASSWORD
docker build -t plan-and-dispatch-ai:local .
IMAGE=plan-and-dispatch-ai:local docker compose up -d
```

Tests (Python 3.12, throwaway database): `pip install -r requirements.txt`, then
`python3 tests/run_all.py`. Code comments are in German; the user interface and
the manuals are available in German and English.

If you run a modified version, set `SOURCE_CODE_URL` in the `.env` to your own
source code. It is shown to all users under "About this app".

## License and status

Free software under the **GNU Affero General Public License, version 3 or later**
([LICENSE](LICENSE)): you may use, modify and share it, commercially too. If you
share a modified version or offer it over a network, you must provide its source
code under the same license. The name and logo are excluded. Details:
**[LICENSE-AND-NOTICES.md](LICENSE-AND-NOTICES.md)**.

This is a private side project by an individual, not a company. There is no
guarantee of availability or support. Bug reports and contributions are welcome
(see [CONTRIBUTING.md](CONTRIBUTING.md)). Built together with Claude
(Anthropic).

Changes per version: **[CHANGELOG.en.md](CHANGELOG.en.md)**
