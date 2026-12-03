"""Gir nye slag til ord som skjuler vanlige ordpar.

Vipe har slag som både er et ord og en endelse: T = ta / {^t}, TKE = det / {^de},
STE = sted / {^ste}, A = alle / {^a}. Står et ord i ordboken som «funksjonsord + et slikt
slag» (O/TKE = ode, VAR/TKE = varde), kan du aldri skrive ordparet («og det», «var det»), fordi
Plover alltid velger den lengste oppføringen. Skriptet gir slike ord det første ledige slaget
fra reglene som ikke har samme problem (eller * i siste slag).

    python frasekonflikter.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json -o norsk_ordbank.json
"""

import argparse
import json
import os
import shutil

import generator as G

ENDELSESLAG = {"T": "ta", "TKE": "det", "STE": "sted", "A": "alle"}


def les_funksjonsord(sti):
    """Funksjonsord og hjelpeverb fra Vipe (uten_endelse.txt): etter dem skriver Vipe alltid
    reserveordet (har + TKE = «har det»), så ordparet er det du mener."""
    with open(sti, encoding="utf-8") as f:
        return {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}


VANLIGE = 2000  # ord blant de 2000 vanligste (rang i norske_ord.txt) regnes som vanlige


def skjuler_ordpar(slag, alle, funksjonsord, rang=None):
    """(ord 1, ord 2) hvis slaget også er et vanlig ordpar, ellers None:
    - funksjonsord + endelsesslag (O/TKE = «og det»), og
    - med rang: funksjonsord (eller «for») + et av de vanligste ordene (TP/PHER = «for mer»)."""
    deler = slag.rsplit("/", 1)
    if len(deler) == 2 and deler[1] in ENDELSESLAG:
        forran = alle.get(deler[0])
        if forran and forran.lower() in funksjonsord:
            return forran, ENDELSESLAG[deler[1]]
    if rang:
        biter = slag.split("/")
        for i in range(1, len(biter)):
            forran, etter = alle.get("/".join(biter[:i])), alle.get("/".join(biter[i:]))
            if (forran and etter and (forran.lower() in funksjonsord or forran.lower() == "for")
                    and etter.isalpha() and rang.get(etter.lower(), 10 ** 9) <= VANLIGE):
                return forran, etter
    return None


def nytt_slag(ord_, gammelt, brukt, alle, funksjonsord):
    for slag, _, _ in G.kandidater_for(ord_.lower())[1]:
        tekst = "/".join(G.slag_tekst(k) for k in slag)
        if tekst != gammelt and tekst not in brukt and not skjuler_ordpar(tekst, alle, funksjonsord):
            return tekst
    # * i siste slag
    deler = gammelt.split("/")
    siste = G.tolk_slag(deler[-1])
    stjerne = G.tolk_slag("*")
    if siste and stjerne:
        tekst = "/".join(deler[:-1] + [G.slag_tekst(siste[0] | stjerne[0])])
        if tekst not in brukt:
            return tekst
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordbok")
    ap.add_argument("--vipe", action="append", default=[])
    ap.add_argument("--funksjonsord", default="uten_endelse.txt", help="uten_endelse.txt fra Vipe")
    ap.add_argument("--uttale", help="uttale_nb.tsv (samme som da ordboken ble laget)")
    ap.add_argument("-o", "--ut")
    a = ap.parse_args()
    if a.uttale:
        G.last_uttale(a.uttale)
    rang = les_funksjonsord(a.funksjonsord)
    with open(a.ordbok, encoding="utf-8") as f:
        ordbok = json.load(f)
    andre = {}
    for sti in a.vipe:
        with open(sti, encoding="utf-8") as f:
            andre.update(json.load(f))
    alle = {**ordbok, **andre}
    brukt = set(alle)
    endringer, uten = [], []
    for slag, ord_ in sorted(ordbok.items()):
        par = skjuler_ordpar(slag, alle, rang)
        if not par:
            continue
        nytt = nytt_slag(ord_, slag, brukt, alle, rang)
        if nytt:
            endringer.append((slag, nytt, ord_, par))
            brukt.add(nytt)
        else:
            uten.append((slag, ord_, par))
    for slag, nytt, ord_, _ in endringer:
        del ordbok[slag]
        ordbok[nytt] = ord_
    rapport = os.path.splitext(a.ut or a.ordbok)[0] + "_frasekonflikter.txt"
    with open(rapport, "w", encoding="utf-8") as f:
        f.write(f"{len(endringer)} ord fikk nytt slag så ordparet kan skrives. {len(uten)} fant ikke noe ledig slag.\n\n")
        for slag, nytt, ord_, (forran, etter) in endringer:
            f.write(f"{ord_:25} {slag:22} -> {nytt:25} («{forran} {etter}»)\n")
        if uten:
            f.write("\nUten ledig slag:\n")
            for slag, ord_, (forran, etter) in uten:
                f.write(f"{ord_:25} {slag:22} («{forran} {etter}»)\n")
    print(f"{len(endringer)} ord fikk nytt slag, {len(uten)} uten ledig slag. Liste: {rapport}")
    if a.ut:
        if os.path.abspath(a.ut) == os.path.abspath(a.ordbok) and not os.path.exists(a.ordbok + ".bak"):
            shutil.copyfile(a.ordbok, a.ordbok + ".bak")
        with open(a.ut, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(ordbok.items())), f, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
