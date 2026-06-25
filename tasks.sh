# ─────────────────────────────────────────────────────────────

# tasks — YAML Task-Viewer

# Braucht: yq (mikefarah v4+) · glow (optional)

# brew install yq glow

# ─────────────────────────────────────────────────────────────

tasks() {
local file="tasks.yaml"
local prio_max="" status_filter="" verantw_filter="" days=""
local only_open=false include_archiv=false no_glow=false

local _help='tasks — Task-Viewer für YAML-Tasklisten

USAGE
tasks [OPTIONS]

OPTIONS
-p N            Prio ≤ N (z.B. -p 2 zeigt Prio 1 und 2)
-s STATUS       Nur Status (open, waiting, next_action, done)
-v KÜRZEL       Nur Verantwortlicher (SH, BF, RS, …)
-o              Nur offene Tasks (alles ausser done)
-d N            Nur Tasks fällig in den nächsten N Tagen
-a              Archiv einbeziehen (tasks_archiv.yaml)
-f FILE         Andere YAML-Datei (Default: ./tasks.yaml)
-n              Kein glow, raw Markdown ausgeben
-h              Diese Hilfe

BEISPIELE
tasks                   alle Tasks, sortiert nach Prio + ID
tasks -p 2              Prio 1 und 2
tasks -o -v SH          nur offene von SH
tasks -d 7              was diese Woche ansteht
tasks -p 1 -o           die Alarmglocke'

while [[ $# -gt 0 ]]; do
case "$1" in
-h|--help)  printf '%s\n' "$_help"; return 0 ;;
-p) prio_max="$2"; shift 2 ;;
-s) status_filter="$2"; shift 2 ;;
-v) verantw_filter="$2"; shift 2 ;;
-o) only_open=true; shift ;;
-d) days="$2"; shift 2 ;;
-a) include_archiv=true; shift ;;
-f) file="$2"; shift 2 ;;
-n) no_glow=true; shift ;;
*)  echo >&2 "Unbekannte Option: $1"; printf '%s\n' "$_help"; return 1 ;;
esac
done

[[ -f "$file" ]] || { echo >&2 "Datei nicht gefunden: $file"; return 1; }

# yq Filter bauen

local filter='.tasks'
[[ -n "$prio_max" ]] && filter="$filter | map(select(.prioritaet != null and .prioritaet <= $prio_max))"
[[ -n "$status_filter" ]] && filter="$filter | map(select(.status == \"$status_filter\"))"
[[ -n "$verantw_filter" ]] && filter="$filter | map(select(.verantwortlich == \"$verantw_filter\"))"
$only_open && filter="$filter | map(select(.status != \"done\"))"

if [[ -n "$days" ]]; then
local today cutoff
today=$(date +%Y-%m-%d)
# macOS BSD date
cutoff=$(date -v+"$days"d +%Y-%m-%d 2>/dev/null || date -d "+$days days" +%Y-%m-%d)
filter="$filter | map(select(.frist != null and (.frist | tostring) >= \"$today\" and (.frist | tostring) <= \"$cutoff\"))"
fi

filter="$filter | sort_by((.prioritaet // 99), .id)"

# Quellen sammeln

local sources=("$file")
if $include_archiv; then
local archiv="${file%.yaml}_archiv.yaml"
[[ -f "$archiv" ]] && sources+=("$archiv")
fi

# Markdown-Tabelle generieren

local cols desc_max
# $COLUMNS ist Zsh-Built-in und gibt immer die echte Pane-Breite zurück
cols=${COLUMNS:-$(tput cols 2>/dev/null || echo 80)}
# Overhead: ID(8)+Prio(4)+Status(11)+Frist(10)+V(2)+Borders+Padding ≈ 58
desc_max=$(( cols - 58 ))
(( desc_max < 20 )) && desc_max=20

local md
local yq_expr="$filter
| \"| ID | Prio | Status | Frist | V | Beschrieb |\" as \$header
| \"|---|---|---|---|---|---|\" as \$sep
| map(
  \"| \" + .id
  + \" | \" + (.prioritaet // \"-\" | tostring)
  + \" | \" + (.status // \"-\")
  + \" | \" + (.frist // \"kein Frist\" | tostring)
  + \" | \" + (.verantwortlich // \"-\")
  + \" | \" + ((.beschrieb // \"-\") | sub(\"[|]\"; \"/\") | .[0:$desc_max])
  + \" |\"
) as \$rows
| [\$header, \$sep] + \$rows
| .[]"
md=$(yq eval-all "$yq_expr" "${sources[@]}")

local line_count
line_count=$(echo "$md" | wc -l | tr -d ' ')
if [[ $line_count -le 2 ]]; then
echo "Keine Tasks gefunden."
return 0
fi

local count=$((line_count - 2))
local header="# Tasks ($count) — $file"
[[ -n "$prio_max" ]] && header="$header · Prio ≤ $prio_max"
[[ -n "$status_filter" ]] && header="$header · Status: $status_filter"
[[ -n "$verantw_filter" ]] && header="$header · V: $verantw_filter"
$only_open && header="$header · nur offen"
[[ -n "$days" ]] && header="$header · fällig in $days Tagen"

if ! $no_glow && command -v glow &>/dev/null; then
  printf '%s\n\n%s\n' "$header" "$md" | glow -w "$cols" -
else
  printf '\n%s\n\n' "$header"
  echo "$md" | sed 's/^[[:space:]]*|/|/' | column -t -s '|'
fi
}

# ─────────────────────────────────────────────────────────────
# p — PIAG Projekt-Navigator
# p 3135            → cd in Projektordner
# p 3135/1_Admin    → cd in Unterordner
# ─────────────────────────────────────────────────────────────

p() {
  local base="${PIAG_ROOT:-}"
  if [[ -z "$base" ]]; then
    base=$(find "$HOME/Library/CloudStorage" -maxdepth 1 -type d -name "*Partner*" 2>/dev/null | head -1)
  fi
  [[ -z "$base" ]] && { echo >&2 "PIAG-Ordner nicht gefunden. Setze PIAG_ROOT in .zshrc"; return 1; }

  local input="${1:-}"
  local num="${input%%/*}"
  local sub="${input#*/}"
  [[ "$sub" == "$input" ]] && sub=""

  [[ -z "$num" ]] && { echo >&2 "Usage: p <projektnr>[/unterordner]"; return 1; }

  local dir
  dir=$(find "$base" -maxdepth 1 -type d -name "${num}*" 2>/dev/null | head -1)

  [[ -z "$dir" ]] && { echo >&2 "Projekt $num nicht gefunden"; return 1; }

  if [[ -n "$sub" ]]; then
    cd "$dir/$sub" || { echo >&2 "Unterordner '$sub' nicht gefunden in: $dir"; return 1; }
  else
    cd "$dir"
  fi
  echo "${PWD/$HOME/~}"
}

# ─────────────────────────────────────────────────────────────
# Shell-Completion fuer p
# ─────────────────────────────────────────────────────────────
_p() {
  local base="${PIAG_ROOT:-}"
  if [[ -z "$base" ]]; then
    base=$(find "$HOME/Library/CloudStorage" -maxdepth 1 -type d -name "*Partner*" 2>/dev/null | head -1)
  fi
  [[ -z "$base" ]] && return

  local current="${words[CURRENT]}"

  # noch kein "/" getippt → Projektnummern mit Namen als Description
  if [[ "$current" != */* ]]; then
    local -a projekte
    local d name num
    for d in "$base"/*(/N); do
      name="${d:t}"
      num="${name%% *}"
      [[ "$num" =~ ^[0-9]{3,4}$ ]] && projekte+=("${num}:${name}")
    done
    _describe -t projekte 'PIAG-Projekt' projekte
    return
  fi

  # "/" getippt → Unterordner des Projekts (zsh-native)
  local num="${current%%/*}"
  local projekt_dir
  projekt_dir=$(find "$base" -maxdepth 1 -type d -name "${num}*" 2>/dev/null | head -1)
  [[ -z "$projekt_dir" ]] && return

  _files -W "$projekt_dir" -/ -P "${num}/"
}

compdef _p p