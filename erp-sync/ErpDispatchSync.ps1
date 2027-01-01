# Copyright (C) 2026 René Münz
# SPDX-License-Identifier: AGPL-3.0-or-later
# ══════════════════════════════════════════════════════════════════════════════
# ErpDispatchSync.ps1 — ERP ⇄ Plan & Dispatch (Stand: Dispatcher v2.201)
#
# Läuft alle 5 Minuten per Windows-Aufgabenplanung auf der ERP-VM.
# Richtung A: neue/geänderte Vorgänge aus dem ERP pushen (POST /api/ingest/tickets, upsert)
# Richtung B: Board-Status abholen und ins ERP zurückschreiben (GET /api/ingest/status)
#
# Vollständige Schnittstellen-Doku: API_INGEST.md (liegt neben diesem Skript).
# Nur die mit  -- TODO  markierten SQL-Abfragen und $StatusMap sind projektspezifisch anzupassen.
# SQL immer über Invoke-ErpSql mit Parametern — nie Werte in den Abfragetext einsetzen.
# PowerShell 5.1-kompatibel.
# ══════════════════════════════════════════════════════════════════════════════

$Base      = 'http://dispatcher-host:5050'          # oder https://…:5443 (Caddy-Root-CA importieren)
$ApiKey    = Get-Content 'C:\ErpSync\apikey.txt'   # Key nicht ins Skript schreiben
$Headers   = @{ 'X-API-Key' = $ApiKey }
$StateFile = 'C:\ErpSync\state.json'
$Sql       = @{ ServerInstance = 'ERPSQL\ERP'; Database = 'ErpDB' }

# UTF-8-sicherer POST (PowerShell 5.1 sendet ConvertTo-Json sonst als Latin-1)
function Invoke-DispatcherPost($Uri, $Object) {
    $json = $Object | ConvertTo-Json -Depth 5 -Compress
    Invoke-RestMethod -Method Post -Uri $Uri -Headers $Headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 30
}

# SQL immer mit Parametern — nie Werte in den Abfragetext einsetzen (Schutz vor
# SQL-Injection: ein Wert wie  '; DROP TABLE x; --  bleibt reiner Text).
# Windows-Anmeldung des Aufgabenkontos; Server/Datenbank wie in $Sql.
function Invoke-ErpSql([string]$Query, [hashtable]$Params = @{}, [switch]$NonQuery) {
    $cs   = "Server=$($Sql.ServerInstance);Database=$($Sql.Database);Integrated Security=SSPI"
    $conn = New-Object System.Data.SqlClient.SqlConnection $cs
    try {
        $conn.Open()
        $cmd = $conn.CreateCommand()
        $cmd.CommandText = $Query
        foreach ($k in $Params.Keys) {
            $v = $Params[$k]
            if ($null -eq $v) { $v = [DBNull]::Value }
            [void]$cmd.Parameters.AddWithValue("@$k", $v)
        }
        if ($NonQuery) { return $cmd.ExecuteNonQuery() }
        $tbl = New-Object System.Data.DataTable
        $tbl.Load($cmd.ExecuteReader())
        return ,$tbl
    } finally { $conn.Dispose() }
}

# Board-Status → Wert im ERP. Zurückgeschrieben wird NUR, was hier steht; ein
# unbekannter Status wird protokolliert und übersprungen. TODO: eigene Zielwerte.
$StatusMap = @{
    'Neu'            = 'Neu'
    'In Bearbeitung' = 'In Bearbeitung'
    'Erledigt'       = 'Erledigt'
    'Zurückgestellt' = 'Zurückgestellt'
}

$state = if (Test-Path $StateFile) { Get-Content $StateFile -Raw | ConvertFrom-Json }
         else { [pscustomobject]@{ lastPush = '2000-01-01T00:00:00'; lastStatus = ''; lastCursor = '' } }
# Zustandsdatei einer älteren Fassung: lastCursor nachrüsten
if (-not ($state.PSObject.Properties.Name -contains 'lastCursor')) {
    $state | Add-Member -NotePropertyName lastCursor -NotePropertyValue ''
}

# ── Richtung A: neue/geänderte Vorgänge aus dem ERP pushen (upsert) ──────────────
$query = @"
  -- TODO: projektspezifische Ticket-/Vorgangsquelle
  SELECT TicketNr, Betreff, Langtext, KundenNr, KundenName, Projekt,
         Prioritaet, Termin, Ansprechpartner, Bearbeiter, Erledigt, GeaendertAm
  FROM   dbo.MeineTicketQuelle
  WHERE  GeaendertAm > @since
"@
$rows = @((Invoke-ErpSql $query @{ since = [datetime]$state.lastPush }).Rows)

if ($rows) {
    $tickets = @($rows | ForEach-Object {
        @{
            ticket_id       = "$($_.TicketNr)"
            title           = $_.Betreff
            description     = "$($_.Langtext)"
            customer_number = "$($_.KundenNr)"
            customer        = "$($_.KundenName)"
            project         = "$($_.Projekt)"
            priority        = switch ("$($_.Prioritaet)") {   # TODO: eigenes Mapping
                                '1' { 'Kritisch' } '2' { 'Hoch' } '4' { 'Niedrig' } default { 'Mittel' } }
            due_date        = if ($_.Termin) { ([datetime]$_.Termin).ToString('yyyy-MM-dd') } else { '' }
            contact         = "$($_.Ansprechpartner)"
            erp_username    = "$($_.Bearbeiter)"
            source_status   = if ($_.Erledigt) { 'closed' } else { 'open' }
        }
    })
    # Batches à 100
    for ($i = 0; $i -lt $tickets.Count; $i += 100) {
        $batch = $tickets[$i..([Math]::Min($i + 99, $tickets.Count - 1))]
        $resp  = Invoke-DispatcherPost "$Base/api/ingest/tickets" @{ mode = 'upsert'; tickets = $batch }
        Write-Host "Push: $($resp.created) neu, $($resp.updated.Count) aktualisiert, $($resp.errors.Count) Fehler"
        $resp.errors | ForEach-Object { Write-Warning "Ticket-Index $($_.index): $($_.error)" }
        $resp.assignments | Where-Object { -not $_.matched } | ForEach-Object {
            Write-Warning "Kein Mitarbeiter für erp_username '$($_.erp_username)' ($($_.ticket_id)) — liegt im Eingang" }
    }
    $state.lastPush = ($rows | Measure-Object GeaendertAm -Maximum).Maximum.ToString('yyyy-MM-ddTHH:mm:ss')
}

# ── Richtung B: Board-Status abholen und ins ERP zurückschreiben ────────────
do {
    # Cursor (stabil, auch bei vielen Änderungen mit identischem Zeitstempel); beim
    # allerersten Lauf ohne Cursor startet die Abfrage mit `since` bzw. von vorn.
    $uri  = "$Base/api/ingest/status" + $(
        if     ($state.lastCursor) { "?cursor=$([uri]::EscapeDataString($state.lastCursor))" }
        elseif ($state.lastStatus) { "?since=$([uri]::EscapeDataString($state.lastStatus))" })
    $resp = Invoke-RestMethod -Uri $uri -Headers $Headers -TimeoutSec 30
    foreach ($c in $resp.changes) {
        # Guard (neu ab v2.64): nur ERP-Tickets zurückschreiben — Tickets aus dem
        # internen Nummernkreis des Dispatchers (z.B. SV-1001) sind keine ERP-Vorgänge
        if ($c.ticket_id -notmatch '^#ID\.') { continue }
        $nr = ($c.ticket_id -replace '\D', '').TrimStart('0')   # #ID.002.079.245# → 2079245
        $status = $StatusMap["$($c.board_status)"]
        if (-not $status) {
            Write-Warning "Unbekannter Board-Status '$($c.board_status)' bei $($c.ticket_id) — übersprungen"
            continue
        }
        $bearbeiter = if ($c.assigned_to) { "$($c.assigned_to.erp_username)" } else { '' }
        $update = @"
          -- TODO: Zielfelder im ERP (Userfelder/Zusatztabelle, keine Systemtabellen!)
          UPDATE dbo.MeineTicketQuelle
          SET    BoardStatus     = @status,
                 BoardBearbeiter = @bearbeiter,
                 BoardNextStep   = LEFT(@next, 200)
          WHERE  TicketNr = @nr
"@
        [void](Invoke-ErpSql $update @{ status = $status; bearbeiter = $bearbeiter;
                                         next = "$($c.next_step)"; nr = "$nr" } -NonQuery)
    }
    # Cursor erst nach erfolgreichem Verarbeiten der Seite übernehmen
    if ($resp.next_cursor) { $state.lastCursor = $resp.next_cursor }
} while ($resp.has_more)   # weiterblättern, bis alles abgeholt ist

$state | ConvertTo-Json | Set-Content $StateFile -Encoding UTF8
