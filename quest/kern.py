"""
kern.py — Rechenkern von quest.

Reine Funktionen, keine DB, keine Ausgabe. Geld wird kaufmaennisch gerundet,
Endbetrag auf 5 Rappen (Schweizer Praxis). Alles deterministisch und testbar.
"""

import datetime


# -----------------------------
# Positionstypen
# -----------------------------
# typ            -> (einheit, braucht_ansatz)
#   stunde       Arbeitszeit, Ansatz CHF/h
#   schulung     Schulungszeit, Ansatz CHF/h
#   skill        verkaufter Skill, Pauschale CHF/Stk
#   auslage      Spesen 1:1 weiterverrechnet, kein Ansatz
POSITIONSTYPEN = {
    "stunde":   {"einheit": "h",   "braucht_ansatz": True},
    "schulung": {"einheit": "h",   "braucht_ansatz": True},
    "skill":    {"einheit": "Stk", "braucht_ansatz": True},
    "auslage":  {"einheit": "CHF", "braucht_ansatz": False},
}

# Welcher Tarif-Schluessel gilt als Default-Ansatz je Typ.
TARIF_SCHLUESSEL = {
    "stunde": "tarif_stunde",
    "schulung": "tarif_schulung",
    "skill": "tarif_skill",
}


def rappen_runden(betrag):
    """Rundet auf 5 Rappen (0.05). Schweizer Rechnungspraxis."""
    return round(round(betrag / 0.05) * 0.05, 2)


def position_betrag(typ, menge, ansatz):
    """Betrag einer Position in CHF.

    auslage: Betrag = menge (1:1), ansatz wird ignoriert.
    sonst:   Betrag = menge * ansatz.
    """
    if typ == "auslage":
        return round(menge, 2)
    if ansatz is None:
        raise ValueError(f"Typ '{typ}' braucht einen Ansatz.")
    return round(menge * ansatz, 2)


def rechnung_totale(positionen, mwst_satz):
    """Aggregiert Positionen zu Netto / MwSt / Brutto.

    positionen : Iterable von dicts mit Schluessel 'betrag'.
    mwst_satz  : Prozentsatz (z.B. 8.1) oder 0 wenn nicht steuerpflichtig.
    Rueckgabe  : dict(netto, mwst_satz, mwst_betrag, brutto).
    """
    netto = round(sum(p["betrag"] for p in positionen), 2)
    mwst_betrag = round(netto * mwst_satz / 100.0, 2)
    brutto = rappen_runden(netto + mwst_betrag)
    return {
        "netto": netto,
        "mwst_satz": mwst_satz,
        "mwst_betrag": mwst_betrag,
        "brutto": brutto,
    }


def naechste_rechnungsnummer(bestehende_nummern, praefix="", jahr=None):
    """Lueckenlose Rechnungsnummer im Format [praefix]JAHR-NNN.

    bestehende_nummern : Liste aller bisher vergebenen Nummern (auch stornierte!
                         -- stornierte Nummern bleiben vergeben, das ist gewollt).
    Naechste Sequenz   : hoechste im Jahr gefundene Sequenz + 1, beginnend bei 1.
    """
    if jahr is None:
        jahr = datetime.date.today().year
    marke = f"{praefix}{jahr}-"
    max_seq = 0
    for nr in bestehende_nummern:
        if nr.startswith(marke):
            schwanz = nr[len(marke):]
            if schwanz.isdigit():
                max_seq = max(max_seq, int(schwanz))
    return f"{marke}{max_seq + 1:03d}"


def faelligkeit(rechnungsdatum_iso, frist_tage):
    """Faelligkeitsdatum als ISO-String aus Rechnungsdatum + Zahlungsfrist."""
    d = datetime.date.fromisoformat(rechnungsdatum_iso)
    return (d + datetime.timedelta(days=int(frist_tage))).isoformat()


def parse_menge(roh, suffix=None):
    """Parst '4h', '1.5', '2 Stk' -> float. Optionales Einheiten-Suffix wird entfernt."""
    s = str(roh).strip().lower().replace(",", ".")
    for suf in filter(None, [suffix, "h", "stk", "chf", "std", "x"]):
        if s.endswith(suf):
            s = s[: -len(suf)].strip()
            break
    return float(s)
