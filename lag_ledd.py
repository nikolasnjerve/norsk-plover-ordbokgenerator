#!/usr/bin/env python3
"""Lager leddeling.tsv fra Norsk ordbanks leddanalyse: hvor hvert sammensatt ord (alle bøyningsformer)
deles mellom forledd og etterledd. Generatoren bruker den til å skrive sammensatte ord ledd for ledd
(bankledelser = bank + ledelser = PVAFRPB/HRED/SER).

    python lag_ledd.py leddanalyse.txt fullformsliste.txt [-o leddeling.tsv]

Hver linje: ord <tab> forledd med fuge (bankledelser -> bank, medlemstallet -> medlems)."""
import argparse


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("leddanalyse")
    p.add_argument("fullformer")
    p.add_argument("-o", "--ut", default="leddeling.tsv")
    a = p.parse_args()
    per_lemma = {}  # lemma_id -> (forledd+fuge, oppslag)
    with open(a.leddanalyse, encoding="latin-1") as f:
        next(f)
        for linje in f:
            d = linje.rstrip("\r\n").split("\t")
            if len(d) < 14 or d[9] != "ok" or not d[4] or not d[7]:
                continue
            forledd, fuge, oppslag = d[4], d[6] if d[6] in ("s", "e") else "", d[2]
            if not forledd.isalpha() or not forledd.islower() or not oppslag.isalpha():
                continue  # forkortelser, navn og bindestrek (AP-ledelse) tas ikke med
            start = (forledd + fuge).lower()
            if oppslag.lower().startswith(start) and len(oppslag) - len(start) >= 3:
                per_lemma[d[13]] = start
    ut = {}
    with open(a.fullformer, encoding="latin-1") as f:
        next(f)
        for linje in f:
            d = linje.rstrip("\r\n").split("\t")
            if len(d) >= 3 and d[1] in per_lemma:
                form = d[2].lower()
                start = per_lemma[d[1]]
                if form.isalpha() and form.startswith(start) and len(form) - len(start) >= 3:
                    ut[form] = start
    with open(a.ut, "w", encoding="utf-8") as f:
        for form in sorted(ut):
            f.write(f"{form}\t{ut[form]}\n")
    print(f"{len(ut)} sammensatte ordformer skrevet til {a.ut}")


if __name__ == "__main__":
    main()
