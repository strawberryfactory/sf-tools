"""Tests fuer quest. Lauf: cd repos/sf-calc && python3 -m pytest quest/ -q"""

import datetime

from quest import kern, db


# ---- kern ----
def test_rappen_runden():
    assert kern.rappen_runden(10.02) == 10.00
    assert kern.rappen_runden(10.03) == 10.05
    assert kern.rappen_runden(10.07) == 10.05
    assert kern.rappen_runden(10.08) == 10.10


def test_position_betrag():
    assert kern.position_betrag("schulung", 4, 1000) == 4000.0
    assert kern.position_betrag("skill", 2, 1000) == 2000.0
    assert kern.position_betrag("auslage", 42.5, None) == 42.5


def test_totale_ohne_mwst():
    pos = [{"betrag": 4000.0}, {"betrag": 42.5}]
    t = kern.rechnung_totale(pos, 0)
    assert t["netto"] == 4042.5
    assert t["mwst_betrag"] == 0.0
    assert t["brutto"] == 4042.5


def test_totale_mit_mwst():
    t = kern.rechnung_totale([{"betrag": 1000.0}], 8.1)
    assert t["mwst_betrag"] == 81.0
    assert t["brutto"] == 1081.0


def test_rechnungsnummer_lueckenlos():
    assert kern.naechste_rechnungsnummer([], jahr=2026) == "2026-001"
    best = ["2026-001", "2026-002", "2025-009"]
    assert kern.naechste_rechnungsnummer(best, jahr=2026) == "2026-003"
    # stornierte Nummer bleibt vergeben -> Luecke wird NICHT gefuellt
    assert kern.naechste_rechnungsnummer(["2026-001", "2026-003"], jahr=2026) == "2026-004"


def test_faelligkeit():
    assert kern.faelligkeit("2026-06-24", 30) == "2026-07-24"


def test_parse_menge():
    assert kern.parse_menge("4h") == 4.0
    assert kern.parse_menge("1.5") == 1.5
    assert kern.parse_menge("42.50chf") == 42.5
    assert kern.parse_menge("2 Stk") == 2.0


# ---- db / flow ----
def _con(tmp_path):
    return db.verbinden(tmp_path / "t.sqlite")


def test_seed_einstellungen(tmp_path):
    con = _con(tmp_path)
    assert db.einst_holen(con, "mwst_satz") == "0"
    assert db.einst_float(con, "tarif_schulung") == 1000.0


def test_kunde_unique(tmp_path):
    con = _con(tmp_path)
    db.kunde_add(con, "muster", "Muster AG")
    try:
        db.kunde_add(con, "MUSTER", "Doppelt")  # gleicher Handle, andere Schreibweise
        assert False, "haette werfen muessen"
    except db.DBFehler:
        pass


def test_voller_flow(tmp_path):
    con = _con(tmp_path)
    kid = db.kunde_add(con, "muster", "Muster AG", adresse="Musterstadt")
    aid = db.auftrag_add(con, kid, "KI-Skills Vorsorge")
    db.position_add(con, aid, "schulung", "Schulung", 4, "h", 1000, 4000)
    db.position_add(con, aid, "skill", "sf-finanzplan", 1, "Stk", 1000, 1000)
    db.position_add(con, aid, "auslage", "SBB", 1, "CHF", None, 42.5)

    offen = db.positionen(con, aid, nur_offen=True)
    assert len(offen) == 3

    a = db.auftrag_finden(con, aid)
    k = db.kunde_finden(con, "muster")
    r = db.rechnung_erstellen(con, a, k, offen, mwst_satz=0,
                              frist_tage=30, praefix="")
    assert r["nr"] == "2026-001" or r["nr"].endswith("-001")
    assert r["brutto"] == 5042.5

    # alles verrechnet -> keine offenen mehr, Auftrag verrechnet
    assert db.positionen(con, aid, nur_offen=True) == []
    assert db.auftrag_finden(con, aid)["status"] == "verrechnet"

    # verrechnete Position nicht loeschbar
    verr = db.positionen(con, aid)[0]
    try:
        db.position_loeschen(con, verr["id"])
        assert False
    except db.DBFehler:
        pass


def test_zweite_rechnung_zaehlt_hoch(tmp_path):
    con = _con(tmp_path)
    kid = db.kunde_add(con, "x", "X")
    for _ in range(2):
        aid = db.auftrag_add(con, kid, "A")
        db.position_add(con, aid, "stunde", "Arbeit", 1, "h", 1000, 1000)
        a = db.auftrag_finden(con, aid)
        k = db.kunde_finden(con, "x")
        db.rechnung_erstellen(con, a, k, db.positionen(con, aid, nur_offen=True),
                              mwst_satz=0, frist_tage=30, praefix="")
    nummern = sorted(db.alle_rechnungsnummern(con))
    assert nummern[0].endswith("-001")
    assert nummern[1].endswith("-002")


def test_offerte_flow(tmp_path):
    con = _con(tmp_path)
    kid = db.kunde_add(con, "muster", "Muster AG")
    oid = db.offerte_add(con, kid, "KI-Skills Vorsorge")
    db.offerte_pos_add(con, oid, "schulung", "Schulung", 8, "h", 1000, 8000)
    db.offerte_pos_add(con, oid, "skill", "sf-finanzplan", 1, "Stk", 1000, 1000)
    tot = db.offerte_totale(con, oid, 0)
    assert tot["brutto"] == 9000.0

    o = db.offerte_finden(con, oid)
    r = db.offerte_stellen(con, o, praefix="OF-", gueltig_tage=30, mwst_satz=0)
    assert r["nr"].startswith("OF-") and r["nr"].endswith("-001")
    assert r["status"] == "offen"
    assert r["gueltig_bis"]

    # gestellte Offerte: keine Positionen mehr (Geschaeftslogik im cli, hier Status)
    o2 = db.offerte_finden(con, r["nr"])
    aid = db.offerte_annehmen(con, o2, uebernehmen=True)
    a = db.auftrag_finden(con, aid)
    assert a["status"] == "aktiv"
    assert db.offerte_finden(con, oid)["status"] == "angenommen"
    # Positionen wurden in den Auftrag uebernommen
    pos = db.positionen(con, aid)
    assert len(pos) == 2
    assert sum(p["betrag"] for p in pos) == 9000.0

    # daraus direkt Rechnung
    k = db.kunde_finden(con, "muster")
    rech = db.rechnung_erstellen(con, a, k, db.positionen(con, aid, nur_offen=True),
                                 mwst_satz=0, frist_tage=30, praefix="")
    assert rech["brutto"] == 9000.0


def test_offert_und_rechnungsnummern_getrennt(tmp_path):
    con = _con(tmp_path)
    kid = db.kunde_add(con, "x", "X")
    # Offerte 1
    oid = db.offerte_add(con, kid, "A")
    db.offerte_pos_add(con, oid, "skill", "s", 1, "Stk", 1000, 1000)
    db.offerte_stellen(con, db.offerte_finden(con, oid), "OF-", 30, 0)
    # Rechnung 1
    aid = db.auftrag_add(con, kid, "B")
    db.position_add(con, aid, "skill", "s", 1, "Stk", 1000, 1000)
    db.rechnung_erstellen(con, db.auftrag_finden(con, aid), db.kunde_finden(con, "x"),
                          db.positionen(con, aid, nur_offen=True), 0, 30, "")
    # beide tragen -001, weil getrennte Kreise
    assert db.alle_offertnummern(con)[0].endswith("-001")
    assert db.alle_rechnungsnummern(con)[0].endswith("-001")
    assert db.alle_offertnummern(con)[0].startswith("OF-")
