# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
# ══════════════════════════════════════════════════════════════════════════════
# Export-DispatcherZeiten.ps1 — Zeiterfassung für die Leistungsabrechnung
# (Stand: Dispatcher v2.67; Doku: API_INGEST.md, Abschnitt „Zeiterfassung auslesen")
#
# Holt die Zeiteinträge des Vormonats aus dem Dispatcher und legt sie als CSV ab.
# Separater Job, z.B. monatlich am 1. per Aufgabenplanung.
#
# Hinweise:
# - `id` (UUID) ist der stabile Schlüssel für den Abgleich — Einträge können
#   nachträglich geändert/gelöscht werden; denselben Zeitraum erneut abholen
#   liefert den aktuellen Stand.
# - Unteraufgaben (ab v2.65): deren Zeiten laufen automatisch unter dem
#   Eltern-Ticket (`ticket_id`); der Titel der Unteraufgabe steht in
#   `subtask_title` (leer bei Zeiten direkt auf der Hauptaufgabe).
# - `over_budget_reason` = Pflicht-Begründung bei Budget-Überschreitung.
# ══════════════════════════════════════════════════════════════════════════════

$Base    = 'http://dispatcher-host:5050'          # oder https://…:5443 (Caddy-Root-CA importieren)
$ApiKey  = Get-Content 'C:\ErpSync\apikey.txt'
$Headers = @{ 'X-API-Key' = $ApiKey }

$von  = (Get-Date).AddMonths(-1).ToString('yyyy-MM-01')
$bis  = (Get-Date -Day 1).AddDays(-1).ToString('yyyy-MM-dd')
# Seitenweise abholen (max. 5000 je Seite) und auf Vollständigkeit prüfen
$alle   = @()
$cursor = ''
do {
    $uri  = "$Base/api/ingest/time-entries?since=$von&until=$bis" +
            $(if ($cursor) { "&cursor=$([uri]::EscapeDataString($cursor))" })
    $resp = Invoke-RestMethod -Headers $Headers -TimeoutSec 60 -Uri $uri
    $alle += $resp.entries
    $cursor = $resp.next_cursor
} while ($resp.has_more)
if ($alle.Count -ne $resp.total) { Write-Warning "Unvollständig: $($alle.Count) von $($resp.total) Einträgen!" }

$alle |
    Select-Object id, ticket_id, task_title, subtask_title, customer, project,
                  employee_role, employee_name, erp_username,
                  entry_date, start_time, end_time, hours, activity_type,
                  text, over_budget_reason, username, created_at |
    Export-Csv "C:\ErpSync\zeiten-$von-$bis.csv" -NoTypeInformation -Encoding UTF8

Write-Host "Export: $($alle.Count) von $($resp.total) Einträgen ($von bis $bis)"
# Import in die Leistungserfassung dann per id-Abgleich (UUID = eindeutiger Schlüssel)
