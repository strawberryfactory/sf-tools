"""
ausgabe.py — Konsolen-, Markdown- und JSON-Ausgabe von quest.

Die Markdown-Rechnung ist so gebaut, dass sie direkt in einen PDF-Skill
gepiped werden kann (z.B. /piag-report oder /bco-pdf). Auf dem PDF steht
"Auftrag", nie "Quest" -- der Easteregg-Name bleibt im CLI.
"""

import datetime

from . import kern


def chf(betrag, waehrung="CHF"):
    """1234.5 -> 'CHF 1'234.50' (Schweizer Hochkomma-Tausender)."""
    s = f"{betrag:,.2f}".replace(",", "'")
    return f"{waehrung} {s}"


TYP_LABEL = {
    "stunde": "Arbeit", "schulung": "Schulung",
    "skill": "Skill", "auslage": "Auslage",
}


# -----------------------------
# Konsole
# -----------------------------
def kunden_tabelle(kunden):
    if not kunden:
        print("Noch keine Kunden. `quest kunde add <handle> \"<Name>\"`")
        return
    print(f"\n  {'Handle':<14} {'Name':<32} {'E-Mail':<28}")
    print("  " + "-" * 74)
    for k in kunden:
        print(f"  {k['handle']:<14} {k['name'][:32]:<32} {(k['email'] or '-'):<28}")
    print()


def auftraege_tabelle(auftraege):
    if not auftraege:
        print("Keine Auftraege.")
        return
    print(f"\n  {'#':>4} {'Kunde':<12} {'Titel':<36} {'Status':<14}")
    print("  " + "-" * 70)
    for a in auftraege:
        print(f"  {a['id']:>4} {a['kunde_handle'][:12]:<12} "
              f"{a['titel'][:36]:<36} {a['status']:<14}")
    print()


def auftrag_detail(auftrag, kunde, positionen, waehrung="CHF"):
    print("=" * 72)
    print(f"Auftrag #{auftrag['id']}  ·  {auftrag['titel']}")
    print(f"Kunde:  {kunde['name']} ({kunde['handle']})")
    print(f"Status: {auftrag['status']}   erstellt: {auftrag['erstellt']}")
    if auftrag["beschreibung"]:
        print(f"\n{auftrag['beschreibung']}")
    print("-" * 72)
    if not positionen:
        print("Noch keine Positionen erfasst.")
        print("=" * 72)
        return
    print(f"  {'#':>4} {'Datum':<11} {'Typ':<9} {'Text':<24} "
          f"{'Menge':>8} {'Ansatz':>9} {'Betrag':>11} {'V':>2}")
    print("  " + "-" * 82)
    offen = verrechnet = 0.0
    for p in positionen:
        v = "✓" if p["rechnung_id"] else "·"
        ansatz = "-" if p["ansatz"] is None else f"{p['ansatz']:.0f}"
        menge = f"{p['menge']:g} {p['einheit']}"
        print(f"  {p['id']:>4} {p['datum']:<11} {TYP_LABEL.get(p['typ'], p['typ']):<9} "
              f"{p['text'][:24]:<24} {menge:>8} {ansatz:>9} "
              f"{p['betrag']:>11.2f} {v:>2}")
        if p["rechnung_id"]:
            verrechnet += p["betrag"]
        else:
            offen += p["betrag"]
    print("  " + "-" * 82)
    print(f"  offen (noch nicht verrechnet): {chf(offen, waehrung):>20}")
    if verrechnet:
        print(f"  bereits verrechnet:            {chf(verrechnet, waehrung):>20}")
    print("=" * 72)


def rechnungen_tabelle(rechnungen, waehrung="CHF"):
    if not rechnungen:
        print("Noch keine Rechnungen.")
        return
    print(f"\n  {'Nummer':<14} {'Kunde':<12} {'Datum':<11} "
          f"{'Brutto':>13} {'Status':<10}")
    print("  " + "-" * 64)
    for r in rechnungen:
        print(f"  {r['nr']:<14} {r['kunde_handle'][:12]:<12} {r['datum']:<11} "
              f"{chf(r['brutto'], waehrung):>13} {r['status']:<10}")
    print()


# -----------------------------
# Markdown-Rechnung (PDF-pipebar)
# -----------------------------
def rechnung_markdown(rechnung, kunde, auftrag, positionen, einst):
    """Erzeugt eine Rechnung als Markdown. rechnung=None -> Entwurf/Vorschau."""
    w = einst.get("waehrung", "CHF")
    ist_entwurf = rechnung is None
    nr = "ENTWURF" if ist_entwurf else rechnung["nr"]
    datum = (datetime.date.today().isoformat() if ist_entwurf else rechnung["datum"])
    frist = int(einst.get("zahlungsfrist_tage", 30))
    faellig = kern.faelligkeit(datum, frist)

    tot = kern.rechnung_totale([dict(p) for p in positionen],
                               float(einst.get("mwst_satz", 0)))

    z = []
    z.append(f"# Rechnung {nr}")
    z.append("")
    # Absender
    z.append(f"**{einst.get('firma_name','')}**  ")
    if einst.get("firma_inhaber"):
        z.append(f"{einst['firma_inhaber']}  ")
    if einst.get("firma_adresse"):
        z.append(f"{einst['firma_adresse']}  ")
    if einst.get("firma_plz_ort"):
        z.append(f"{einst['firma_plz_ort']}  ")
    if einst.get("firma_email"):
        z.append(f"{einst['firma_email']}  ")
    if einst.get("firma_mwst_nr"):
        z.append(f"MWST-Nr. {einst['firma_mwst_nr']}  ")
    z.append("")
    # Empfaenger
    z.append("## Rechnungsempfaenger")
    z.append("")
    z.append(f"{kunde['name']}  ")
    if kunde["adresse"]:
        for zeile in str(kunde["adresse"]).splitlines():
            z.append(f"{zeile}  ")
    z.append("")
    # Kopfdaten
    z.append(f"Rechnungsdatum: {datum}  ")
    z.append(f"Faellig bis: {faellig} ({frist} Tage)  ")
    z.append(f"Auftrag: {auftrag['titel']}  ")
    z.append("")
    # Positionen
    z.append("## Positionen")
    z.append("")
    z.append("| Datum | Leistung | Menge | Ansatz | Betrag |")
    z.append("|---|---|---:|---:|---:|")
    for p in positionen:
        ansatz = "" if p["ansatz"] is None else chf(p["ansatz"], w)
        menge = f"{p['menge']:g} {p['einheit']}"
        z.append(f"| {p['datum']} | {p['text']} | {menge} | {ansatz} "
                 f"| {chf(p['betrag'], w)} |")
    z.append("")
    # Totale
    z.append("## Total")
    z.append("")
    z.append("| | |")
    z.append("|---|---:|")
    z.append(f"| Zwischentotal netto | {chf(tot['netto'], w)} |")
    if tot["mwst_satz"]:
        z.append(f"| MWST {tot['mwst_satz']:g}% | {chf(tot['mwst_betrag'], w)} |")
    z.append(f"| **Rechnungsbetrag** | **{chf(tot['brutto'], w)}** |")
    z.append("")
    if not tot["mwst_satz"]:
        z.append("_Nicht mehrwertsteuerpflichtig (Art. 10 Abs. 2 MWSTG)._")
        z.append("")
    # Zahlungskondition
    z.append("## Zahlung")
    z.append("")
    if einst.get("firma_iban"):
        z.append(f"Bitte innert {frist} Tagen auf IBAN {einst['firma_iban']}.")
    else:
        z.append(f"Bitte innert {frist} Tagen.")
    z.append("")
    z.append("Besten Dank fuer den Auftrag.")
    if ist_entwurf:
        z.append("")
        z.append("> **ENTWURF** -- noch keine Rechnungsnummer vergeben. "
                 "Mit `--stellen` definitiv erstellen.")
    return "\n".join(z) + "\n"


# -----------------------------
# Offerte
# -----------------------------
def offerten_tabelle(offerten, waehrung="CHF"):
    if not offerten:
        print("Noch keine Offerten.")
        return
    print(f"\n  {'Nummer/Entwurf':<16} {'Kunde':<12} {'Titel':<28} "
          f"{'Brutto':>13} {'Status':<11}")
    print("  " + "-" * 84)
    for o in offerten:
        nr = o["nr"] or f"(Entwurf #{o['id']})"
        print(f"  {nr:<16} {o['kunde_handle'][:12]:<12} {o['titel'][:28]:<28} "
              f"{chf(o['brutto'], waehrung):>13} {o['status']:<11}")
    print()


def offerte_detail(offerte, kunde, positionen, waehrung="CHF"):
    nr = offerte["nr"] or f"Entwurf #{offerte['id']}"
    print("=" * 72)
    print(f"Offerte {nr}  ·  {offerte['titel']}")
    print(f"Kunde:  {kunde['name']} ({kunde['handle']})")
    print(f"Status: {offerte['status']}", end="")
    if offerte["gueltig_bis"]:
        print(f"   gueltig bis: {offerte['gueltig_bis']}", end="")
    if offerte["auftrag_id"]:
        print(f"   -> Auftrag #{offerte['auftrag_id']}", end="")
    print()
    if offerte["einleitung"]:
        print(f"\n{offerte['einleitung']}")
    print("-" * 72)
    if not positionen:
        print("Noch keine Positionen. `quest skill/log/spese --offerte "
              f"{offerte['id']} ...`")
        print("=" * 72)
        return
    print(f"  {'#':>4} {'Typ':<9} {'Text':<28} {'Menge':>9} {'Ansatz':>9} {'Betrag':>12}")
    print("  " + "-" * 76)
    summe = 0.0
    for p in positionen:
        ansatz = "-" if p["ansatz"] is None else f"{p['ansatz']:.0f}"
        menge = f"{p['menge']:g} {p['einheit']}"
        print(f"  {p['id']:>4} {TYP_LABEL.get(p['typ'], p['typ']):<9} "
              f"{p['text'][:28]:<28} {menge:>9} {ansatz:>9} {p['betrag']:>12.2f}")
        summe += p["betrag"]
    print("  " + "-" * 76)
    print(f"  Summe netto: {chf(summe, waehrung):>20}")
    print("=" * 72)


def offerte_markdown(offerte, kunde, positionen, einst):
    """Offerte als Markdown (PDF-pipebar). offerte['nr'] None -> Entwurf."""
    import datetime
    w = einst.get("waehrung", "CHF")
    nr = offerte["nr"] or "ENTWURF"
    datum = offerte["datum"] or datetime.date.today().isoformat()
    gueltig_tage = int(einst.get("offerte_gueltig_tage", 30))
    gueltig = offerte["gueltig_bis"] or kern.faelligkeit(datum, gueltig_tage)
    tot = kern.rechnung_totale([dict(p) for p in positionen],
                               float(einst.get("mwst_satz", 0)))

    z = []
    z.append(f"# Offerte {nr}")
    z.append("")
    z.append(f"**{einst.get('firma_name','')}**  ")
    if einst.get("firma_inhaber"):
        z.append(f"{einst['firma_inhaber']}  ")
    if einst.get("firma_adresse"):
        z.append(f"{einst['firma_adresse']}  ")
    if einst.get("firma_plz_ort"):
        z.append(f"{einst['firma_plz_ort']}  ")
    if einst.get("firma_email"):
        z.append(f"{einst['firma_email']}  ")
    z.append("")
    z.append("## Fuer")
    z.append("")
    z.append(f"{kunde['name']}  ")
    if kunde["adresse"]:
        for zeile in str(kunde["adresse"]).splitlines():
            z.append(f"{zeile}  ")
    z.append("")
    z.append(f"Datum: {datum}  ")
    z.append(f"Gueltig bis: {gueltig}  ")
    z.append("")
    z.append(f"## {offerte['titel']}")
    z.append("")
    if offerte["einleitung"]:
        z.append(offerte["einleitung"])
        z.append("")
    z.append("## Leistungen und Aufwand")
    z.append("")
    z.append("| Position | Menge | Ansatz | Betrag |")
    z.append("|---|---:|---:|---:|")
    for p in positionen:
        ansatz = "" if p["ansatz"] is None else chf(p["ansatz"], w)
        menge = f"{p['menge']:g} {p['einheit']}"
        z.append(f"| {p['text']} | {menge} | {ansatz} | {chf(p['betrag'], w)} |")
    z.append("")
    z.append("| | |")
    z.append("|---|---:|")
    z.append(f"| Total netto | {chf(tot['netto'], w)} |")
    if tot["mwst_satz"]:
        z.append(f"| MWST {tot['mwst_satz']:g}% | {chf(tot['mwst_betrag'], w)} |")
    z.append(f"| **Offertbetrag** | **{chf(tot['brutto'], w)}** |")
    z.append("")
    if not tot["mwst_satz"]:
        z.append("_Nicht mehrwertsteuerpflichtig (Art. 10 Abs. 2 MWSTG)._")
        z.append("")
    z.append("## Konditionen")
    z.append("")
    z.append(f"Diese Offerte ist gueltig bis {gueltig}. Skill-Pauschalen sind "
             "fixe Preise; CLI-Werkzeuge sind quelloffen und kostenlos. "
             "Schulungs- und Arbeitsstunden werden nach effektivem Aufwand "
             "verrechnet, die genannten Stunden sind eine Schaetzung.")
    z.append("")
    if nr == "ENTWURF":
        z.append("> **ENTWURF** -- noch keine Offertnummer. "
                 "Mit `quest offerte stellen` definitiv machen.")
    return "\n".join(z) + "\n"
