"""Gir nye slag til ordene i en ferdig ordbok som berøres av nye regler i regler.py.

Brukes når du har endret en regel og vil oppdatere ordboken uten å lage den på nytt fra
ordlistene. Reglene som sjekkes er de som er merket i NYE_MERKNADER under:

  - FORSTAVELSER (for -> TP når for er trykklett: forsoning -> TP/SO/...)
  - ING_INNI («ing» -> konsonant + -G, binde-s på samme slag: TPH-GS, forandring -> TPAN/TKR-G)
  - sj står aldri foran en annen konsonant i forlyden, så sj skrives -RB (hasjrøyker -> HARB/...)
  - k som uttales kj (foran i og y), skrives KH: kilde -> KHEUL/TKE (uttalefila skriver kjil.de)

For hvert ord som berøres, velges det korteste ledige slaget blant
  1) reglenes forslag som bruker en ny regel, og
  2) et grunnord som har fått nytt slag + en endelse fra Vipe (forsoningsdag + -en = .../TKAGN),
men bare hvis det ikke gir flere slag enn ordet har nå. Slag som ville skjult et vanlig ordpar
(O/TKE = «og det», TP/PHER = «for mer») hoppes over.

    python bruk_nye_regler.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --uttale uttale_nb.tsv -o norsk_ordbank.json

Kjør fjern_boyninger.py etterpå, så bøyningene Plover lager selv tas ut igjen.
"""

import argparse
import json
import os
import re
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
        elif re.search("k[iy]", ord_) and tekst.count("KH") > gammelt.count("KH"):
            ut.append(tekst)  # k som uttales kj: kilde -> KHEUL/TKE
    return ut[:15]


def omskriv(ord_, slag):
    """Skriver om et eksisterende slag etter de nye reglene, uten å endre resten av slaget (brukes for
    Vipe, der slagene er laget for hånd): ...EUPB(S) -> ...-G(S) for «ing», TPOR -> TP for «for»
    (og TP + vokalslag slås sammen). Returnerer det nye slaget eller None."""
    k = {t: G.tolk_slag(t)[0] for t in ("EU", "-PB", "-G", "-S", "TP", "TPOR")}
    deler = [G.tolk_slag(d) for d in slag.split("/")]
    if not all(d and len(d) == 1 for d in deler):
        return None
    deler = [d[0] for d in deler]
    ing_igjen = ord_.lower().count("ing")
    for_igjen = len(G._forstavelse_posisjoner(ord_.lower(), "for"))
    ut, endret = [], False
    # bakfra: -ing står oftest sist (andregradsligning: lig + ning -> bare ning endres)
    for d in reversed(deler):
        venstre = {x for x in d if x < G.M0}
        midt = {x for x in d if G.M0 <= x < G.H0}
        hoyre = {x for x in d if x >= G.H0}
        if (ing_igjen and venstre and midt == set(k["EU"]) and k["-PB"] <= hoyre
                and hoyre - k["-PB"] <= k["-S"]):
            d = frozenset(venstre | k["-G"] | (hoyre - k["-PB"]))
            ing_igjen -= 1
            endret = True
        elif for_igjen and d == k["TPOR"]:
            d = k["TP"]
            for_igjen -= 1
            endret = True
        ut.insert(0, d)
    # TP + slag som begynner med vokal -> ett slag (TP/AN -> TPAN)
    i = 0
    while i < len(ut) - 1:
        if ut[i] == k["TP"] and ut[i + 1] and min(ut[i + 1]) >= G.M0 and not (ut[i] & ut[i + 1]):
            ut[i:i + 2] = [ut[i] | ut[i + 1]]
            endret = True
        i += 1
    return "/".join(G.slag_tekst(d) for d in ut) if endret else None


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
    ap.add_argument("--omskriv", action="store_true",
                    help="skriv om de gamle slagene (EUPB -> -G, TPOR -> TP) i stedet for å lage nye etter reglene")
    ap.add_argument("--behold-gamle", action="store_true",
                    help="legg det nye slaget til ved siden av det gamle i stedet for å bytte (f.eks. for Vipe)")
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
    berort = [w for w in gjeldende if any(t in w for t in ("ing", "for", "sj", "ki", "ky"))]
    berort.sort(key=lambda w: (len(w), w))

    nye, endringer = {}, []
    for ord_ in berort:
        gammelt = gjeldende[ord_]
        if a.omskriv:
            forslag = [f for f in [omskriv(ord_, gammelt)] if f]
        else:
            forslag = endelsesforslag(ord_, nye, endelser) + regelforslag(ord_, gammelt)
        beste = None
        for nr, slag in enumerate(forslag):
            if slag == gammelt or (slag in alle and alle[slag] != ord_):
                continue
            if FK.skjuler_ordpar(slag, alle, funksjonsord, O.ORD):
                continue
            nokkel = (slag.count("/"), nr)
            if beste is None or nokkel < beste[0]:
                beste = (nokkel, slag)
        if beste and beste[1].count("/") <= gammelt.count("/"):
            nytt = beste[1]
            if not a.behold_gamle:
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
