# ERP-VM — Dateien für die Dispatcher-Anbindung

Stand: **Dispatcher v2.67**. Diese Dateien auf die ERP-VM nach `C:\ErpSync\` kopieren.
Vollständige Schnittstellen-Doku inkl. Feldtabellen, Fehlercodes, Testplan: **API_INGEST.md**.

| Datei | Zweck | Auf der VM |
|---|---|---|
| `API_INGEST.md` | Komplette Schnittstellen-Doku (Referenz) | `C:\ErpSync\` |
| `ErpDispatchSync.ps1` | 5-Minuten-Sync: Tickets pushen (upsert) + Board-Status zurückschreiben | `C:\ErpSync\` + Aufgabenplanung |
| `Export-DispatcherZeiten.ps1` | Monatlicher Zeiterfassungs-Export (CSV) für die Abrechnung | `C:\ErpSync\` + Aufgabenplanung |

Nicht im Repo (auf der VM erstellen bzw. vom Dispatcher-Host holen):

- `C:\ErpSync\apikey.txt` — API-Key aus dem Dispatcher (*Admin → Schnittstellen*),
  NTFS-Rechte auf das Dienstkonto beschränken.
- `root.crt` — nur bei HTTPS: Caddy-Root-CA vom Dispatcher-Host
  (`docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .`),
  auf der VM: `Import-Certificate -FilePath root.crt -CertStoreLocation Cert:\LocalMachine\Root`.
- `C:\ErpSync\state.json` — legt das Sync-Skript beim ersten Lauf selbst an.

## Update einer bestehenden Installation (v2.62 → v2.67)

Die `-- TODO`-SQL-Abfragen im vorhandenen `ErpDispatchSync.ps1` auf der VM sind
projektspezifisch angepasst — **nicht blind überschreiben**. Einzige Pflichtänderung
in Richtung B (Status-Rückschreiben), der neue Guard vor der Ziffern-Extraktion:

```powershell
if ($c.ticket_id -notmatch '^#ID\.') { continue }
```

Grund: Der Dispatcher kann jetzt einen internen Ticket-Nummernkreis führen
(z.B. `SV-1001`) — solche Nummern sind keine ERP-Vorgänge und würden sonst
nach Ziffern-Extraktion falsche Datensätze treffen. Alles Weitere
(Unteraufgaben/`subtask_title`, Admin-Tab „Schnittstellen") ist abwärtskompatibel —
Details im Änderungsprotokoll am Ende von `API_INGEST.md`.

## Aufgabenplanung (einmalig als Admin)

```powershell
Register-ScheduledTask -TaskName 'ErpDispatchSync' `
  -Action  (New-ScheduledTaskAction -Execute 'powershell.exe' `
             -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\ErpSync\ErpDispatchSync.ps1') `
  -Trigger (New-ScheduledTaskTrigger -Once -At (Get-Date) `
             -RepetitionInterval (New-TimeSpan -Minutes 5)) `
  -User 'SYSTEM'

# Zeiten-Export: läuft am Monatsersten um 06:00 und exportiert den Vormonat
Register-ScheduledTask -TaskName 'DispatcherZeitenExport' `
  -Action  (New-ScheduledTaskAction -Execute 'powershell.exe' `
             -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\ErpSync\Export-DispatcherZeiten.ps1') `
  -Trigger (New-ScheduledTaskTrigger -Daily -At 06:00) `
  -User 'SYSTEM'
# Hinweis: der Export ist idempotent (fester Vormonats-Zeitraum, id-Abgleich) —
# ein täglicher Lauf ist unschädlich; wer will, begrenzt den Trigger per
# Aufgabenplanungs-GUI auf den Monatsersten.
```
