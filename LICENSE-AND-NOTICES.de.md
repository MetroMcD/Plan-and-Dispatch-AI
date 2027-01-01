# Plan and Dispatch AI — Lizenz und Hinweise

**Stand: 26. Dezember 2026**

Copyright (C) 2026 René Münz

Kontakt: info@dispatcher-ai.de

Plan and Dispatch AI (die „Software“) ist eine selbst betriebene Anwendung für Projekte und Aufgaben. René Münz (der „Autor“) entwickelt sie als Privatperson und als nicht kommerzielles Nebenprojekt.

---

## 1. Lizenz

Die Software ist freie Software. Sie können sie unter den Bedingungen der **GNU Affero General Public License** (AGPL), wie von der Free Software Foundation veröffentlicht, weitergeben und/oder ändern, entweder gemäß Version 3 der Lizenz oder (nach Ihrer Wahl) jeder späteren Version. Der vollständige und verbindliche Text steht in der Datei `LICENSE` und unter [gnu.org/licenses/agpl-3.0](https://www.gnu.org/licenses/agpl-3.0.html).

Kurz gefasst (nur zur Orientierung, ersetzt die Lizenz nicht):

- **Nutzen:** Sie dürfen die Software zu jedem Zweck ausführen, auch gewerblich und ohne Lizenzgebühr. Um sie nur auszuführen, müssen Sie die Lizenz nicht annehmen.
- **Ändern:** Sie dürfen den Quellcode lesen und ändern.
- **Weitergeben:** Sie dürfen die Software verändert oder unverändert weitergeben. Empfänger müssen den vollständigen Quellcode und dieselben Rechte unter derselben Lizenz erhalten.
- **Über ein Netzwerk anbieten:** Wenn Sie die Software ändern und andere sie über ein Netzwerk nutzen lassen, auch eigene Mitarbeiter, müssen Sie diesen Nutzern den Quellcode Ihrer Fassung anbieten.
- **Verkaufen:** Sie dürfen Geld für Kopien, Hosting oder Unterstützung verlangen, aber nicht für die Rechte, die die Lizenz einräumt.

Der Quellcode liegt unter [github.com/MetroMcD/Plan-and-Dispatch-AI](https://github.com/MetroMcD/Plan-and-Dispatch-AI).

Für Versionen vor 3.0 gelten weiter die Bedingungen, unter denen sie veröffentlicht wurden.

---

## 2. Name und Logo

Die Lizenz gilt für den Code, nicht für den Namen. Nach Abschnitt 7(c), (d) und (e) der AGPL gilt:

- Am Namen „Plan and Dispatch AI“ und an den Logos werden keine Rechte eingeräumt.
- Veränderte Fassungen müssen als vom Original abweichend gekennzeichnet sein. Bitte veröffentlichen Sie sie unter einem anderen Namen und mit einem anderen Logo.
- Mit dem Namen des Autors darf nicht für veränderte Fassungen geworben werden.

Unveränderte Fassungen dürfen Sie unter dem ursprünglichen Namen weitergeben. Sie dürfen auch wahrheitsgemäß auf das Original verweisen, zum Beispiel „basiert auf Plan and Dispatch AI“.

---

## 3. Keine Gewährleistung, Haftung

Die Software wird **ohne jede Gewährleistung** bereitgestellt, soweit das geltende Recht es zulässt. Es gelten die Abschnitte 15 und 16 der AGPL. Ergänzend gilt nach Abschnitt 7(a) der AGPL: Eine Haftung, die nach zwingendem Recht nicht ausgeschlossen oder beschränkt werden kann, bleibt unberührt, insbesondere für Vorsatz, grobe Fahrlässigkeit und Schäden an Leben, Körper oder Gesundheit.

---

## 4. Bestandteile Dritter

Die Software nutzt Open-Source-Bestandteile anderer. Für jeden von ihnen gilt seine eigene Lizenz. Sie stehen in `THIRD-PARTY-NOTICES.md` und in der Software unter „Über diese App“.

---

## 5. Hinweise für Betreiber

**Dieser und die folgenden Abschnitte sind Hinweise. Sie fügen der Lizenz keine Bedingungen hinzu.**

### 5.1 KI und automatische Funktionen

Vorschläge und Entscheidungen der KI können falsch sein. Prüfen Sie sie, bevor Sie sich darauf verlassen, zum Beispiel bei Personaleinsatz oder Terminen.

Einige Funktionen handeln ohne Bestätigung im Einzelfall, sobald Sie sie eingeschaltet haben. So kann ein KI-Agent Aufgaben aus dem Eingang im Hintergrund Mitarbeitern zuordnen, und Planungen können automatisch neu aufgebaut werden. Wer die Software betreibt, entscheidet über die Nutzung dieser Funktionen und ist dafür verantwortlich, die rechtlichen Anforderungen einzuhalten, einschließlich Datenschutz, Arbeitsrecht, Mitbestimmung und KI-Regulierung.

### 5.2 Datenschutz

Sie betreiben die Software auf eigener Infrastruktur. Als Betreiber sind Sie für die personenbezogenen Daten in Ihrer Installation Verantwortlicher im Sinne des Datenschutzrechts, einschließlich der DSGVO.

Der Autor hostet keine Installation, hat keinen Zugriff darauf und erhält daraus nicht automatisch Daten. Die Software sendet ihm keine Nutzungsstatistiken und keine Telemetrie.

### 5.3 Externe Dienste

Wenn Sie externe Dienste anbinden, werden Daten aus Ihrer Installation, auch personenbezogene, an diese gesendet oder von dort abgerufen:

- KI-Anbieter, sofern Sie kein lokal betriebenes Modell nutzen;
- E-Mail- und Kalenderdienste (z. B. Microsoft 365, Google oder ein SMTP-Server);
- CRM-, ERP- und andere Systeme, die über die Schnittstellen angebunden sind (z. B. HubSpot, MCP-Clients, das Outlook-Add-in);
- externe Speicher für Sicherungskopien (WebDAV, S3, SFTP).

Sie entscheiden, welche Dienste genutzt werden. Sie sind verantwortlich für die nötigen Verträge, für eine Übermittlung in Drittländer und für die Kosten. Es gelten die Bedingungen des jeweiligen Dienstes.

---

## 6. Nachrichten an den Autor

Wenn der Betreiber es erlaubt, können Nutzer eine unklare Antwort des Hilfe-Assistenten melden. Die Software öffnet dann im E-Mail-Programm des Nutzers einen Entwurf. Namen, E-Mail-Adressen sowie Telefon- und Ticketnummern werden automatisch geschwärzt. Das kann unvollständig sein, bitte prüfen Sie den Entwurf. Gesendet wird erst, wenn der Nutzer die E-Mail selbst absendet.

Der Autor nutzt Absenderadresse und Inhalt von Nachrichten nur, um die Anfrage zu bearbeiten und die Software und ihr Handbuch zu verbessern. Er löscht sie, sobald sie nicht mehr benötigt werden. Meldungen und Beiträge auf GitHub sind öffentlich und bleiben dort sichtbar.

---

## 7. Beiträge

Beiträge werden unter derselben Lizenz angenommen, unter der die Software steht. Mit einer Zeile im Commit (`Signed-off-by`) bestätigen Sie das [Developer Certificate of Origin](https://developercertificate.org/), also dass Sie den Code beisteuern dürfen. Die Rechte an Ihrem Beitrag behalten Sie.

---

## 8. Unterstützung, Spenden und mobile Apps

- Es besteht kein Anspruch auf Unterstützung, Updates oder Weiterentwicklung.
- Spenden sind freiwillig. Sie sind keine Zahlung für ein Produkt oder eine Leistung und begründen keinen Anspruch.
- Mobile Apps für iOS und Android gehören nicht zu dieser Veröffentlichung. Für sie gelten gesonderte Bedingungen.

---

## 9. Sprachen

Dieses Dokument gibt es auf Englisch und Deutsch. Bei Abweichungen gilt die englische Fassung, soweit zwingendes Recht nichts anderes vorsieht. Rechtlich verbindlich ist bei der AGPL nur das englische Original.
