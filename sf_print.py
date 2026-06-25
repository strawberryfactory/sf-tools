#!/usr/bin/env python3
"""
sf-print — Monospace-Markdown-Drucker im Stil von `glow`. Reine Python, kein
WeasyPrint, kein GTK. Schwarz-weiss, eine Schrift (Iosevka).

Rendert Markdown wie das Terminal-Tool glow: Box-Drawing-Tabellen mit
ausgerichteten Spalten, fette Ueberschriften mit Unterstrich, Listen, Zitate.
Die Spaltenausrichtung kommt aus der Markdown-Tabelle selbst (`---:` = rechts),
darum richtet sich quest-`md` automatisch sauber aus:

  quest rechnung md 2026-001 | sf-print -o rechnung.pdf
  sf-print bericht.md -o bericht.pdf

Font: Iosevka aus ./fonts/ (oder $SF_PRINT_FONT_DIR), sonst DejaVu Mono, sonst
Courier. Iosevka ist SIL-OFL, darf eingebettet werden.
"""

import argparse
import os
import re
import sys
from pathlib import Path

from fpdf import FPDF

BODY_PT = 10.0
LH = 4.6                          # Zeilenhoehe Fliesstext mm
TBL = BODY_PT * 25.4 / 72         # Zeilenhoehe Tabelle = em -> Linien schliessen
BANNER_PT = 7.0
RAND = 12

BANNER = r"""  ___ _                   _
 / __| |_ _ _ __  __ __ _| |__  ___ _ _ _ _ _  _
 \__ \  _| '_/ o` \ V  V / '_ \/ o_) '_| '_| || |
 |___/\__|_| \__,_|\_/\_/|_.__/\___|_| |_|  \_, |
  /  _|__ _ __| |_ ___ _ _ _  _             |__/
  |  _/ o` / _|  _/ o \ '_| || |
  |_| \__,_\__|\__\___/_|  \_, |
                           |__/"""

INLINE = re.compile(r"(\*\*.+?\*\*|__.+?__|\*.+?\*|_.+?_|`.+?`)")


def _frontmatter(text):
    meta = {}
    if text.startswith("---"):
        teile = text.split("---", 2)
        if len(teile) >= 3:
            for z in teile[1].strip().splitlines():
                if ":" in z:
                    k, v = z.split(":", 1)
                    meta[k.strip()] = v.strip()
            return meta, teile[2].strip("\n")
    return meta, text


def _font_dir():
    if os.environ.get("SF_PRINT_FONT_DIR"):
        return Path(os.environ["SF_PRINT_FONT_DIR"]).expanduser()
    return Path(__file__).parent / "fonts"


class SFDrucker(FPDF):
    def __init__(self, meta):
        super().__init__(format="A4", unit="mm")
        self.meta = meta
        self.set_margins(RAND, 14, RAND)
        self.set_auto_page_break(True, margin=16)
        self.set_title(meta.get("titel", "Strawberry Factory"))
        self.mono = self._lade_mono()
        self.set_font(self.mono, "", BODY_PT)
        self.cw = self.get_string_width("0")
        self.cols = int((self.w - 2 * RAND) / self.cw)   # Zeichen pro Zeile

    def _lade_mono(self):
        fd = _font_dir()
        ios = fd / "Iosevka-Regular.ttf"
        if ios.exists():
            for stil, datei in {"": "Iosevka-Regular.ttf", "B": "Iosevka-Bold.ttf",
                                "I": "Iosevka-Italic.ttf",
                                "BI": "Iosevka-BoldItalic.ttf"}.items():
                p = fd / datei
                self.add_font("mono", stil, str(p if p.exists() else ios))
            return "mono"
        dv = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono"
        if Path(f"{dv}.ttf").exists():
            for stil, suf in {"": ".ttf", "B": "-Bold.ttf",
                              "I": "-Oblique.ttf", "BI": "-BoldOblique.ttf"}.items():
                self.add_font("mono", stil, f"{dv}{suf}")
            return "mono"
        return "courier"

    def header(self):
        self.set_text_color(0, 0, 0)
        if self.page_no() == 1:
            self.set_font(self.mono, "B", BANNER_PT)
            for z in BANNER.split("\n"):
                self.cell(0, 2.7, z, new_x="LMARGIN", new_y="NEXT")
            self.ln(1.5)
            self.set_font(self.mono, "", BODY_PT)
            self.cell(0, LH, "\u2500" * self.cols, new_x="LMARGIN", new_y="NEXT")
            self.ln(3)
        else:
            self.set_font(self.mono, "", 7.5)
            self.cell(0, 4, self.meta.get("titel", ""), align="R",
                      new_x="LMARGIN", new_y="NEXT")
            self.ln(3)

    def footer(self):
        self.set_y(-12)
        self.set_font(self.mono, "", 7.5)
        self.set_text_color(0, 0, 0)
        self.cell(0, 4, self.meta.get("footer", ""))
        self.cell(0, 4, str(self.page_no()), align="R")

    # ---- Inline (fett/kursiv/code) ----
    def schreibe_inline(self, text):
        self.set_text_color(0, 0, 0)
        for teil in INLINE.split(text):
            if not teil:
                continue
            if teil.startswith("**") or teil.startswith("__"):
                self.set_font(self.mono, "B", BODY_PT); self.write(LH, teil[2:-2])
            elif teil.startswith(("*", "_")):
                self.set_font(self.mono, "I", BODY_PT); self.write(LH, teil[1:-1])
            elif teil.startswith("`"):
                self.set_font(self.mono, "", BODY_PT); self.write(LH, teil[1:-1])
            else:
                self.set_font(self.mono, "", BODY_PT); self.write(LH, teil)
        self.ln(LH)


# ---------- Markdown -> glow-Stil ----------
def _ist_sep(line):
    s = line.strip().strip("|")
    return bool(s) and all(re.fullmatch(r":?-+:?", c.strip()) for c in s.split("|"))


def _zellen(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _align(sep_cell):
    s = sep_cell.strip()
    if s.startswith(":") and s.endswith(":"):
        return "c"
    if s.endswith(":"):
        return "r"
    return "l"


def _entferne_marker(t):
    fett = t.startswith("**") and t.endswith("**")
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"[*_`]", "", t)
    return t, fett


def _pad(t, w, a):
    if a == "r":
        return t.rjust(w)
    if a == "c":
        return t.center(w)
    return t.ljust(w)


def _tabelle(pdf, kopf, aligns, zeilen):
    spalten = len(kopf)
    daten = [[_entferne_marker(c) for c in r] for r in zeilen]
    kopf_txt = [_entferne_marker(c)[0] for c in kopf]
    breiten = []
    for i in range(spalten):
        w = len(kopf_txt[i])
        for r in daten:
            if i < len(r):
                w = max(w, len(r[i][0]))
        breiten.append(w)

    def rule(l, m, rr):
        return l + m.join("\u2500" * (w + 2) for w in breiten) + rr

    def row(zellen_txt):
        teile = []
        for i in range(spalten):
            t = zellen_txt[i] if i < len(zellen_txt) else ""
            teile.append(" " + _pad(t, breiten[i], aligns[i]) + " ")
        return "\u2502" + "\u2502".join(teile) + "\u2502"

    kopf_leer = all(t == "" for t in kopf_txt)
    pdf.set_font(pdf.mono, "", BODY_PT)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, TBL, rule("\u250c", "\u252c", "\u2510"), new_x="LMARGIN", new_y="NEXT")
    if not kopf_leer:
        pdf.set_font(pdf.mono, "B", BODY_PT)
        pdf.cell(0, TBL, row(kopf_txt), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(pdf.mono, "", BODY_PT)
        pdf.cell(0, TBL, rule("\u251c", "\u253c", "\u2524"), new_x="LMARGIN", new_y="NEXT")
    for r in daten:
        txt = [c[0] for c in r]
        zeilen_fett = any(c[1] for c in r)
        pdf.set_font(pdf.mono, "B" if zeilen_fett else "", BODY_PT)
        pdf.cell(0, TBL, row(txt), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(pdf.mono, "", BODY_PT)
    pdf.cell(0, TBL, rule("\u2514", "\u2534", "\u2518"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def _heading(pdf, line):
    stufe = len(line) - len(line.lstrip("#"))
    text = line.lstrip("#").strip()
    pdf.ln(2)
    pdf.set_font(pdf.mono, "B", BODY_PT)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(0, LH, text, new_x="LMARGIN", new_y="NEXT")
    if stufe <= 2:
        zeichen = "\u2550" if stufe == 1 else "\u2500"
        pdf.set_font(pdf.mono, "", BODY_PT)
        pdf.cell(0, LH * 0.7, zeichen * min(len(text) + 2, pdf.cols),
                 new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)


def rendern(text, output_path):
    meta, body = _frontmatter(text)
    pdf = SFDrucker(meta)
    pdf.add_page()
    lines = body.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        s = line.strip()

        if s.startswith("#"):
            _heading(pdf, s); i += 1; continue

        if "|" in line and i + 1 < len(lines) and _ist_sep(lines[i + 1]):
            kopf = _zellen(line)
            aligns = [_align(c) for c in _zellen(lines[i + 1])]
            i += 2
            zeilen = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                zeilen.append(_zellen(lines[i])); i += 1
            while len(aligns) < len(kopf):
                aligns.append("l")
            _tabelle(pdf, kopf, aligns, zeilen); continue

        if s in ("---", "***", "___"):
            pdf.set_font(pdf.mono, "", BODY_PT)
            pdf.cell(0, LH, "\u2500" * pdf.cols, new_x="LMARGIN", new_y="NEXT")
            i += 1; continue

        if s.startswith(">"):
            pdf.set_font(pdf.mono, "I", BODY_PT)
            pdf.set_text_color(0, 0, 0)
            pdf.write(LH, "\u2502 " + s.lstrip("> ").strip()); pdf.ln(LH)
            i += 1; continue

        if re.match(r"[-*+]\s+", s):
            pdf.schreibe_inline("\u2022 " + s[2:]); i += 1; continue
        m = re.match(r"(\d+)\.\s+(.*)", s)
        if m:
            pdf.schreibe_inline(f"{m.group(1)}. {m.group(2)}"); i += 1; continue

        if not s:
            pdf.ln(LH * 0.5); i += 1; continue

        pdf.schreibe_inline(line); i += 1

    pdf.output(output_path)
    return output_path


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="sf-print",
        description="Monospace-Markdown-Drucker (glow-Stil) -> PDF, reine Python.")
    p.add_argument("input", nargs="?", help="Datei (leer = stdin)")
    p.add_argument("-o", "--output", help="Ziel-PDF (Default: <input>.pdf / out.pdf)")
    args = p.parse_args(argv)

    if args.input:
        text = Path(args.input).read_text(encoding="utf-8")
        out = args.output or str(Path(args.input).with_suffix(".pdf"))
    else:
        text = sys.stdin.read()
        out = args.output or "out.pdf"
        if not text.strip():
            p.error("kein Input (Datei angeben oder Text pipen)")

    rendern(text, out)
    print(f"PDF: {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
