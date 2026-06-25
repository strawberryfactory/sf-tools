"""
db.py — SQLite-Datenschicht von quest.

EINE Datei, alles drin: kunde, auftrag, position, rechnung, einstellung.
Default-Pfad ~/.config/quest/quest.sqlite -- BEWUSST ausserhalb des Repos,
damit keine Kundendaten in git landen. Override per $QUEST_DB oder cli --db.
"""

import os
import sqlite3
from pathlib import Path

from . import kern


def db_pfad(override=None):
    if override:
        return Path(override).expanduser()
    if os.environ.get("QUEST_DB"):
        return Path(os.environ["QUEST_DB"]).expanduser()
    return Path.home() / ".config" / "quest" / "quest.sqlite"


SCHEMA = """
CREATE TABLE IF NOT EXISTS kunde (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    handle    TEXT UNIQUE NOT NULL,
    name      TEXT NOT NULL,
    adresse   TEXT,
    email     TEXT,
    notiz     TEXT,
    erstellt  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auftrag (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kunde_id      INTEGER NOT NULL REFERENCES kunde(id),
    titel         TEXT NOT NULL,
    beschreibung  TEXT,
    status        TEXT NOT NULL DEFAULT 'offen',
    erstellt      TEXT NOT NULL,
    abgeschlossen TEXT
);
CREATE TABLE IF NOT EXISTS rechnung (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    nr                 TEXT UNIQUE NOT NULL,
    kunde_id           INTEGER NOT NULL REFERENCES kunde(id),
    auftrag_id         INTEGER NOT NULL REFERENCES auftrag(id),
    datum              TEXT NOT NULL,
    netto              REAL NOT NULL,
    mwst_satz          REAL NOT NULL,
    mwst_betrag        REAL NOT NULL,
    brutto             REAL NOT NULL,
    status             TEXT NOT NULL DEFAULT 'gestellt',
    zahlungsfrist_tage INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS position (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    auftrag_id  INTEGER NOT NULL REFERENCES auftrag(id),
    datum       TEXT NOT NULL,
    typ         TEXT NOT NULL,
    text        TEXT NOT NULL,
    menge       REAL NOT NULL,
    einheit     TEXT NOT NULL,
    ansatz      REAL,
    betrag      REAL NOT NULL,
    rechnung_id INTEGER REFERENCES rechnung(id)
);
CREATE TABLE IF NOT EXISTS offerte (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nr          TEXT UNIQUE,
    kunde_id    INTEGER NOT NULL REFERENCES kunde(id),
    titel       TEXT NOT NULL,
    einleitung  TEXT,
    datum       TEXT NOT NULL,
    gueltig_bis TEXT,
    netto       REAL NOT NULL DEFAULT 0,
    mwst_satz   REAL NOT NULL DEFAULT 0,
    mwst_betrag REAL NOT NULL DEFAULT 0,
    brutto      REAL NOT NULL DEFAULT 0,
    status      TEXT NOT NULL DEFAULT 'entwurf',
    auftrag_id  INTEGER REFERENCES auftrag(id),
    erstellt    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS offerte_position (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    offerte_id INTEGER NOT NULL REFERENCES offerte(id),
    typ        TEXT NOT NULL,
    text       TEXT NOT NULL,
    menge      REAL NOT NULL,
    einheit    TEXT NOT NULL,
    ansatz     REAL,
    betrag     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS einstellung (
    schluessel TEXT PRIMARY KEY,
    wert       TEXT NOT NULL
);
"""

# Default-Einstellungen. firma_* fuellt Samuel einmalig per `quest firma set ...`.
# Hinweis Einzelfirma: die Firmenbezeichnung muss den Familiennamen enthalten
# (Firmenrecht), darum firma_inhaber separat.
DEFAULT_EINSTELLUNGEN = {
    "firma_name": "Strawberry Factory",
    "firma_inhaber": "Samuel Hangartner",
    "firma_adresse": "",
    "firma_plz_ort": "",
    "firma_email": "",
    "firma_iban": "",
    "firma_mwst_nr": "",
    "mwst_satz": "0",          # Einzelfirma, nicht steuerpflichtig. GmbH/>100k: 8.1
    "tarif_stunde": "1000",
    "tarif_schulung": "1000",
    "tarif_skill": "1000",
    "tarif_cli": "0",          # CLIs sind open source, Kunde holt selber
    "zahlungsfrist_tage": "30",
    "offerte_gueltig_tage": "30",
    "rechnung_praefix": "",
    "offerte_praefix": "OF-",
    "waehrung": "CHF",
}


class DBFehler(Exception):
    pass


def verbinden(pfad):
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(pfad)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    _seed_einstellungen(con)
    con.commit()
    return con


def _seed_einstellungen(con):
    vorhanden = {r["schluessel"] for r in con.execute("SELECT schluessel FROM einstellung")}
    for k, v in DEFAULT_EINSTELLUNGEN.items():
        if k not in vorhanden:
            con.execute("INSERT INTO einstellung(schluessel, wert) VALUES (?,?)", (k, v))


# -----------------------------
# Einstellungen
# -----------------------------
def einst_alle(con):
    return {r["schluessel"]: r["wert"] for r in con.execute("SELECT * FROM einstellung")}


def einst_holen(con, schluessel, default=None):
    row = con.execute("SELECT wert FROM einstellung WHERE schluessel=?", (schluessel,)).fetchone()
    return row["wert"] if row else default


def einst_setzen(con, schluessel, wert):
    con.execute(
        "INSERT INTO einstellung(schluessel, wert) VALUES (?,?) "
        "ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert",
        (schluessel, str(wert)),
    )
    con.commit()


def einst_float(con, schluessel, default=0.0):
    try:
        return float(einst_holen(con, schluessel, default))
    except (TypeError, ValueError):
        return default


# -----------------------------
# Kunde
# -----------------------------
def kunde_add(con, handle, name, adresse=None, email=None, notiz=None):
    handle = handle.strip().lower()
    if con.execute("SELECT 1 FROM kunde WHERE handle=?", (handle,)).fetchone():
        raise DBFehler(f"Kunde-Handle '{handle}' gibt es schon.")
    cur = con.execute(
        "INSERT INTO kunde(handle,name,adresse,email,notiz,erstellt) "
        "VALUES (?,?,?,?,?,date('now'))",
        (handle, name, adresse, email, notiz),
    )
    con.commit()
    return cur.lastrowid


def kunde_finden(con, ref):
    """Findet Kunde per Handle (Text) oder id (Zahl)."""
    ref = str(ref).strip()
    if ref.isdigit():
        row = con.execute("SELECT * FROM kunde WHERE id=?", (int(ref),)).fetchone()
    else:
        row = con.execute("SELECT * FROM kunde WHERE handle=?", (ref.lower(),)).fetchone()
    if not row:
        raise DBFehler(f"Kein Kunde '{ref}'. `quest kunde list` zeigt alle.")
    return row


def kunde_list(con):
    return con.execute("SELECT * FROM kunde ORDER BY handle").fetchall()


def kunde_set(con, kunde_id, feld, wert):
    if feld not in ("name", "adresse", "email", "notiz", "handle"):
        raise DBFehler(f"Feld '{feld}' nicht aenderbar.")
    con.execute(f"UPDATE kunde SET {feld}=? WHERE id=?", (wert, kunde_id))
    con.commit()


# -----------------------------
# Auftrag
# -----------------------------
def auftrag_add(con, kunde_id, titel, beschreibung=None):
    cur = con.execute(
        "INSERT INTO auftrag(kunde_id,titel,beschreibung,status,erstellt) "
        "VALUES (?,?,?,'offen',date('now'))",
        (kunde_id, titel, beschreibung),
    )
    con.commit()
    return cur.lastrowid


def auftrag_finden(con, auftrag_id):
    row = con.execute("SELECT * FROM auftrag WHERE id=?", (int(auftrag_id),)).fetchone()
    if not row:
        raise DBFehler(f"Kein Auftrag #{auftrag_id}. `quest auftrag list` zeigt alle.")
    return row


def auftrag_list(con, kunde_id=None, status=None):
    q = ("SELECT a.*, k.handle AS kunde_handle, k.name AS kunde_name "
         "FROM auftrag a JOIN kunde k ON k.id=a.kunde_id")
    bed, args = [], []
    if kunde_id is not None:
        bed.append("a.kunde_id=?"); args.append(kunde_id)
    if status:
        bed.append("a.status=?"); args.append(status)
    if bed:
        q += " WHERE " + " AND ".join(bed)
    q += " ORDER BY a.id"
    return con.execute(q, args).fetchall()


def auftrag_status(con, auftrag_id, status):
    erlaubt = ("offen", "aktiv", "abgeschlossen", "verrechnet")
    if status not in erlaubt:
        raise DBFehler(f"Status muss eins von {erlaubt} sein.")
    abg = "date('now')" if status == "abgeschlossen" else "NULL"
    con.execute(f"UPDATE auftrag SET status=?, abgeschlossen={abg} WHERE id=?",
                (status, auftrag_id))
    con.commit()


# -----------------------------
# Position
# -----------------------------
def position_add(con, auftrag_id, typ, text, menge, einheit, ansatz, betrag, datum=None):
    cur = con.execute(
        "INSERT INTO position(auftrag_id,datum,typ,text,menge,einheit,ansatz,betrag) "
        "VALUES (?, COALESCE(?, date('now')), ?,?,?,?,?,?)",
        (auftrag_id, datum, typ, text, menge, einheit, ansatz, betrag),
    )
    con.commit()
    return cur.lastrowid


def positionen(con, auftrag_id, nur_offen=False):
    q = "SELECT * FROM position WHERE auftrag_id=?"
    if nur_offen:
        q += " AND rechnung_id IS NULL"
    q += " ORDER BY datum, id"
    return con.execute(q, (auftrag_id,)).fetchall()


def position_loeschen(con, position_id):
    row = con.execute("SELECT rechnung_id FROM position WHERE id=?", (position_id,)).fetchone()
    if not row:
        raise DBFehler(f"Keine Position #{position_id}.")
    if row["rechnung_id"] is not None:
        raise DBFehler(f"Position #{position_id} ist schon verrechnet -- nicht loeschbar.")
    con.execute("DELETE FROM position WHERE id=?", (position_id,))
    con.commit()


# -----------------------------
# Rechnung
# -----------------------------
def alle_rechnungsnummern(con):
    return [r["nr"] for r in con.execute("SELECT nr FROM rechnung")]


def rechnung_erstellen(con, auftrag, kunde, positionen_offen, mwst_satz, frist_tage, praefix):
    """Legt eine Rechnung an, vergibt lueckenlose Nummer, markiert Positionen."""
    if not positionen_offen:
        raise DBFehler("Keine offenen Positionen -- nichts zu verrechnen.")
    tot = kern.rechnung_totale([dict(p) for p in positionen_offen], mwst_satz)
    nr = kern.naechste_rechnungsnummer(alle_rechnungsnummern(con), praefix)
    cur = con.execute(
        "INSERT INTO rechnung(nr,kunde_id,auftrag_id,datum,netto,mwst_satz,"
        "mwst_betrag,brutto,status,zahlungsfrist_tage) "
        "VALUES (?,?,?,date('now'),?,?,?,?, 'gestellt', ?)",
        (nr, kunde["id"], auftrag["id"], tot["netto"], tot["mwst_satz"],
         tot["mwst_betrag"], tot["brutto"], frist_tage),
    )
    rid = cur.lastrowid
    ids = [p["id"] for p in positionen_offen]
    con.executemany("UPDATE position SET rechnung_id=? WHERE id=?",
                    [(rid, pid) for pid in ids])
    auftrag_status(con, auftrag["id"], "verrechnet")
    con.commit()
    return con.execute("SELECT * FROM rechnung WHERE id=?", (rid,)).fetchone()


def rechnung_finden(con, nr):
    row = con.execute("SELECT * FROM rechnung WHERE nr=?", (nr,)).fetchone()
    if not row:
        raise DBFehler(f"Keine Rechnung '{nr}'.")
    return row


def rechnung_list(con):
    return con.execute(
        "SELECT r.*, k.handle AS kunde_handle FROM rechnung r "
        "JOIN kunde k ON k.id=r.kunde_id ORDER BY r.nr"
    ).fetchall()


def rechnung_status(con, nr, status):
    if status not in ("gestellt", "bezahlt", "storniert"):
        raise DBFehler("Status muss gestellt, bezahlt oder storniert sein.")
    con.execute("UPDATE rechnung SET status=? WHERE nr=?", (status, nr))
    con.commit()


# -----------------------------
# Offerte
# -----------------------------
def offerte_add(con, kunde_id, titel, einleitung=None):
    cur = con.execute(
        "INSERT INTO offerte(kunde_id,titel,einleitung,datum,status,erstellt) "
        "VALUES (?,?,?, date('now'), 'entwurf', date('now'))",
        (kunde_id, titel, einleitung),
    )
    con.commit()
    return cur.lastrowid


def offerte_finden(con, ref):
    """Findet Offerte per Nummer (Text) oder id (Zahl)."""
    ref = str(ref).strip()
    if ref.isdigit():
        row = con.execute("SELECT * FROM offerte WHERE id=?", (int(ref),)).fetchone()
    else:
        row = con.execute("SELECT * FROM offerte WHERE nr=?", (ref,)).fetchone()
    if not row:
        raise DBFehler(f"Keine Offerte '{ref}'. `quest offerte list` zeigt alle.")
    return row


def offerte_list(con, kunde_id=None, status=None):
    q = ("SELECT o.*, k.handle AS kunde_handle FROM offerte o "
         "JOIN kunde k ON k.id=o.kunde_id")
    bed, args = [], []
    if kunde_id is not None:
        bed.append("o.kunde_id=?"); args.append(kunde_id)
    if status:
        bed.append("o.status=?"); args.append(status)
    if bed:
        q += " WHERE " + " AND ".join(bed)
    q += " ORDER BY o.id"
    return con.execute(q, args).fetchall()


def offerte_pos_add(con, offerte_id, typ, text, menge, einheit, ansatz, betrag):
    cur = con.execute(
        "INSERT INTO offerte_position(offerte_id,typ,text,menge,einheit,ansatz,betrag) "
        "VALUES (?,?,?,?,?,?,?)",
        (offerte_id, typ, text, menge, einheit, ansatz, betrag),
    )
    con.commit()
    return cur.lastrowid


def offerte_positionen(con, offerte_id):
    return con.execute(
        "SELECT * FROM offerte_position WHERE offerte_id=? ORDER BY id",
        (offerte_id,)).fetchall()


def offerte_pos_loeschen(con, position_id):
    row = con.execute("SELECT offerte_id FROM offerte_position WHERE id=?",
                      (position_id,)).fetchone()
    if not row:
        raise DBFehler(f"Keine Offert-Position #{position_id}.")
    con.execute("DELETE FROM offerte_position WHERE id=?", (position_id,))
    con.commit()
    return row["offerte_id"]


def offerte_totale(con, offerte_id, mwst_satz):
    """Rechnet Offert-Totale aus den Positionen und schreibt sie in die Offerte."""
    pos = offerte_positionen(con, offerte_id)
    tot = kern.rechnung_totale([dict(p) for p in pos], mwst_satz)
    con.execute("UPDATE offerte SET netto=?, mwst_satz=?, mwst_betrag=?, brutto=? "
                "WHERE id=?",
                (tot["netto"], tot["mwst_satz"], tot["mwst_betrag"], tot["brutto"],
                 offerte_id))
    con.commit()
    return tot


def alle_offertnummern(con):
    return [r["nr"] for r in
            con.execute("SELECT nr FROM offerte WHERE nr IS NOT NULL")]


def offerte_stellen(con, offerte, praefix, gueltig_tage, mwst_satz):
    """Vergibt Offertnummer, setzt Status 'offen' und Gueltigkeit."""
    if offerte["nr"]:
        raise DBFehler(f"Offerte {offerte['nr']} ist schon gestellt.")
    if not offerte_positionen(con, offerte["id"]):
        raise DBFehler("Offerte hat keine Positionen.")
    nr = kern.naechste_rechnungsnummer(alle_offertnummern(con), praefix)
    import datetime
    heute = datetime.date.today().isoformat()
    gueltig = kern.faelligkeit(heute, gueltig_tage)
    offerte_totale(con, offerte["id"], mwst_satz)
    con.execute("UPDATE offerte SET nr=?, status='offen', datum=?, gueltig_bis=? "
                "WHERE id=?", (nr, heute, gueltig, offerte["id"]))
    con.commit()
    return con.execute("SELECT * FROM offerte WHERE id=?", (offerte["id"],)).fetchone()


def offerte_status(con, offerte_id, status):
    erlaubt = ("entwurf", "offen", "angenommen", "abgelehnt", "abgelaufen")
    if status not in erlaubt:
        raise DBFehler(f"Status muss eins von {erlaubt} sein.")
    con.execute("UPDATE offerte SET status=? WHERE id=?", (status, offerte_id))
    con.commit()


def offerte_annehmen(con, offerte, uebernehmen=True):
    """Offerte annehmen -> Auftrag anlegen, optional Positionen uebernehmen."""
    if offerte["status"] not in ("offen", "entwurf"):
        raise DBFehler(f"Offerte ist '{offerte['status']}', kann nicht angenommen werden.")
    if offerte["auftrag_id"]:
        raise DBFehler(f"Offerte hat schon Auftrag #{offerte['auftrag_id']}.")
    aid = auftrag_add(con, offerte["kunde_id"], offerte["titel"],
                      beschreibung=offerte["einleitung"])
    if uebernehmen:
        for p in offerte_positionen(con, offerte["id"]):
            position_add(con, aid, p["typ"], p["text"], p["menge"],
                         p["einheit"], p["ansatz"], p["betrag"])
    con.execute("UPDATE offerte SET status='angenommen', auftrag_id=? WHERE id=?",
                (aid, offerte["id"]))
    auftrag_status(con, aid, "aktiv")
    con.commit()
    return aid
