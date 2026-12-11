# Timeline-App

Single-Page-Web-App, die alle Folgen des Maritim-Hörspiel-Universums sortier- und filterbar darstellt — wahlweise nach **In-Universe-Zeit** (Story-Chronologie) oder **Erscheinungsreihenfolge** (Realwelt).

## Starten

Direkt aus dem Dateisystem öffnen funktioniert nur eingeschränkt — Browser blockieren `fetch()` über `file://`. Stattdessen einen lokalen HTTP-Server starten.

### Variante A — PowerShell-Script (Empfohlen)

```powershell
cd app
.\start-server.ps1
```

Das Script sucht selbst nach `python` oder `py`, prüft ob der Port frei ist und öffnet den Browser nach dem Start. Optionen: `-Port 8080`, `-NoBrowser`.
Standardmäßig startet es auf Port `8033` und öffnet `http://localhost:8033/` bevorzugt in Edge, mit Fallback auf Chrome.

> **Hinweis zur Execution Policy:** Falls PowerShell den Aufruf blockiert
> („Skripte ist auf diesem System deaktiviert"), einmalig:
> ```powershell
> powershell -ExecutionPolicy Bypass -File .\start-server.ps1
> ```
> Oder dauerhaft im aktuellen User-Scope erlauben:
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.

### Variante A2 — Batch-Dateien (Doppelklick)

- `start-server.bat` startet `start-server.ps1` in einem eigenen Fenster (umgeht die Execution Policy). Argumente werden durchgereicht, z. B. `start-server.bat -Port 8080 -NoBrowser`.
- `stop-server.bat` beendet den Server, der auf dem Port lauscht (Default `8033`, sonst `stop-server.bat 8080`).

### Variante A3 — Shell-Skript (Linux/macOS)

```bash
cd app
./start-server.sh          # Port 8033
./start-server.sh 8080     # anderer Port
```

Das Skript sucht `python3` bzw. `python`, öffnet wenn möglich den Browser und startet den Server.

### Variante B — Python direkt

```powershell
cd app
python -m http.server 8033
```

Im Browser: <http://localhost:8033/>

### Variante C — Node.js (`npx`)

```powershell
cd app
npx --yes http-server -p 8033
```

### Variante D — VS Code Live Server

`Live Server`-Extension installieren, in `app/index.html` Rechtsklick → „Open with Live Server".

## Dateien

```
app/
├── index.html         ← Markup, Layout
├── styles.css         ← Tonalität (sepia, dunkel-warm, viktorianisch)
├── app.js             ← Laden, Rendering, DOM-Verdrahtung
├── logic.js           ← reine Logik: Sortierung, Filter, Datumsformate
├── package.json       ← nur für `npm test`, keine Abhängigkeiten
├── test/
│   └── logic.test.js  ← Node-Tests der Logik (node:test)
├── start-server.ps1   ← Komfort-Start für PowerShell (Windows)
├── start-server.bat   ← Doppelklick-Start (ruft start-server.ps1)
├── start-server.sh    ← Komfort-Start für Linux/macOS
├── stop-server.bat    ← Server auf dem Port beenden
└── data/
    └── folgen.json    ← Single Source of Truth für die App
```

## Bedienung

- **Suche:** filtert über Titel, Serie, Kürzel, Folgennummer, Story-Anmerkung und Logline; mehrere Begriffe werden UND-verknüpft.
- **Deep-Links:** Die ausgewählte Folge steht als `#<folge-id>` in der URL (z. B. `#moriarty-05-gefaehrliches-erbe`) und kann direkt geteilt oder neu geladen werden.

## Tests

Die reine Logik (Sortierung, Filter, Datumsformate) liegt in `logic.js` und ist ohne Abhängigkeiten mit Node testbar:

```bash
cd app
node --test        # oder: npm test
```

Die Tests laufen in der CI (`.github/workflows/validate.yml`) mit.

## Daten-Pflege

`data/folgen.json` ist das **Backend** der App. Es wird bei jedem Folgen-Ingest im Wiki **mitgepflegt** (siehe `vault/Sonderermittler der Krone/CLAUDE.md`, Abschnitt „App-Daten-Pflege").

### Schema (Kurzfassung)

```jsonc
{
  "schema_version": "1.1.1",
  "stand": "JJJJ-MM-TT",
  "epoche_min_jahr": 1875,
  "epoche_max_jahr": 1905,

  "serien": [{
    "id": "<serie-slug>",
    "titel": "<voller Titel>",
    "kurz": "<2-5 Zeichen Kürzel>",
    "verlag": "Maritim | Blitz | Winterzeit/Maritim",
    "genre": "Krimi | Horror | Abenteuer | ...",
    "farbe": "#hex",
    "wiki": "vault/.../wiki/serien/<slug>.md"
  }],

  "folgen": [{
    "id": "<serie-slug>-<nr-2>-<titel-slug>",
    "serie": "<serie-slug>",
    "nummer": 1,
    "titel": "<Folgentitel>",
    "erschienen": "JJJJ-MM-TT | null",
    "story_jahr": 1895,                  // null falls unbekannt
    "story_monat": 4,                    // 1–12, null falls nur Jahr
    "story_tag": null,                   // 1–31, null falls nur Monat
    "story_praezision": "tag | monat | jahr | geschaetzt | unbekannt",   // geschaetzt = Jahr abgeleitet, nicht belegt (Anzeige „ca. JJJJ“)
    "story_anmerkung": "<Kontext-Stichworte>",
    "zirkel": "direkt | indirekt | unklar | kein",
    "spoiler_level": "grob | voll | stub",
    "logline": "<spoilerfreie 1-Zeilen-Logline, optional>",
    "wiki": "vault/.../wiki/folgen/<slug>.md"
  }]
}
```

### Sortier-Logik

- **Story-Modus (Default):** sortiert nach `story_jahr`, dann `story_monat ?? 6`, dann `story_tag ?? 15`. Folgen ohne `story_jahr` landen in einer eigenen „Story-Datum unbekannt"-Sektion am Ende, dort sortiert nach `erschienen`.
- **Erscheinungsmodus:** sortiert nach `erschienen`. Folgen ohne `erschienen` ans Ende.

### Pflege-Konvention

- Jede neue Folge im Wiki bekommt einen Eintrag in `folgen.json` (auch ohne Story-Datum — dann mit `story_praezision: "unbekannt"`).
- `story_anmerkung` ist der Ort für „Frühjahr 1895", „nach Folge X", „in Ägypten" — alles was die zeitliche Einordnung erklärt, aber keinen Kalender-Eintrag rechtfertigt.
- `wiki`-Pfade verwenden URL-Encoding (`%20` für Leerzeichen) — die App baut daraus relative Links zur Wiki-Datei.
- Ausnahme: `sherlock-holmes-und-co` verweist auf die Konzeptseite `wiki/konzepte/sherlock-holmes-und-co.md`, da die Vorgänger-Reihe als Konzept gepflegt wird.
- Bei Schema-Änderungen `schema_version` heraufsetzen und in `vault/.../changelog.md` dokumentieren.
- Nach jeder Änderung an `folgen.json`: `python tools/validate.py` ausführen (Konsistenzprüfung Vault ↔ JSON, Details in `tools/validate.py`).
