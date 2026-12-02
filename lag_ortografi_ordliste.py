"""Lager norske_ord.txt: ordlisten Plover bruker for å velge riktig bøyningsform
(ORTHOGRAPHY_WORDLIST i Vipe).

Ordene er alle normerte fullformer i Norsk ordbank (bokmål). Rangen (1 = vanligst) kommer fra
Språkbankens N-gram (1gram_nob_abc.srt). Ord som ikke finnes i N-grammet, kommer sist.

    python lag_ortografi_ordliste.py "C:/.../Norsk ordbank/fullformsliste.txt" 1gram_nob_abc.srt -o norske_ord.txt
"""

import argparse
import re
from collections import Counter

ORD_RE = re.compile(r"[A-Za-zÆØÅæøåÉéÜüÖöÄä]+")


def les_frekvens(sti):
    frek = Counter()
    with open(sti, encoding="latin-1") as f:
        for linje in f:
            deler = linje.split()
            if len(deler) == 2 and deler[0].isdigit():
                frek[deler[1].lower()] += int(deler[0])
    return frek


def les_fullformer(sti):
    ord_ = set()
    with open(sti, encoding="latin-1") as f:
        next(f)
        for linje in f:
            p = linje.rstrip("\r\n").split("\t")
            if len(p) >= 9 and "normert" in p[8] and ORD_RE.fullmatch(p[2]):
                ord_.add(p[2])
    return ord_


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fullformer", help="fullformsliste.txt fra Norsk ordbank")
    ap.add_argument("ngram", help="1gram_nob_abc.srt fra Språkbanken")
    ap.add_argument("-o", "--ut", default="norske_ord.txt")
    a = ap.parse_args()
    frek = les_frekvens(a.ngram)
    ord_ = les_fullformer(a.fullformer)
    sortert = sorted(ord_, key=lambda w: (-frek.get(w.lower(), 0), w))
    with open(a.ut, "w", encoding="utf-8", newline="\n") as f:
        for rang, w in enumerate(sortert, 1):
            f.write(f"{w} {rang}\n")
    print(f"Skrev {len(sortert)} ord til {a.ut}")


if __name__ == "__main__":
    main()
