# quest

Kunden, Auftraege, Stunden, Auslagen und Rechnungen fuer Strawberry Factory.
CLI im Stil von `kabelberechnung` / `kurzschlussberechnung`, Daten in SQLite.

Intern heisst ein Auftrag *quest*. Auf der Rechnung steht "Auftrag" -- der
Easteregg bleibt im Terminal.

## Installation

Public MIT, Teil von `sf-calc`. CLIs holst du selber, Daten bleiben bei dir.

```sh
alias quest='python3 -m quest'   # in functions.zsh
```

Die Datenbank liegt **ausserhalb** des Repos: `~/.config/quest/quest.sqlite`
(oder `$QUEST_DB`, oder `quest --db <pfad>`). Keine Kundendaten in git.

## Einmalig: Firma einrichten

```sh
quest firma show
quest firma set firma_adresse "Bahnhofstrasse 1"
quest firma set firma_plz_ort "5000 Aarau"
quest firma set firma_iban   "CH.. .. .."
quest firma set firma_email  "hallo@strawberryfactory.org"
```

Tarife (Default je 1000): `tarif_schulung`, `tarif_skill`, `tarif_stunde`.
CLIs sind gratis (`tarif_cli = 0`), die holt der Kunde selber.

MwSt: Einzelfirma unter 100k -> `mwst_satz = 0` (Default). Als GmbH oder ueber
der Schwelle: `quest firma set mwst_satz 8.1` und MWST-Nr. setzen. Wirkt nur
auf neue Rechnungen, bestehende bleiben.

## Workflow

```sh
quest kunde add muster "Muster AG" --adresse "8000 Musterstadt"

# Offerte (Schaetzung, eigener Nummernkreis OF-JAHR-NNN)
quest offerte add --kunde muster "KI-Skills Vorsorge" -e "Vier Skills + Schulung."
quest skill "sf-finanzplan" --offerte 1          # gleiche Verben, Ziel --offerte
quest log 8h --offerte 1 --typ schulung
quest spese 80 --offerte 1 "Anfahrt"
quest offerte stellen 1                            # Nummer + Gueltigkeit
quest offerte md OF-2026-001 | <pdf-skill>         # -> PDF
quest offerte annehmen OF-2026-001                 # -> Auftrag mit Positionen

# Auftrag (Ist-Aufwand, Ziel --auftrag)
quest log 4h --auftrag 1 --typ schulung
quest skill "sf-finanzplan" --auftrag 1
quest spese 42.50 --auftrag 1 "SBB Musterstadt"
quest auftrag show 1

# Rechnung (eigener Nummernkreis JAHR-NNN)
quest rechnung erstellen --auftrag 1                      # Vorschau (Entwurf)
quest rechnung erstellen --auftrag 1 --stellen           # definitiv, Nummer
quest rechnung md 2026-001 | <pdf-skill>                 # -> PDF
quest rechnung bezahlt 2026-001
```

Fluss: **Kunde → Offerte → angenommen → Auftrag → log/skill/spese → Rechnung.**
`log`, `skill`, `spese` schreiben mit `--offerte` in die Schaetzung, mit
`--auftrag` in den Ist-Aufwand. Beim Annehmen wandern die Offertpositionen als
Startbasis in den Auftrag (`--leer` fuer einen leeren Auftrag).

## Garantien

- Offert- und Rechnungsnummern in **getrennten Kreisen** (`OF-2026-001` vs
  `2026-001`), beide lueckenlos, erst beim Stellen vergeben.
- Gestellte Offerte ist eingefroren -- keine Positionsaenderung mehr.
- Eine Position landet auf genau einer Rechnung -- keine Doppelverrechnung.
- Verrechnete Positionen sind gesperrt; Korrektur via `quest rechnung storno`
  (Nummer bleibt vergeben, das ist gewollt).
- Rappenrundung auf 0.05 beim Endbetrag.

## Module

| Datei | Inhalt |
|---|---|
| `kern.py` | reine Rechenlogik (Rundung, Totale, Nummernkreis) |
| `db.py` | SQLite-Schicht: kunde, offerte, auftrag, position, rechnung |
| `ausgabe.py` | Konsole, Markdown-Offerte/-Rechnung, JSON |
| `cli.py` | argparse-Subcommands |
| `test_quest.py` | 13 Tests (`python3 -m pytest quest/ -q`) |
