# -*- coding: utf-8 -*-
"""
Setter sammen en ordliste til generatoren fra frekvenslisten og Norsk ordbank.

Bruk:
    python lag_ordliste.py ordlister.xlsx lemma.txt [ordliste.txt]

- ordlister.xlsx: regnearket med arket «frekvens …» (ett ord per rad i kolonne A,
  de vanligste først). Leses uten ekstra pakker.
- lemma.txt: lemmalisten fra Norsk ordbank (tabulatordelt, kolonnen GRUNNFORM).

Ordene fra frekvenslisten kommer først, så resten av ordbanken. Duplikater
(også med ulik stor/liten forbokstav) fjernes. Resultatet kan sendes rett til
generatoren:

    python generator.py ordliste.txt norsk.json --beskytt vipe_main.json
"""
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
ORD = re.compile(r"[A-Za-zÆØÅæøå]+")


def les_frekvensark(sti, navn="frekvens"):
    """Kolonne A fra det første arket som har `navn` i navnet."""
    with zipfile.ZipFile(sti) as z:
        bok = ET.fromstring(z.read("xl/workbook.xml"))
        ark = [a for a in bok.find("m:sheets", NS) if navn in a.get("name", "").lower()]
        if not ark:
            raise SystemExit(f"Fant ikke noe ark med «{navn}» i navnet i {sti}")
        rid = ark[0].get(f"{{{NS['r']}}}id")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        mal = next(r.get("Target") for r in rels if r.get("Id") == rid)
        mal = mal.lstrip("/")
        if not mal.startswith("xl/"):
            mal = "xl/" + mal
        delt = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                delt.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
        ut = []
        for rad in ET.fromstring(z.read(mal)).iter(f"{{{NS['m']}}}row"):
            for c in rad.findall("m:c", NS):
                if not re.fullmatch(r"A\d+", c.get("r", "")):
                    continue
                if c.get("t") == "s":
                    ut.append(delt[int(c.find("m:v", NS).text)])
                elif c.get("t") == "inlineStr":
                    ut.append("".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t")))
                elif c.find("m:v", NS) is not None:
                    ut.append(c.find("m:v", NS).text)
        return ut


def les_lemma(sti):
    ut = []
    with open(sti, encoding="latin-1") as f:
        hode = f.readline().rstrip("\r\n").split("\t")
        kol = hode.index("GRUNNFORM") if "GRUNNFORM" in hode else 2
        for linje in f:
            deler = linje.rstrip("\r\n").split("\t")
            if len(deler) > kol:
                ut.append(deler[kol])
    return ut


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    frekvens = [w.strip() for w in les_frekvensark(sys.argv[1]) if w]
    lemma = les_lemma(sys.argv[2])
    ut_sti = sys.argv[3] if len(sys.argv) > 3 else "ordliste.txt"
    sett, ut = set(), []
    for w in frekvens + lemma:
        if ORD.fullmatch(w) and w.lower() not in sett:
            sett.add(w.lower())
            ut.append(w)
    with open(ut_sti, "w", encoding="utf-8") as f:
        f.write("\n".join(ut) + "\n")
    antall_frek = sum(1 for w in frekvens if ORD.fullmatch(w))
    print(f"Skrev {len(ut)} ord til {ut_sti} ({antall_frek} fra frekvenslisten først, så Norsk ordbank)")


if __name__ == "__main__":
    main()
