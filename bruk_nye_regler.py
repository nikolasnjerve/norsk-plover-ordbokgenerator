"""Gir nye slag til ordene i en ferdig ordbok som berøres av nye regler i regler.py.

Brukes når du har endret en regel og vil oppdatere ordboken uten å lage den på nytt fra
ordlistene. Reglene som sjekkes er de som er merket i NYE_MERKNADER under:

  - FORSTAVELSER (for -> TP når for er trykklett: forsoning -> TP/SO/...)
  - ING_INNI («ing» -> konsonant + -G, binde-s på samme slag: TPH-GS, forandring -> TPAN/TKR-G)
  - sj står aldri foran en annen konsonant i forlyden, så sj skrives -RB (hasjrøyker -> HARB/...)

For hvert ord som berøres, velges det korteste ledige slaget blant
  1) reglenes forslag som bruker en ny regel, og
  2) et grunnord som har fått nytt slag + en endelse fra Vipe (forsoningsdag + -en = .../TKAGN),
men bare hvis det ikke gir flere slag enn ordet har nå. Ord som ville skjult et ordpar
(O/TKE = «og det») hoppes over.

    python bruk_nye_regler.py norsk_ordbank.json --vipe vipe_main.json --uttale uttale_nb.tsv -o norsk_ordbank.json

Kjør fjern_boyninger.py etterpå, så bøyningene Plover lager selv tas ut igjen.
"""

import argparse
import json
import os
import shutil

import fjern_boyninger as FB
import frasekonflikter as FK
import generator as G
import ortografi as O

NYE_MERKNADER = {"forstavelse for", "ing skrevet -G"}
ENDELSESTASTER = ("-R", "-G", "-S", "-N")


def slagtekst(slag):
    return "/".join(G.slag_tekst(k) for k in slag)


def regelforslag(ord_, gammelt):
    """Forslag som bruker en ny regel: for -> TP, ing -> -G, og sj -> -RB (hasjrøyker -> HARB/...)."""
    _, kand = G.kandidater_for(ord_.lower())
    ut = []
    for s, st, m in kand:
        if st >= 1000:
            continue
        tekst = slagtekst(s)
        if m & NYE_MERKNADER:
            ut.append(tekst)
        elif "sj" in ord_ and "RB" in tekst and "RB" not in gammelt:
            ut.append(tekst)
    return ut[:15]


def bret_inn(slag, tast):
    """Legger en endelsestast inn i siste slag (TKAG + -N = TKAGN), eller None."""
    deler = slag.split("/")
    s, t = G.tolk_slag(deler[-1]), G.tolk_slag(tast)
    if not s or not t or (s[0] & t[0]):
        return None
    return "/".join(deler[:-1] + [G.slag_tekst(s[0] | t[0])])


def endelsesforslag(ord_, nye, endelser):
    """Grunnord som har fått nytt slag + endelse: [(slag)]."""
    ut = []
    for kutt in range(5, 0, -1):  # lengste endelse først (forsoningsdag + ene, ikke forsoningsdagen + e)
        for grunn in {ord_[:-kutt], ord_[:-kutt] + "e"}:
            if grunn not in nye:
                continue
            for slag, (endelse, vilkar) in endelser.items():
                laget = FB.vilkar_endelse(grunn, endelse) if vilkar else O.add_suffix(grunn, endelse)
                if laget != ord_:
                    continue
                if slag in ENDELSESTASTER:
                    bretta = bret_inn(nye[grunn], slag)
                    if bretta:
                        ut.append(bretta)
                ut.append(nye[grunn] + "/" + slag)
    return ut


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordbok")
    ap.add_argument("--vipe", action="append", default=[])
    ap.add_argument("--uttale", default="uttale_nb.tsv")
    ap.add_argument("--ordliste", default=O.ORDLISTE_NAVN)
    ap.add_argument("-o", "--ut")
    a = ap.parse_args()
    G.last_uttale(a.uttale)
    O.last_ordliste(a.ordliste)
    with open(a.ordbok, encoding="utf-8") as f:
        ordbok = json.load(f)
    andre = {}
    for sti in a.vipe:
        with open(sti, encoding="utf-8") as f:
            andre.update(json.load(f))
    endelser = FB.endelser(andre)
    alle = {**ordbok, **andre}
    funksjonsord = FB.funksjonsord()

    # ett slag per ord (det korteste), ord med bare små bokstaver
    gjeldende = {}
    for slag, ord_ in ordbok.items():
        if ord_.isalpha() and (ord_ not in gjeldende or slag.count("/") < gjeldende[ord_].count("/")):
            gjeldende[ord_] = slag
    berort = [w for w in gjeldende if any(t in w for t in ("ing", "for", "sj"))]
    berort.sort(key=lambda w: (len(w), w))

    nye, endringer = {}, []
    for ord_ in berort:
        gammelt = gjeldende[ord_]
        forslag = endelsesforslag(ord_, nye, endelser) + regelforslag(ord_, gammelt)
        beste = None
        for nr, slag in enumerate(forslag):
            if slag == gammelt or (slag in alle and alle[slag] != ord_):
                continue
            if FK.skjuler_ordpar(slag, alle, funksjonsord):
                continue
            nokkel = (slag.count("/"), nr)
            if beste is None or nokkel < beste[0]:
                beste = (nokkel, slag)
        if beste and beste[1].count("/") <= gammelt.count("/"):
            nytt = beste[1]
            del ordbok[gammelt]
            alle.pop(gammelt, None)
            ordbok[nytt] = ord_
            alle[nytt] = ord_
            nye[ord_] = nytt
            endringer.append((ord_, gammelt, nytt))

    rapport = os.path.splitext(a.ut or a.ordbok)[0] + "_nye_regler.txt"
    with open(rapport, "w", encoding="utf-8") as f:
        f.write(f"{len(endringer)} ord fikk nytt slag etter de nye reglene.\n\n")
        for ord_, gammelt, nytt in sorted(endringer):
            f.write(f"{ord_:30} {gammelt:30} -> {nytt}\n")
    print(f"{len(endringer)} ord fikk nytt slag. Liste: {rapport}")
    if a.ut:
        if os.path.abspath(a.ut) == os.path.abspath(a.ordbok) and not os.path.exists(a.ordbok + ".bak"):
            shutil.copyfile(a.ordbok, a.ordbok + ".bak")
        with open(a.ut, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(ordbok.items())), f, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
