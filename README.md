# sf-tools

Shell- und CLI-Werkzeuge der **Strawberry Factory**. Kleine, eigenstaendige
Tools im Stil von `note`/`agenda` — eines pro Aufgabe, Daten getrennt vom Code.

Public, MIT (ausser den Schriften in `fonts/`, die unter SIL-OFL stehen).

| Tool | Zweck |
|------|-------|
| [`quest`](quest/) | Faktura: Kunde → Offerte → Auftrag → Stunden/Skills/Spesen → Rechnung. SQLite, getrennte Nummernkreise. |
| [`sf_print.py`](sf_print.py) | Monospace-Markdown → PDF im `glow`-Stil (Iosevka, schwarz-weiss, Box-Drawing-Tabellen). |
| [`tasks.sh`](tasks.sh) | YAML-Task-Viewer fuer `tasks.yaml`-Listen (Filter nach Prio/Status/Frist, optional via `glow`). |

## Installation (Alias)

Die Tools werden nicht installiert, sondern per Alias eingebunden. Beispiel
(`functions.zsh` oder `.zshrc`):

```sh
SFT="$HOME/Documents/1_arbeit/1d_strawberryfactory/repos/sf-tools"
alias quest="QUEST_DB=\"$HOME/.../management/db/quest.sqlite\" python3 $SFT/quest"
alias sf-print="python3 $SFT/sf_print.py"
alias tasks="bash $SFT/tasks.sh"
```

`quest` legt seine Datenbank **ausserhalb** des Repos an (`$QUEST_DB`, sonst
`~/.config/quest/quest.sqlite`) — es kommen nie Kundendaten in git.

## quest

Faktura-CLI. Voller Workflow und Garantien in [`quest/README.md`](quest/README.md).

```sh
quest kunde add bco "BCO Vorsorge und Treuhand" --adresse "4600 Olten"
quest offerte add --kunde bco "KI-Skills" -e "Vier Skills + Schulung."
quest skill "bco-finanzplan" --offerte 1
quest offerte stellen 1
quest offerte md OF-2026-001 | sf-print -o offerte.pdf
```

13 Tests: `python3 -m pytest quest/ -q`

## sf-print

Liest Markdown von stdin oder Datei, schreibt PDF. Tabellen-Spalten richten sich
nach der Markdown-Ausrichtung (`---:` = rechts), darum passt `quest … md`
automatisch sauber.

```sh
sf-print bericht.md -o bericht.pdf
quest rechnung md 2026-001 | sf-print -o rechnung.pdf
```

Schrift: **Iosevka** aus `fonts/` (oder `$SF_PRINT_FONT_DIR`), sonst DejaVu Mono,
sonst Courier. Iosevka ist SIL-OFL und darf eingebettet werden.

## Abhaengigkeiten

```sh
pip install fpdf2          # sf-print
brew install yq glow       # tasks.sh (glow optional)
```
