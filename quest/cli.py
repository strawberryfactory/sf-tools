"""
cli.py — Kommandozeile von quest.

  quest kunde add bco "BCO Vorsorge und Treuhand"
  quest auftrag add --kunde bco "KI-Skills Vorsorge"
  quest log 4h --auftrag 1 --typ schulung
  quest skill --auftrag 1 "bco-finanzplan"
  quest spese 42.50 --auftrag 1 "SBB Olten-Aarau"
  quest auftrag show 1
  quest rechnung erstellen --auftrag 1            # Vorschau (Entwurf)
  quest rechnung erstellen --auftrag 1 --stellen  # definitiv, Nummer vergeben
  quest rechnung erstellen --auftrag 1 --stellen --md > rechnung.md

Ansaetze kommen aus den Einstellungen (quest firma show); --ansatz override.
DB liegt unter ~/.config/quest/quest.sqlite (oder $QUEST_DB / --db).
"""

import argparse
import json
import sys

from . import kern
from . import db
from . import ausgabe


# -----------------------------
# Helfer
# -----------------------------
def _con(args):
    return db.verbinden(db.db_pfad(getattr(args, "db", None)))


def _default_ansatz(con, typ, override):
    if override is not None:
        return float(override)
    schluessel = kern.TARIF_SCHLUESSEL.get(typ)
    return db.einst_float(con, schluessel) if schluessel else None


# -----------------------------
# kunde
# -----------------------------
def cmd_kunde_add(args):
    con = _con(args)
    kid = db.kunde_add(con, args.handle, args.name,
                       adresse=args.adresse, email=args.email)
    print(f"🍓 Kunde #{kid} angelegt: {args.name} ({args.handle.lower()})")


def cmd_kunde_list(args):
    ausgabe.kunden_tabelle(db.kunde_list(_con(args)))


def cmd_kunde_show(args):
    con = _con(args)
    k = db.kunde_finden(con, args.ref)
    auftraege = db.auftrag_list(con, kunde_id=k["id"])
    print(f"\n{k['name']}  ({k['handle']})")
    for feld in ("adresse", "email", "notiz"):
        if k[feld]:
            print(f"  {feld}: {k[feld]}")
    ausgabe.auftraege_tabelle(auftraege)


def cmd_kunde_set(args):
    con = _con(args)
    k = db.kunde_finden(con, args.ref)
    db.kunde_set(con, k["id"], args.feld, args.wert)
    print(f"✓ {k['handle']}.{args.feld} = {args.wert}")


# -----------------------------
# auftrag
# -----------------------------
def cmd_auftrag_add(args):
    con = _con(args)
    k = db.kunde_finden(con, args.kunde)
    aid = db.auftrag_add(con, k["id"], args.titel, beschreibung=args.beschreibung)
    print(f"🍓 Auftrag #{aid} fuer {k['handle']}: {args.titel}")


def cmd_auftrag_list(args):
    con = _con(args)
    kid = db.kunde_finden(con, args.kunde)["id"] if args.kunde else None
    ausgabe.auftraege_tabelle(db.auftrag_list(con, kunde_id=kid, status=args.status))


def cmd_auftrag_show(args):
    con = _con(args)
    a = db.auftrag_finden(con, args.id)
    k = db.kunde_finden(con, a["kunde_id"])
    pos = db.positionen(con, a["id"])
    ausgabe.auftrag_detail(a, k, pos, waehrung=db.einst_holen(con, "waehrung", "CHF"))


def cmd_auftrag_status(args):
    con = _con(args)
    a = db.auftrag_finden(con, args.id)
    db.auftrag_status(con, a["id"], args.status)
    print(f"✓ Auftrag #{a['id']} -> {args.status}")


# -----------------------------
# Positionen: log / skill / spese  (Ziel: --auftrag ODER --offerte)
# -----------------------------
def _ziel(con, args):
    """Ermittelt das Ziel einer Position: ('offerte', row) oder ('auftrag', row)."""
    if getattr(args, "offerte", None):
        o = db.offerte_finden(con, args.offerte)
        if o["nr"]:
            raise db.DBFehler(
                f"Offerte {o['nr']} ist gestellt -- keine Positionen mehr aenderbar.")
        return "offerte", o
    a = db.auftrag_finden(con, args.auftrag)
    return "auftrag", a


def _schreibe_position(con, kind, ziel, typ, text, menge, ansatz, betrag, datum):
    einheit = kern.POSITIONSTYPEN[typ]["einheit"]
    if kind == "auftrag":
        return db.position_add(con, ziel["id"], typ, text, menge, einheit,
                               ansatz, betrag, datum)
    pid = db.offerte_pos_add(con, ziel["id"], typ, text, menge, einheit, ansatz, betrag)
    db.offerte_totale(con, ziel["id"], db.einst_float(con, "mwst_satz"))
    return pid


def _ziel_label(kind, ziel):
    return f"Auftrag #{ziel['id']}" if kind == "auftrag" else f"Offerte #{ziel['id']}"


def cmd_log(args):
    con = _con(args)
    if args.typ not in ("stunde", "schulung"):
        print("🍓 `log` ist fuer Stunden. Skills -> `quest skill`, "
              "Spesen -> `quest spese`.", file=sys.stderr)
        sys.exit(1)
    kind, ziel = _ziel(con, args)
    menge = kern.parse_menge(args.menge, "h")
    text = args.text or ("Schulung" if args.typ == "schulung" else "Arbeit")
    ansatz = _default_ansatz(con, args.typ, args.ansatz)
    betrag = kern.position_betrag(args.typ, menge, ansatz)
    pid = _schreibe_position(con, kind, ziel, args.typ, text, menge, ansatz,
                             betrag, args.datum)
    print(f"✓ #{pid} · {_ziel_label(kind, ziel)} · {menge:g}h × {ansatz:.0f} "
          f"= {ausgabe.chf(betrag)}")


def cmd_skill(args):
    con = _con(args)
    kind, ziel = _ziel(con, args)
    menge = float(args.menge)
    ansatz = _default_ansatz(con, "skill", args.ansatz)
    betrag = kern.position_betrag("skill", menge, ansatz)
    pid = _schreibe_position(con, kind, ziel, "skill", args.name, menge, ansatz,
                             betrag, args.datum)
    print(f"✓ #{pid} · {_ziel_label(kind, ziel)} · Skill '{args.name}' "
          f"({menge:g} × {ansatz:.0f}) = {ausgabe.chf(betrag)}")


def cmd_spese(args):
    con = _con(args)
    kind, ziel = _ziel(con, args)
    betrag = kern.parse_menge(args.betrag, "chf")
    pid = _schreibe_position(con, kind, ziel, "auslage", args.text, betrag, None,
                             round(betrag, 2), args.datum)
    print(f"✓ #{pid} · {_ziel_label(kind, ziel)} · Auslage '{args.text}' "
          f"= {ausgabe.chf(betrag)}")


def cmd_pos_del(args):
    con = _con(args)
    db.position_loeschen(con, args.id)
    print(f"✓ Position #{args.id} geloescht.")


# -----------------------------
# rechnung
# -----------------------------
def cmd_rechnung_erstellen(args):
    con = _con(args)
    a = db.auftrag_finden(con, args.auftrag)
    k = db.kunde_finden(con, a["kunde_id"])
    offen = db.positionen(con, a["id"], nur_offen=True)
    if not offen:
        print("🍓 Keine offenen Positionen auf diesem Auftrag. Nichts zu verrechnen.",
              file=sys.stderr)
        sys.exit(1)
    einst = db.einst_alle(con)

    if args.stellen:
        r = db.rechnung_erstellen(
            con, a, k, offen,
            mwst_satz=float(einst.get("mwst_satz", 0)),
            frist_tage=int(einst.get("zahlungsfrist_tage", 30)),
            praefix=einst.get("rechnung_praefix", ""),
        )
        verrechnet = db.positionen(con, a["id"])
        verrechnet = [p for p in verrechnet if p["rechnung_id"] == r["id"]]
        if args.json:
            print(json.dumps(dict(r), ensure_ascii=False))
        elif args.md:
            print(ausgabe.rechnung_markdown(r, k, a, verrechnet, einst), end="")
        else:
            print(f"🍓 Rechnung {r['nr']} erstellt · {ausgabe.chf(r['brutto'])} "
                  f"· {len(verrechnet)} Positionen")
            print(f"   Markdown:  quest rechnung md {r['nr']}")
    else:
        # Vorschau, keine Nummer, keine DB-Aenderung
        tot = kern.rechnung_totale([dict(p) for p in offen],
                                   float(einst.get("mwst_satz", 0)))
        if args.json:
            print(json.dumps({"entwurf": True, **tot,
                              "n_positionen": len(offen)}, ensure_ascii=False))
        elif args.md:
            print(ausgabe.rechnung_markdown(None, k, a, offen, einst), end="")
        else:
            print(f"ENTWURF · Auftrag #{a['id']} · {len(offen)} offene Positionen")
            print(f"  netto  {ausgabe.chf(tot['netto'])}")
            if tot["mwst_satz"]:
                print(f"  MWST   {ausgabe.chf(tot['mwst_betrag'])} ({tot['mwst_satz']:g}%)")
            print(f"  brutto {ausgabe.chf(tot['brutto'])}")
            print("  -> definitiv erstellen mit --stellen")


def cmd_rechnung_list(args):
    con = _con(args)
    ausgabe.rechnungen_tabelle(db.rechnung_list(con),
                               waehrung=db.einst_holen(con, "waehrung", "CHF"))


def cmd_rechnung_md(args):
    con = _con(args)
    r = db.rechnung_finden(con, args.nr)
    a = db.auftrag_finden(con, r["auftrag_id"])
    k = db.kunde_finden(con, r["kunde_id"])
    pos = [p for p in db.positionen(con, a["id"]) if p["rechnung_id"] == r["id"]]
    print(ausgabe.rechnung_markdown(r, k, a, pos, db.einst_alle(con)), end="")


def cmd_rechnung_bezahlt(args):
    con = _con(args)
    db.rechnung_finden(con, args.nr)
    db.rechnung_status(con, args.nr, "bezahlt")
    print(f"✓ Rechnung {args.nr} als bezahlt markiert.")


def cmd_rechnung_storno(args):
    con = _con(args)
    db.rechnung_finden(con, args.nr)
    db.rechnung_status(con, args.nr, "storniert")
    print(f"✓ Rechnung {args.nr} storniert (Nummer bleibt vergeben).")


# -----------------------------
# offerte
# -----------------------------
def cmd_offerte_add(args):
    con = _con(args)
    k = db.kunde_finden(con, args.kunde)
    oid = db.offerte_add(con, k["id"], args.titel, einleitung=args.einleitung)
    print(f"🍓 Offerte #{oid} (Entwurf) fuer {k['handle']}: {args.titel}")
    print(f"   Positionen: quest skill/log/spese --offerte {oid} ...")


def cmd_offerte_list(args):
    con = _con(args)
    kid = db.kunde_finden(con, args.kunde)["id"] if args.kunde else None
    ausgabe.offerten_tabelle(db.offerte_list(con, kunde_id=kid, status=args.status),
                             waehrung=db.einst_holen(con, "waehrung", "CHF"))


def cmd_offerte_show(args):
    con = _con(args)
    o = db.offerte_finden(con, args.ref)
    k = db.kunde_finden(con, o["kunde_id"])
    pos = db.offerte_positionen(con, o["id"])
    ausgabe.offerte_detail(o, k, pos, waehrung=db.einst_holen(con, "waehrung", "CHF"))


def cmd_offerte_stellen(args):
    con = _con(args)
    o = db.offerte_finden(con, args.ref)
    einst = db.einst_alle(con)
    r = db.offerte_stellen(
        con, o,
        praefix=einst.get("offerte_praefix", "OF-"),
        gueltig_tage=int(einst.get("offerte_gueltig_tage", 30)),
        mwst_satz=float(einst.get("mwst_satz", 0)),
    )
    print(f"🍓 Offerte {r['nr']} gestellt · {ausgabe.chf(r['brutto'])} "
          f"· gueltig bis {r['gueltig_bis']}")
    print(f"   Markdown:  quest offerte md {r['nr']}")


def cmd_offerte_md(args):
    con = _con(args)
    o = db.offerte_finden(con, args.ref)
    k = db.kunde_finden(con, o["kunde_id"])
    pos = db.offerte_positionen(con, o["id"])
    print(ausgabe.offerte_markdown(o, k, pos, db.einst_alle(con)), end="")


def cmd_offerte_annehmen(args):
    con = _con(args)
    o = db.offerte_finden(con, args.ref)
    aid = db.offerte_annehmen(con, o, uebernehmen=not args.leer)
    wie = "leer" if args.leer else "mit uebernommenen Positionen"
    print(f"🍓 Offerte angenommen -> Auftrag #{aid} angelegt ({wie}).")
    if not args.leer:
        print(f"   Verrechnen sobald fertig: quest rechnung erstellen "
              f"--auftrag {aid} --stellen")


def cmd_offerte_ablehnen(args):
    con = _con(args)
    o = db.offerte_finden(con, args.ref)
    db.offerte_status(con, o["id"], "abgelehnt")
    print(f"✓ Offerte {o['nr'] or '#'+str(o['id'])} als abgelehnt markiert.")


def cmd_offerte_pos_del(args):
    con = _con(args)
    oid = db.offerte_pos_loeschen(con, args.id)
    db.offerte_totale(con, oid, db.einst_float(con, "mwst_satz"))
    print(f"✓ Offert-Position #{args.id} geloescht.")


# -----------------------------
# firma (Einstellungen)
# -----------------------------
def cmd_firma_show(args):
    con = _con(args)
    print("\nEinstellungen (quest firma set <schluessel> <wert>):")
    for k, v in sorted(db.einst_alle(con).items()):
        print(f"  {k:<22} {v}")
    print()


def cmd_firma_set(args):
    con = _con(args)
    if args.schluessel not in db.DEFAULT_EINSTELLUNGEN:
        print(f"🍓 Unbekannter Schluessel '{args.schluessel}'. "
              f"`quest firma show` zeigt alle.", file=sys.stderr)
        sys.exit(1)
    db.einst_setzen(con, args.schluessel, args.wert)
    print(f"✓ {args.schluessel} = {args.wert}")


# -----------------------------
# Parser
# -----------------------------
def build_parser():
    p = argparse.ArgumentParser(
        prog="quest",
        description="quest — Kunden, Auftraege, Stunden, Auslagen, Rechnungen (SF).",
        epilog="Beispiele:\n"
               "  quest kunde add bco \"BCO Vorsorge und Treuhand\"\n"
               "  quest auftrag add --kunde bco \"KI-Skills Vorsorge\"\n"
               "  quest log 4h --auftrag 1 --typ schulung\n"
               "  quest skill --auftrag 1 \"bco-finanzplan\"\n"
               "  quest spese 42.50 --auftrag 1 \"SBB Olten-Aarau\"\n"
               "  quest rechnung erstellen --auftrag 1 --stellen --md > rechnung.md\n",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--db", help="DB-Pfad (Default ~/.config/quest/quest.sqlite)")
    sub = p.add_subparsers(dest="command")

    # kunde
    pk = sub.add_parser("kunde", help="Kunden verwalten").add_subparsers(dest="sub")
    a = pk.add_parser("add", help="Kunde anlegen")
    a.add_argument("handle"); a.add_argument("name")
    a.add_argument("--adresse"); a.add_argument("--email")
    a.set_defaults(func=cmd_kunde_add)
    pk.add_parser("list", help="alle Kunden").set_defaults(func=cmd_kunde_list)
    a = pk.add_parser("show", help="Kunde + Auftraege"); a.add_argument("ref")
    a.set_defaults(func=cmd_kunde_show)
    a = pk.add_parser("set", help="Kundenfeld aendern")
    a.add_argument("ref"); a.add_argument("feld"); a.add_argument("wert")
    a.set_defaults(func=cmd_kunde_set)

    # auftrag
    pa = sub.add_parser("auftrag", help="Auftraege verwalten").add_subparsers(dest="sub")
    a = pa.add_parser("add", help="Auftrag anlegen")
    a.add_argument("titel"); a.add_argument("--kunde", required=True)
    a.add_argument("--beschreibung", "-b")
    a.set_defaults(func=cmd_auftrag_add)
    a = pa.add_parser("list", help="Auftraege auflisten")
    a.add_argument("--kunde"); a.add_argument("--status")
    a.set_defaults(func=cmd_auftrag_list)
    a = pa.add_parser("show", help="Auftrag mit Positionen"); a.add_argument("id")
    a.set_defaults(func=cmd_auftrag_show)
    a = pa.add_parser("status", help="Status setzen")
    a.add_argument("id")
    a.add_argument("status", choices=("offen", "aktiv", "abgeschlossen", "verrechnet"))
    a.set_defaults(func=cmd_auftrag_status)

    # log / skill / spese  -- Ziel: --auftrag ODER --offerte
    def _ziel_args(parser):
        g = parser.add_mutually_exclusive_group(required=True)
        g.add_argument("--auftrag", help="auf einen Auftrag (Ist-Aufwand)")
        g.add_argument("--offerte", help="auf eine Offerte (Schaetzung)")

    a = sub.add_parser("log", help="Stunden erfassen")
    a.add_argument("menge", help="z.B. 4h oder 1.5")
    _ziel_args(a)
    a.add_argument("--typ", choices=("stunde", "schulung"), default="stunde")
    a.add_argument("--ansatz", help="CHF/h, override (sonst Tarif)")
    a.add_argument("--text"); a.add_argument("--datum")
    a.set_defaults(func=cmd_log)

    a = sub.add_parser("skill", help="verkauften Skill erfassen (Pauschale)")
    a.add_argument("name")
    _ziel_args(a)
    a.add_argument("--menge", default="1"); a.add_argument("--ansatz")
    a.add_argument("--datum")
    a.set_defaults(func=cmd_skill)

    a = sub.add_parser("spese", help="Auslage 1:1 erfassen")
    a.add_argument("betrag", help="z.B. 42.50")
    _ziel_args(a)
    a.add_argument("text"); a.add_argument("--datum")
    a.set_defaults(func=cmd_spese)

    a = sub.add_parser("pos-del", help="offene Position loeschen")
    a.add_argument("id", type=int)
    a.set_defaults(func=cmd_pos_del)

    # rechnung
    pr = sub.add_parser("rechnung", help="Rechnungen").add_subparsers(dest="sub")
    a = pr.add_parser("erstellen", help="Rechnung aus offenen Positionen")
    a.add_argument("--auftrag", required=True)
    a.add_argument("--stellen", action="store_true",
                   help="definitiv erstellen + Nummer vergeben (sonst Vorschau)")
    a.add_argument("--md", action="store_true", help="Markdown ausgeben")
    a.add_argument("--json", action="store_true", help="JSON ausgeben")
    a.set_defaults(func=cmd_rechnung_erstellen)
    pr.add_parser("list", help="alle Rechnungen").set_defaults(func=cmd_rechnung_list)
    a = pr.add_parser("md", help="Rechnung als Markdown"); a.add_argument("nr")
    a.set_defaults(func=cmd_rechnung_md)
    a = pr.add_parser("bezahlt", help="als bezahlt markieren"); a.add_argument("nr")
    a.set_defaults(func=cmd_rechnung_bezahlt)
    a = pr.add_parser("storno", help="stornieren (Nummer bleibt)"); a.add_argument("nr")
    a.set_defaults(func=cmd_rechnung_storno)

    # offerte
    po = sub.add_parser("offerte", help="Offerten").add_subparsers(dest="sub")
    a = po.add_parser("add", help="Offerte (Entwurf) anlegen")
    a.add_argument("titel"); a.add_argument("--kunde", required=True)
    a.add_argument("--einleitung", "-e")
    a.set_defaults(func=cmd_offerte_add)
    a = po.add_parser("list", help="Offerten auflisten")
    a.add_argument("--kunde"); a.add_argument("--status")
    a.set_defaults(func=cmd_offerte_list)
    a = po.add_parser("show", help="Offerte mit Positionen"); a.add_argument("ref")
    a.set_defaults(func=cmd_offerte_show)
    a = po.add_parser("stellen", help="Nummer vergeben + Gueltigkeit setzen")
    a.add_argument("ref"); a.set_defaults(func=cmd_offerte_stellen)
    a = po.add_parser("md", help="Offerte als Markdown"); a.add_argument("ref")
    a.set_defaults(func=cmd_offerte_md)
    a = po.add_parser("annehmen", help="annehmen -> Auftrag anlegen")
    a.add_argument("ref")
    a.add_argument("--leer", action="store_true",
                   help="Auftrag ohne uebernommene Positionen")
    a.set_defaults(func=cmd_offerte_annehmen)
    a = po.add_parser("ablehnen", help="als abgelehnt markieren"); a.add_argument("ref")
    a.set_defaults(func=cmd_offerte_ablehnen)
    a = po.add_parser("pos-del", help="Offert-Position loeschen")
    a.add_argument("id", type=int); a.set_defaults(func=cmd_offerte_pos_del)

    # firma
    pf = sub.add_parser("firma", help="Firmen-/Tarif-Einstellungen").add_subparsers(dest="sub")
    pf.add_parser("show", help="alle Einstellungen").set_defaults(func=cmd_firma_show)
    a = pf.add_parser("set", help="Einstellung setzen")
    a.add_argument("schluessel"); a.add_argument("wert")
    a.set_defaults(func=cmd_firma_set)

    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if getattr(args, "func", None):
            args.func(args)
        else:
            parser.print_help()
    except db.DBFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
