# -*- coding: utf-8 -*-
"""
Setter sammen en ordliste til generatoren fra frekvenslisten og Norsk ordbank.

Bruk:
    python lag_ordliste.py ordlister.xlsx lemma.txt [ordliste.txt] [--fullform fullformsliste.txt] [--utelat engelske_ord.txt]
                           [--frekvens 1gram_nob_abc.srt --min-frekvens 20]

- ordlister.xlsx: regnearket med arket «frekvens …» (ett ord per rad i kolonne A,
  de vanligste først). Leses uten ekstra pakker.
- lemma.txt: lemmalisten fra Norsk ordbank (tabulatordelt, kolonnen GRUNNFORM).

- --utelat engelske_ord.txt (valgfritt, kan gis flere ganger): ord som ikke skal være med,
  ett per linje (linjer som begynner med # hoppes over).
- --frekvens 1gram_nob_abc.srt --min-frekvens 20 (valgfritt): frekvenslisten fra Språkbankens
  «N-gram – bokmål» (1,175 milliarder ord avistekst, CC0). Ord som til sammen, med alle
  bøyningsformer, er brukt færre enn --min-frekvens ganger, tas ikke med. Krever --fullform.
- --fullform fullformsliste.txt (valgfritt): alle bøyningsformer fra Norsk ordbank
  (kolonnene LEMMA_ID, OPPSLAG og NORMERING; bare normerte former tas med).

Rekkefølgen avgjør hvem som vinner konflikter:
  1. ordene i frekvenslisten,
  2. bøyningsformene av ord i frekvenslisten (når minst én annen bøyningsform også
     står i frekvenslisten), i samme rekkefølge som grunnformene,
  3. resten av ordbanken, med hver grunnform fulgt av sine bøyningsformer.
Duplikater
(også med ulik stor/liten forbokstav) fjernes. Resultatet kan sendes rett til
generatoren:

    python generator.py ordliste.txt norsk.json --beskytt vipe_hoved-ordbok.json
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
    """Liste av (lemma_id, grunnform) i filens rekkefølge."""
    ut = []
    with open(sti, encoding="latin-1") as f:
        hode = f.readline().rstrip("\r\n").split("\t")
        kol = hode.index("GRUNNFORM") if "GRUNNFORM" in hode else 2
        kid = hode.index("LEMMA_ID") if "LEMMA_ID" in hode else 1
        for linje in f:
            deler = linje.rstrip("\r\n").split("\t")
            if len(deler) > kol:
                ut.append((deler[kid], deler[kol]))
    return ut


def les_fullformer(sti):
    """{lemma_id: [former]} for normerte former, i filens rekkefølge."""
    ut = {}
    with open(sti, encoding="latin-1") as f:
        hode = f.readline().rstrip("\r\n").split("\t")
        kid, kord = hode.index("LEMMA_ID"), hode.index("OPPSLAG")
        knorm = hode.index("NORMERING") if "NORMERING" in hode else None
        for linje in f:
            deler = linje.rstrip("\r\n").split("\t")
            if len(deler) <= kord:
                continue
            if knorm is not None and len(deler) > knorm and "normert" not in deler[knorm]:
                continue
            ut.setdefault(deler[kid], []).append(deler[kord])
    return ut


def main():
    args = sys.argv[1:]
    fullform_sti = None
    utelat = set()
    while "--utelat" in args:  # kan gis flere ganger
        i = args.index("--utelat")
        with open(args[i + 1], encoding="utf-8") as f:
            utelat |= {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
        del args[i:i + 2]
    if "--fullform" in args:
        i = args.index("--fullform")
        fullform_sti = args[i + 1]
        del args[i:i + 2]
    frekvens_sti, min_frekvens = None, 0
    if "--frekvens" in args:
        i = args.index("--frekvens")
        frekvens_sti = args[i + 1]
        del args[i:i + 2]
    if "--min-frekvens" in args:
        i = args.index("--min-frekvens")
        min_frekvens = int(args[i + 1])
        del args[i:i + 2]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    frekvens = [w.strip() for w in les_frekvensark(args[0]) if w]
    lemma = les_lemma(args[1])
    ut_sti = args[2] if len(args) > 2 else "ordliste.txt"
    former = les_fullformer(fullform_sti) if fullform_sti else {}

    # bruk i avistekst: hele ordet (alle bøyningsformer) må være brukt minst min_frekvens ganger
    sjeldne = set()
    if frekvens_sti and min_frekvens:
        teller = {}
        with open(frekvens_sti, encoding="latin-1") as f:
            for linje in f:
                n, _, w = linje.strip().partition(" ")
                if w and n.isdigit():
                    teller[w.lower()] = teller.get(w.lower(), 0) + int(n)
        lemmaer_for = {}
        for lid, fs in former.items():
            for w in fs:
                lemmaer_for.setdefault(w.lower(), set()).add(lid)
        for lid, g in lemma:
            lemmaer_for.setdefault(g.lower(), set()).add(lid)
        lemma_sum = {lid: sum(teller.get(w.lower(), 0) for w in set(fs) | {g})
                     for lid, g in lemma for fs in [former.get(lid, [])]}
        for w, lids in lemmaer_for.items():
            if max(lemma_sum.get(l, 0) for l in lids) < min_frekvens:
                sjeldne.add(w)

    sett, ut = set(), []

    def legg(w):
        if ORD.fullmatch(w) and w.lower() not in sett and w.lower() not in utelat and w.lower() not in sjeldne:
            sett.add(w.lower())
            ut.append(w)

    # 1. frekvenslisten
    for w in frekvens:
        legg(w)
    # 2. bøyningsformer av ord i frekvenslisten, i frekvensrekkefølge
    rang = {}
    for nr, w in enumerate(frekvens):
        rang.setdefault(w.lower(), nr)
    # En grunnform regnes som vanlig bare når minst én av de andre bøyningsformene også står
    # i frekvenslisten (spørsmål/spørsmålet). Da unngår vi sjeldne ord med samme stavemåte
    # som et vanlig ord (å som elv, med som substantiv).
    def vanlig(lid, g):
        return any(f.lower() in rang and f.lower() != g.lower() for f in former.get(lid, []))
    i_frekvens = sorted(((rang[g.lower()], lid) for lid, g in lemma if g.lower() in rang and vanlig(lid, g)))
    for _, lid in i_frekvens:
        for w in former.get(lid, []):
            legg(w)
    # 3. resten av ordbanken: grunnform, så bøyningsformene
    for lid, g in lemma:
        legg(g)
        for w in former.get(lid, []):
            legg(w)
    with open(ut_sti, "w", encoding="utf-8") as f:
        f.write("\n".join(ut) + "\n")
    antall_frek = sum(1 for w in frekvens if ORD.fullmatch(w))
    tekst = "frekvenslisten først, så Norsk ordbank" + (" med bøyningsformer" if former else "")
    print(f"Skrev {len(ut)} ord til {ut_sti} ({antall_frek} fra {tekst})")
    if sjeldne:
        print(f"  {len(sjeldne)} sjeldne ordformer (brukt færre enn {min_frekvens} ganger) er utelatt")


if __name__ == "__main__":
    main()
