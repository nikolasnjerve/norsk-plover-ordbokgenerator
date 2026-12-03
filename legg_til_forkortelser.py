# -*- coding: utf-8 -*-
"""
Legger forkortede slag til i en generert ordbok, for ord med mer enn 4 slag.

Bruk:
    python legg_til_forkortelser.py norsk_ordbank.json ordliste.txt --beskytt vipe_hoved-ordbok.json --uttale uttale_nb.tsv [--erstatt]

- Uten --erstatt beholdes de gamle slagene, og forkortelsene legges til ved siden av.
  Med --erstatt fjernes det gamle slaget for hvert ord som får en forkortelse.
- Ordene behandles i rekkefølgen i ordliste.txt (de vanligste først), så de vanligste
  ordene får velge først når to forkortelser ville blitt like.
- Et forkortet slag brukes bare hvis ingen andre ord bruker det (i ordboken, i de beskyttede
  ordbøkene eller som en annen forkortelse), og bare hvis det sparer minst ett slag.
- Lager også forkortelser.csv med alle forslagene.

Tar rundt et kvarter for hele ordbanken.
"""
import collections
import csv
import json
import sys
from multiprocessing import Pool

import generator as G

ALLE, SF = {}, None


def _init(ordbok_sti, beskytt, uttale):
    global ALLE, SF
    if uttale:
        G.last_uttale(uttale)
    ALLE = json.load(open(ordbok_sti, encoding="utf-8"))
    for sti in beskytt:
        ALLE.update(json.load(open(sti, encoding="utf-8")))
    omvendt = collections.defaultdict(list)
    for k, w in ALLE.items():
        omvendt[w.lower()].append(k)
    SF = lambda o: [s for s in omvendt.get(o.lower(), []) if "/" in s or len(s) > 1][:2]


def _jobb(par):
    slag, ord_ = par
    try:
        f = [(s, n, d, h) for s, n, e, d, h in G.forkortelser(ord_, ALLE, slag_for=SF) if not e]
    except Exception:
        f = []
    return slag, ord_, f[:6]


def main():
    args = sys.argv[1:]
    beskytt, uttale = [], None
    erstatt = "--erstatt" in args
    if erstatt:
        args.remove("--erstatt")
    while "--beskytt" in args:
        i = args.index("--beskytt"); beskytt.append(args[i + 1]); del args[i:i + 2]
    if "--uttale" in args:
        i = args.index("--uttale"); uttale = args[i + 1]; del args[i:i + 2]
    if len(args) < 2:
        print(__doc__); sys.exit(1)
    ordbok_sti, ordliste_sti = args[0], args[1]
    d = json.load(open(ordbok_sti, encoding="utf-8"))
    beskyttet = {}
    for sti in beskytt:
        beskyttet.update(json.load(open(sti, encoding="utf-8")))
    rang = {}
    for nr, w in enumerate(G.les_ordliste(ordliste_sti)):
        rang.setdefault(w, nr)
    lange = sorted(((k, w) for k, w in d.items() if k.count("/") >= 4), key=lambda x: rang.get(x[1], 10 ** 9))
    print(f"{len(lange)} ord med mer enn 4 slag")
    with Pool(initializer=_init, initargs=(ordbok_sti, beskytt, uttale)) as p:
        res = []
        for i, r in enumerate(p.imap(_jobb, lange, chunksize=200)):
            res.append(r)
            if i % 20000 == 0:
                print(f"  {i} av {len(lange)}", flush=True)
    if uttale:
        G.last_uttale(uttale)
    kjente = {w.lower() for w in list(d.values()) + list(beskyttet.values())} | set(G.UTTALE_AUTO)

    def godkjent(slag, ny, hvordan):
        if len(ny.split("/")) >= len(slag.split("/")):
            return False
        if " + -" in hvordan and ") + -" not in hvordan and hvordan.split(" + -")[0] not in kjente:
            return False  # stamme etter reglene må være et ord
        return True

    brukt = set(d) | set(beskyttet)
    forslag = []
    for slag, ord_, f in res:
        for ny, spart, deler, hvordan in f:
            if ny not in brukt and godkjent(slag, ny, hvordan):
                brukt.add(ny)
                forslag.append((ord_, slag, ny, len(slag.split("/")) - len(ny.split("/")), hvordan,
                                " + ".join(deler) if deler and all(deler) else ""))
                break
    d.update({ny: ord_ for ord_, _, ny, _, _, _ in forslag})
    if erstatt:
        for ord_, gammelt, _, _, _, _ in forslag:
            if d.get(gammelt) == ord_:
                del d[gammelt]
    with open(ordbok_sti, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(d.items())), f, ensure_ascii=False, indent=0)
    with open("forkortelser.csv", "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f, delimiter=";")
        wr.writerow(["Ord", "Slag før", "Forkortet slag (lagt til)", "Slag spart", "Hvordan", "Delene er egne ord"])
        wr.writerows(forslag)
    hva = "erstattet med" if erstatt else "la til"
    print(f"{len(forslag)} ord {hva} forkortelser i {ordbok_sti} (se forkortelser.csv)")


if __name__ == "__main__":
    main()
