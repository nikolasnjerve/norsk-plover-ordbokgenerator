"""Gir nye slag til ord som skjuler vanlige ordpar.

Vipe har slag som både er et ord og en endelse: T = ta / {^t}, TKE = det / {^de},
STE = sted / {^ste}, A = alle / {^a}. Står et ord i ordboken som «funksjonsord + et slikt
slag» (O/TKE = ode, VAR/TKE = varde), kan du aldri skrive ordparet («og det», «var det»), fordi
Plover alltid velger den lengste oppføringen. Skriptet gir slike ord det første ledige slaget
fra reglene som ikke har samme problem (eller * i siste slag).

    python frasekonflikter.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json -o norsk_ordbank.json

Med --tale (en frekvensliste for talespråk, f.eks. no_50k.txt fra OpenSubtitles) sjekkes også
ordpar i daglig tale, og ikke bare funksjonsord:

- ord 1 er blant de --tale-ord1 vanligste ordene (1000), ord 2 blant de --tale-ord2 vanligste (10000)
- oppslaget er «ord 1 + ord 2» (VEU/KE = vikke skjuler «vi ikke»), eller «ord 1 + begynnelsen av
  ord 2»: TKU/HRES = dulles gjør at «du leste» (TKU + HRES/TE) blir «dulles te»
- ordet i oppslaget er selv ikke blant de --tale-ord2 vanligste; vanlige ord (også, etterpå) beholdes

    python frasekonflikter.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --uttale uttale_nb.tsv \\
        --tale no_50k.txt -o norsk_ordbank.json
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


def les_tale(sti):
    """Rang i en frekvensliste for talespråk («ord antall» per linje, vanligst først)."""
    rang = {}
    with open(sti, encoding="utf-8") as f:
        for i, linje in enumerate(f, 1):
            deler = linje.split()
            if deler:
                rang.setdefault(deler[0].lower(), i)
    return rang


class Tale:
    """Ordpar i daglig tale som et oppslag på flere slag skjuler."""

    def __init__(self, rang, alle, ord1=1000, ord2=10000):
        self.rang, self.alle, self.ord1, self.ord2 = rang, alle, ord1, ord2
        self.prefiks = {}  # slag-begynnelse -> vanligste ord i daglig tale som begynner slik
        for slag, tekst in alle.items():
            r = self.r(tekst)
            if r > ord2:
                continue
            biter = slag.split("/")
            for j in range(1, len(biter)):
                p = "/".join(biter[:j])
                if r < self.prefiks.get(p, ("", 10 ** 9))[1]:
                    self.prefiks[p] = (tekst, r)

    def r(self, tekst):
        return self.rang.get(tekst.lower(), 10 ** 9) if tekst and tekst.isalpha() else 10 ** 9

    def daglig(self, tekst):
        return self.r(tekst) <= self.ord2

    def skjuler(self, slag, ord_=None):
        """(ord 1, ord 2) hvis slaget skjuler et ordpar i daglig tale, ellers None."""
        if ord_ is not None and self.daglig(ord_):
            return None
        biter = slag.split("/")
        beste = None
        for i in range(1, len(biter)):
            forran = self.alle.get("/".join(biter[:i]))
            if not forran or self.r(forran) > self.ord1:
                continue
            rest = "/".join(biter[i:])
            kand = []
            etter = self.alle.get(rest)
            if etter and self.daglig(etter) and (ord_ is None or (forran + etter).lower() != ord_.lower()):
                kand.append((etter, self.r(etter)))
            if rest in self.prefiks:
                kand.append(self.prefiks[rest])
            for etter, r in kand:
                if beste is None or self.r(forran) + r < self.r(beste[0]) + self.r(beste[1]):
                    beste = (forran, etter)
        return beste


def nytt_slag(ord_, gammelt, brukt, alle, funksjonsord, tale=None):
    for slag, _, _ in G.kandidater_for(ord_.lower())[1]:
        tekst = "/".join(G.slag_tekst(k) for k in slag)
        if (tekst != gammelt and tekst not in brukt and not skjuler_ordpar(tekst, alle, funksjonsord)
                and not (tale and tale.skjuler(tekst))):
            return tekst
    # * i siste slag
    deler = gammelt.split("/")
    siste = G.tolk_slag(deler[-1])
    stjerne = G.tolk_slag("*")
    if siste and stjerne:
        tekst = "/".join(deler[:-1] + [G.slag_tekst(siste[0] | stjerne[0])])
        if tekst not in brukt and not (tale and tale.skjuler(tekst)):
            return tekst
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordbok")
    ap.add_argument("--vipe", action="append", default=[])
    ap.add_argument("--funksjonsord", default="uten_endelse.txt", help="uten_endelse.txt fra Vipe")
    ap.add_argument("--uttale", help="uttale_nb.tsv (samme som da ordboken ble laget)")
    ap.add_argument("--tale", help="frekvensliste for talespråk (no_50k.txt fra OpenSubtitles)")
    ap.add_argument("--tale-ord1", type=int, default=1000, help="ord 1 må være blant så mange vanligste")
    ap.add_argument("--tale-ord2", type=int, default=10000, help="ord 2 må være blant så mange vanligste")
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
    tale = Tale(les_tale(a.tale), alle, a.tale_ord1, a.tale_ord2) if a.tale else None
    endringer, uten = [], []
    for slag, ord_ in sorted(ordbok.items()):
        if andre.get(slag, ord_) != ord_:
            continue  # Vipe har sitt eget ord på slaget; det er det Plover bruker
        par = skjuler_ordpar(slag, alle, rang) or (tale and "/" in slag and tale.skjuler(slag, ord_))
        if not par:
            continue
        nytt = nytt_slag(ord_, slag, brukt, alle, rang, tale)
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
