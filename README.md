# Automatisierte Beschaffung für erneuerbare Energien

Das Projekt vergleicht die Preise von Sauerländer Solarmarkt und mg-solar-shop nach Herstellerartikelnummer und Bestellmenge. PostgreSQL speichert den Preisverlauf. Die Daten lassen sich über FastAPI und das deutschsprachige Dashboard abrufen. Die vorhandenen Scraper sind für das Jinko-Solar-Modul `JKM440N-54HL4R-V` eingerichtet.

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
| `GET /api/comparison?model_number=JKM440N-54HL4R-V&quantity=100` | Vergleicht die zuletzt erfassten Angebote je Lieferant und sortiert sie nach Nettogesamtpreis |
| `GET /api/history?model_number=JKM440N-54HL4R-V&quantity=100&days=30` | Liefert den Verlauf der Stückpreise und Steuersätze für die angegebene Bestellmenge |
| `GET /api/runs/latest` | Zeigt Zeitpunkt und Status des letzten Laufs sowie Lieferanten mit Abruffehlern |
| `POST /api/scrape` | Startet einen Abruf mit Bearer-Token. Läuft bereits ein Abruf, antwortet die API mit HTTP 409 |

Bei jedem Abruf speichert das System die Staffelpreise, den Mehrwertsteuersatz und die angezeigte Verfügbarkeit. Bei einem teilweise fehlgeschlagenen Lauf speichert es die erfolgreich abgerufenen Angebote. Für Lieferanten mit Abruffehlern zeigt das Dashboard das zuletzt erfasste Angebot samt Erfassungszeitpunkt an. Der Preisverlauf bleibt im Compose-Volume `postgres_data` erhalten.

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
5. Prüfen Sie den Abruf mit **Manual test** und veröffentlichen Sie anschließend den Workflow. Telegram-Nachrichten werden bei teilweisen oder vollständigen Abruffehlern und bei API-Fehlern gesendet. Zum Testen des Versands können Sie im Telegram-Knoten vorübergehend einen festen Testtext eingeben, den Knoten ausführen und danach den Ausdruck aus der Workflow-Datei wiederherstellen. Der Zeitplan läuft täglich um 07:00 Uhr (Zeitzone `Europe/Berlin`). Veröffentlichen Sie den Workflow nach Änderungen erneut. [Zeitplanung in n8n](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/)

## Protokolle und Screenshots

Mit `docker compose logs -f api` sehen Sie die Lauf-ID, den Lieferanten, die Nummer des Versuchs und das Ergebnis. Bei Zeitüberschreitungen und vorübergehenden HTTP-Fehlern führt das System bis zu drei Versuche durch. Wenn die Seite geöffnet werden konnte, speichert das System bei einem Fehler einen Screenshot unter `artifacts/<Lauf-ID>-<Lieferant>-<Versuchsnummer>.png`. HTTP 403 wird sofort als Fehler protokolliert.

## Tests und Deployment

- Installieren Sie die Backend-Testabhängigkeiten mit `pip install -r backend/requirements-dev.txt` und starten Sie die Tests mit `cd backend && python -m pytest -q`. Geben Sie für die Integrationstests über `TEST_DATABASE_URL` eine separate PostgreSQL-Testdatenbank an.
- Erstellen Sie das Frontend mit Node.js 22 und dem Befehl `cd frontend && npm ci && npm run build`.
- GitHub Actions führt bei Pushes und Pull Requests die PostgreSQL-Integrationstests aus und baut das Frontend sowie die Docker-Images.
- Starten Sie für ein Deployment auf Hetzner den Workflow **CI and Hetzner deployment** vom Standardbranch und aktivieren Sie die Option `deploy`. Hinterlegen Sie in der GitHub-Umgebung `production` die Secrets `HETZNER_SSH_HOST`, `HETZNER_SSH_USER`, `HETZNER_SSH_KEY` und `HETZNER_SSH_KNOWN_HOSTS`. Das SSH-Konto muss das Repository abrufen und Docker ausführen können. Der Arbeitsbaum auf dem Server muss frei von Änderungen sein, die noch nicht eingecheckt wurden. Nach erfolgreichen Tests übernimmt der Workflow denselben Commit per Fast-Forward und prüft die Erreichbarkeit von API und Dashboard.
