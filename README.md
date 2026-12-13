# Automatisierte Beschaffung für erneuerbare Energien

Das Projekt vergleicht die Preise von Sauerländer Solarmarkt, mg-solar-shop und DINI ENERGY nach Herstellerartikelnummer und Bestellmenge, einschließlich Versandkosten und Lieferzeit. PostgreSQL speichert den Preisverlauf. Die Daten lassen sich über FastAPI und das deutschsprachige Dashboard abrufen. Der Katalog enthält das Jinko-Tiger-Neo-Modul `JKM440N-54HL4R-V` und die Trina-Vertex-S+-Module `TSM-465NEG9R.28` und `TSM-470NEG9R.28`.

```mermaid
flowchart LR
    n8n["⏰ n8n<br/>täglich 07:00 Uhr"]
    api["⚙️ FastAPI"]
    scraper["🐍 Python-Scraper<br/>Playwright + Browserless"]
    shops["🛒 Lieferanten<br/>Sauerländer Solarmarkt<br/>mg-solar-shop<br/>DINI ENERGY"]
    db[("🗄️ PostgreSQL<br/>Preisverlauf")]
    dashboard["📊 React-Dashboard<br/>Vergleich und Verlauf"]
    telegram["📨 Telegram<br/>Tagesbericht"]

    n8n -- "1. Abruf starten" --> api
    api --> scraper
    scraper -- "2. Preise, Versand, Lieferzeit,<br/>Verfügbarkeit auslesen" --> shops
    scraper -- "3. speichern" --> db
    api -- "4. Bericht" --> n8n
    n8n -- "5. senden" --> telegram
    dashboard -- "Vergleich und Verlauf abrufen" --> api
    api <--> db
```

## Dashboard

### Angebote vergleichen

1. Wählen Sie unter **Hersteller-Artikelnummer** ein Modell aus.
2. Geben Sie unter **Bestellmenge** die gewünschte Stückzahl ein und klicken Sie auf **Vergleichen**.
3. Vergleichen Sie die Spalte **Gesamt netto inkl. Versand** und prüfen Sie Versandkosten, Verfügbarkeit, Lieferzeit und Erfassungszeitpunkt. Unter dem Versandbetrag steht, wie er ermittelt wurde. Ein Klick auf den Lieferantennamen öffnet das zugehörige Angebot.

![Lieferantenvergleich für 36 Trina-Module mit Stückpreisen, Gesamtpreisen, Mehrwertsteuer und Verfügbarkeit](docs/images/lieferantenvergleich.png)

*Beispiel mit dem Trina Vertex S+ 465 Wp. Die Tabelle ist nach dem Nettogesamtpreis inklusive Versand für die gewählte Menge sortiert. Angebote mit unbekannten Versandkosten stehen am Ende.*

### Kaufzeitpunkt einschätzen

Der Bereich **Kaufzeitpunkt** vergleicht den günstigsten verfügbaren Netto-Stückpreis mit dem Tief und dem Hoch der letzten 30 Tage. Die Einstufung lautet *Auf dem 30-Tage-Tief*, *Nahe am 30-Tage-Tief* (höchstens 2 % darüber) oder *Über dem 30-Tage-Tief*. Liegt die älteste Erfassung weniger als sieben Tage zurück, erscheint *Noch zu wenig Preisverlauf*. Grundlage ist der Artikelpreis ohne Versand, weil ältere Erfassungen kein Artikelgewicht enthalten.

### Preisverlauf prüfen

Wählen Sie unter **Preisverlauf** einen Zeitraum und klicken Sie erneut auf **Vergleichen**. Das Liniendiagramm zeigt den Netto-Stückpreis ohne Versand je Lieferant. Wenn Sie mit der Maus über das Diagramm fahren, sehen Sie die Preise des nächstgelegenen Abrufs. Die Verlaufstabelle darunter zeigt je Lieferant und Erfassungszeitpunkt die für die gewählte Menge geltenden Stückpreise. Die Angaben sind Momentaufnahmen der jeweiligen Abrufe.

![Ausschnitt aus dem Preisverlauf mit Erfassungszeitpunkt, Lieferant, Netto- und Bruttostückpreis und Mehrwertsteuer](docs/images/preisverlauf.png)

*Ausschnitt aus der Sieben-Tage-Ansicht für das Jinko-Tiger-Neo-Modul.*

## Tagesbericht und Produktkatalog

Der Telegram-Tagesbericht enthält die günstigsten Modelle im aktuellen Abruf sowie das günstigste Angebot je Modell mit Lieferant und Produktlink. Bei Gleichstand nennt er die Anbieter mit demselben Nettopreis. Er vergleicht EUR-Angebote für dieselbe Menge, einschließlich der geschätzten Versandkosten, und nennt die Lieferzeit. Der Abschnitt **Kaufzeitpunkt** zeigt je Modell die Einstufung gegenüber den letzten 30 Tagen. Die voreingestellte Berichtsmenge von 36 Stück lässt sich über `report_quantity` im Katalog ändern. Der Bericht weist Preisänderungen gegenüber der letzten erfolgreichen Erfassung desselben Angebots aus. Fehlende Vergleichspreise und fehlgeschlagene Abrufe werden angezeigt. Angebote außerhalb der veröffentlichten Bestellgrenzen oder mit ausdrücklich fehlender Verfügbarkeit kommen für die Rangliste nicht infrage.

Mit `alert_unit_price_net` legen Sie je Produkt einen Zielpreis fest, zum Beispiel `"alert_unit_price_net": "60.00"`. Erreicht oder unterschreitet das günstigste Angebot diesen Netto-Stückpreis inklusive Versand, beginnt der Bericht mit einem **Preisalarm**. Ohne den Eintrag gibt es für das Produkt keinen Alarm.

Weitere Produkte der unterstützten Lieferanten ergänzen Sie mit Herstellerartikelnummer, Anzeigename und je einer Produkt-URL pro Lieferant in [backend/catalog.json](backend/catalog.json). Der Scraper prüft die erfasste Artikelnummer gegen den Katalogeintrag. Für einen neuen Lieferanten wird ein passender Scraper benötigt.

## Versandkosten und Lieferzeiten

Die Lieferanten nennen den verbindlichen Versandbetrag erst im Warenkorb. Das System schätzt ihn deshalb nach den veröffentlichten Versandbedingungen für Lieferungen innerhalb Deutschlands. Die Tabellen stehen in [backend/shipping.py](backend/shipping.py) (Stand 13.12.2026). Ändert ein Lieferant seine Bedingungen, passen Sie die Tabelle dort an.

| Lieferant | Versandkosten | Lieferzeit |
| --- | --- | --- |
| Sauerländer Solarmarkt | Gewichtstabelle mit dem Artikelgewicht × Menge, dazu einmalig der Zuschlag der angezeigten Klasse, z. B. `(K)` = 100 €. Für bis zu 6 Module kommen 60 € hinzu, für 7 bis 15 Module 40 €. | Die Produktseite nennt keine Tage. |
| mg-solar-shop | Gewichtstabelle, Spalte Standard. Speditionsware kostet mindestens den Satz „bis 100 kg“. Über 2.500 kg gibt es Frachtpreise nur auf Anfrage, die Versandkosten gelten dann als unbekannt. | Angabe der Produktseite, z. B. „5-7 Werktage“. |
| DINI ENERGY | Das System füllt auf der Produktseite die Lieferprüfung mit Postleitzahl und Berichtsmenge aus. Ohne Postleitzahl gilt der veröffentlichte kostenlose Standardversand auf das Festland. | Voraussichtliches Lieferdatum der Produktseite, in Kalendertagen. |

Tragen Sie die Postleitzahl Ihres Lieferorts als `"delivery_postcode": "12345"` in [backend/catalog.json](backend/catalog.json) ein, damit die Lieferprüfung bei DINI ENERGY läuft. Neue Werte erscheinen nach dem nächsten Abruf.

## So funktioniert der Preisabruf

n8n startet den Abruf über FastAPI. Die Python-Scraper nutzen Playwright mit Browserless, um die Produktseiten zu öffnen und Preise, Bestellgrenzen, Verfügbarkeit, Gewicht, Versandangaben und Lieferzeit auszulesen. Bei DINI ENERGY füllen sie zusätzlich die Lieferprüfung aus. PostgreSQL speichert die Ergebnisse. Das React-Dashboard lädt Vergleich und Preisverlauf über FastAPI. n8n sendet den Tagesbericht per Telegram.

## Auf Hetzner starten

1. Ergänzen Sie in der vorhandenen `.env` die Variablen `POSTGRES_PASSWORD` und `SCRAPE_API_TOKEN`. Verwenden Sie für beide unterschiedliche, lange Zufallswerte. Setzen Sie bei einer neuen Installation auch `BROWSERLESS_TOKEN`. Die Vorlage finden Sie in [.env.example](.env.example).
2. Führen Sie im Stammverzeichnis des Repositorys `docker compose up -d --build` aus.
3. Auf dem Server erreichen Sie das Dashboard unter `http://127.0.0.1:8080` und die API-Dokumentation unter `http://127.0.0.1:8000/docs`. Für den Zugriff vom eigenen Rechner richten Sie mit `ssh -L 8080:127.0.0.1:8080 -L 8000:127.0.0.1:8000 USER@HOST` einen SSH-Tunnel ein.
4. Starten Sie den ersten Preisabruf mit dem folgenden Befehl oder über **Manual test** in n8n. Klicken Sie im Dashboard auf **Vergleichen**, um die gespeicherten Daten zu laden.

```bash
read -rsp 'Scrape API token: ' procurement_token
curl --fail-with-body --max-time 600 -X POST \
  -H "Authorization: Bearer ${procurement_token}" \
  http://127.0.0.1:8000/api/scrape
unset procurement_token
```

| Endpunkt | Beschreibung |
| --- | --- |
| `GET /health` | Prüft die Verbindung zur Datenbank |
| `GET /api/catalog` | Listet die registrierten Modelle für das Dashboard |
| `GET /api/comparison?model_number=JKM440N-54HL4R-V&quantity=100` | Vergleicht die zuletzt erfassten Angebote je Lieferant und sortiert sie nach Nettogesamtpreis |
| `GET /api/history?model_number=JKM440N-54HL4R-V&quantity=100&days=30` | Liefert den Verlauf der Stückpreise und Steuersätze für die angegebene Bestellmenge |
| `GET /api/price-signal?model_number=JKM440N-54HL4R-V&quantity=36` | Vergleicht den günstigsten verfügbaren Stückpreis mit dem Tief der letzten 30 Tage |
| `GET /api/runs/latest` | Zeigt Zeitpunkt und Status des letzten Laufs sowie Lieferanten mit Abruffehlern |
| `POST /api/scrape` | Startet einen Abruf mit Bearer-Token. Läuft bereits ein Abruf, antwortet die API mit HTTP 409 |

Bei jedem Abruf speichert das System die Staffelpreise, den Mehrwertsteuersatz, die angezeigte Verfügbarkeit, das Artikelgewicht, die Versandangaben und die Lieferzeit. Bei einem teilweise fehlgeschlagenen Lauf speichert es die erfolgreich abgerufenen Angebote. Für Lieferanten mit Abruffehlern zeigt das Dashboard das zuletzt erfasste Angebot samt Erfassungszeitpunkt an. Der Preisverlauf bleibt im Compose-Volume `postgres_data` erhalten.

## Zeitgesteuerte Abrufe und Benachrichtigungen mit n8n

1. Verbinden Sie den vorhandenen n8n-Container mit dem Docker-Netzwerk der API.

   ```sh
   docker network connect renewable-energy-procurement-automation_default \
     "$(docker compose -f /opt/n8n/docker-compose.yml ps -q n8n)"
   ```

   Damit die Verbindung auch nach dem Neuerstellen des Containers bestehen bleibt, definieren Sie `renewable-energy-procurement-automation_default` in der vorhandenen Compose-Datei von n8n als externes Netzwerk. Fügen Sie es beim n8n-Dienst zusätzlich zu dessen bestehenden Netzwerken hinzu. Falls Sie den Compose-Projektnamen geändert haben, verwenden Sie den tatsächlichen Netzwerknamen.
2. Importieren Sie [n8n/procurement.json](n8n/procurement.json). Hinterlegen Sie im Knoten **Collect supplier prices** Zugangsdaten vom Typ **Header Auth**. Der Header heißt `Authorization` und hat den Wert `Bearer <SCRAPE_API_TOKEN>`.
3. Erstellen Sie in Telegram über **@BotFather** mit `/newbot` einen Bot und öffnen Sie dessen Chat. Tippen Sie auf **Start** und senden Sie eine Nachricht. Legen Sie in **Send Telegram notification** Zugangsdaten vom Typ **Telegram API** an und speichern Sie den Bot-Token im Feld **Access Token**. [Telegram-Zugangsdaten in n8n](https://docs.n8n.io/integrations/builtin/credentials/telegram/)
4. Tragen Sie unter **Chat ID** die ID des Zielchats ein. Für einen neuen Bot können Sie die ID im Feld `message.chat.id` der folgenden Abfrage ablesen.

   ```bash
   read -rsp 'Telegram bot token: ' telegram_bot_token
   curl -fsS "https://api.telegram.org/bot${telegram_bot_token}/getUpdates"
   unset telegram_bot_token
   ```

   Nutzen Sie für eine Gruppe die ID der Gruppe und fügen Sie den Bot hinzu. Senden Sie dort einen an den Bot adressierten Befehl, damit ein Update für diesen Chat vorliegt. [Telegram Bot API zu getUpdates](https://core.telegram.org/bots/api#getupdates)
5. Prüfen Sie den Abruf mit **Manual test** und veröffentlichen Sie anschließend den Workflow. Telegram erhält auch bei erfolgreichen Abrufen einen Tagesbericht. Teilweise oder vollständig fehlgeschlagene Abrufe erscheinen im Bericht. Bei API-Fehlern sendet der Workflow eine Fehlermeldung. Bei einem bereits laufenden Abruf sendet n8n für den doppelten Aufruf keine Nachricht. Zum Testen des Versands können Sie im Telegram-Knoten vorübergehend einen festen Testtext eingeben, den Knoten ausführen und danach den Ausdruck aus der Workflow-Datei wiederherstellen. Der Zeitplan läuft täglich um 07:00 Uhr (Zeitzone `Europe/Berlin`). Veröffentlichen Sie den Workflow nach Änderungen erneut. [Zeitplanung in n8n](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/)

## Protokolle und Screenshots

Mit `docker compose logs -f api` sehen Sie die Lauf-ID, den Lieferanten, die Nummer des Versuchs und das Ergebnis. Bei Zeitüberschreitungen und vorübergehenden HTTP-Fehlern führt das System bis zu drei Versuche durch. Wenn die Seite geöffnet werden konnte, speichert das System bei einem Fehler einen Screenshot unter `artifacts/<Lauf-ID>-<Lieferant>-<Versuchsnummer>.png`. HTTP 403 wird sofort als Fehler protokolliert.

## Tests und Deployment

- Installieren Sie die Backend-Testabhängigkeiten mit `pip install -r backend/requirements-dev.txt` und starten Sie die Tests mit `cd backend && python -m pytest -q`. Geben Sie für die Integrationstests über `TEST_DATABASE_URL` eine separate PostgreSQL-Testdatenbank an.
- Erstellen Sie das Frontend mit Node.js 22 und dem Befehl `cd frontend && npm ci && npm run build`.
- GitHub Actions führt bei Pushes und Pull Requests die PostgreSQL-Integrationstests aus und baut das Frontend sowie die Docker-Images.
- Starten Sie für ein Deployment auf Hetzner den Workflow **CI and Hetzner deployment** vom Standardbranch und aktivieren Sie die Option `deploy`. Hinterlegen Sie in der GitHub-Umgebung `production` die Secrets `HETZNER_SSH_HOST`, `HETZNER_SSH_USER`, `HETZNER_SSH_KEY` und `HETZNER_SSH_KNOWN_HOSTS`. Das SSH-Konto muss das Repository abrufen und Docker ausführen können. Der Arbeitsbaum auf dem Server muss frei von Änderungen sein, die noch nicht eingecheckt wurden. Nach erfolgreichen Tests übernimmt der Workflow denselben Commit per Fast-Forward und prüft die Erreichbarkeit von API und Dashboard.
