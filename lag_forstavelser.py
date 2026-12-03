"""Lager forstavelser for sammensatte ord med binde-s og binde-e, og tar ut de sammensatte ordene
som da kan skrives som forstavelse + ord.

    medlems{^}  = PHED/HREPLS   (medlem PHED/HREPL + -S)    medlems + tall  = medlemstall
    fugle{^}    = TPU/HRE       (etter reglene)             fugle + kasse   = fuglekasse

Et ord blir forstavelse når det står først i minst --min sammensatte ord i ordboka (med binde-s
eller binde-e). For binde-e må ordet + e ikke være et eget ord (barne finnes ikke alene, men
lese gjør det). Slaget for binde-s er ordets slag med -S i siste slag; er det opptatt, brukes
reglenes forslag for ordet + s. Forstavelser som har slag fra før (f.eks. i Vipe), hoppes over.

Deretter tas sammensatte ord ut når forstavelsen + slaget for resten gir nøyaktig samme ord
i Plover (oversatt slik Plover gjør, se fjern_boyninger.oversett).

    python lag_forstavelser.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --uttale uttale_nb.tsv \
        --leddanalyse leddanalyse.txt --fullformer fullformsliste.txt -o norsk_ordbank.json

Kjør fjern_boyninger.py etterpå (på den fulle ordboka) som før.
"""

import argparse
import json
import os
import shutil
from collections import Counter

import fjern_boyninger as FB
import frasekonflikter as FK
import generator as G
import tasterekkefolge as TR
import ortografi as O


def kortest(ordboker):
    kort = {}
    for d in ordboker:
        for slag, ord_ in d.items():
            if ord_.isalpha() and (ord_ not in kort or slag.count("/") < kort[ord_].count("/")):
                kort[ord_] = slag
    return kort


LEDD = {}  # ord -> {(forledd, fuge)} fra leddanalysen i Norsk ordbank


def last_leddanalyse(leddanalyse, fullformer):
    """Leser Norsk ordbanks leddanalyse (forledd + fuge s/e + etterledd per lemma) og knytter den
    til alle bøyningsformene: medlemstallet -> (medlem, s)."""
    per_lemma = {}
    with open(leddanalyse, encoding="latin-1") as f:
        next(f)
        for linje in f:
            p = linje.rstrip("\r\n").split("\t")
            if len(p) >= 14 and p[6] in ("s", "e") and p[4]:
                per_lemma.setdefault(p[13], set()).add((p[4], p[6]))
    with open(fullformer, encoding="latin-1") as f:
        next(f)
        for linje in f:
            p = linje.rstrip("\r\n").split("\t")
            if len(p) >= 3 and p[1] in per_lemma:
                LEDD.setdefault(p[2], set()).update(per_lemma[p[1]])
    return len(LEDD)


def finn_sammensatte(ord_, kort):
    """(forledd, binding, resten) for ord som er ord + s/e + ord, ellers None. Med leddanalysen
    brukes bare delingene den kjenner (asfaltering er ikke asfalt + e + ring)."""
    if not ord_.isalpha() or len(ord_) < 7:
        return None
    if LEDD:
        for a, b in sorted(LEDD.get(ord_, ()), key=lambda x: -len(x[0])):
            rest = ord_[len(a) + 1:]
            if a.islower() and ord_.startswith(a + b) and a in kort and rest in kort and len(rest) >= 3:
                return a, b, rest
        return None
    for i in range(3, len(ord_) - 3):
        a, b, rest = ord_[:i], ord_[i], ord_[i + 1:]
        if not a.islower():
            return None  # navn (Torshavn) får ikke forstavelse
        if a in kort and rest in kort and len(rest) >= 3:
            if b == "s":
                return a, "s", rest
            if b == "e" and a + "e" not in kort:
                return a, "e", rest
    return None


def bret_s(slag):
    deler = slag.split("/")
    s, t = G.tolk_slag(deler[-1]), G.tolk_slag("-S")
    if not s or (s[0] & t[0]):
        return None
    return "/".join(deler[:-1] + [G.slag_tekst(s[0] | t[0])])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordbok", help="den fulle ordboka (med bøyningene)")
    ap.add_argument("--vipe", action="append", default=[])
    ap.add_argument("--uttale", default="uttale_nb.tsv")
    ap.add_argument("--ordliste", default=O.ORDLISTE_NAVN)
    ap.add_argument("--min", type=int, default=5, help="minst så mange sammensatte ord (standard 5)")
    ap.add_argument("--leddanalyse", help="leddanalyse.txt fra Norsk ordbank (anbefalt)")
    ap.add_argument("--fullformer", help="fullformsliste.txt fra Norsk ordbank (trengs med --leddanalyse)")
    ap.add_argument("-o", "--ut")
    a = ap.parse_args()
    G.last_uttale(a.uttale)
    O.last_ordliste(a.ordliste)
    if a.leddanalyse and a.fullformer:
        last_leddanalyse(a.leddanalyse, a.fullformer)
    with open(a.ordbok, encoding="utf-8") as f:
        ordbok = json.load(f)
    andre = {}
    for sti in a.vipe:
        with open(sti, encoding="utf-8") as f:
            andre.update(json.load(f))
    alle = {**ordbok, **andre}
    kort = kortest([ordbok, andre])
    finnes = {o for o in alle.values()}

    # 1. hvilke forledd brukes ofte?
    sammensatt = {}
    teller = Counter()
    for slag, ord_ in ordbok.items():
        s = finn_sammensatte(ord_, kort)
        if s:
            sammensatt[slag] = s
            teller[(s[0], s[1])] += 1

    # 2. forstavelser
    forstavelser = {}  # (forledd, binding) -> slag
    funksjonsord = FB.funksjonsord()
    for (forledd, binding), antall in teller.most_common():
        if antall < a.min:
            continue
        tekst = forledd + binding + "{^}"
        if tekst in finnes or "{" + forledd + binding + "^}" in finnes:
            continue  # finnes fra før (Vipe har mange)
        forslag = []
        if binding == "s":
            b = bret_s(kort[forledd])
            if b:
                forslag.append(b)
        forslag += ["/".join(G.slag_tekst(k) for k in s) for s, st, m in G.kandidater_for(forledd + binding)[1]
                    if st < 1000][:8]
        for slag in forslag:
            if TR.vurder(forledd + binding, slag) == TR.STOR:
                continue  # advents blir ikke AD/VETSN (n hopper over t og s)
            if slag not in alle and not FK.skjuler_ordpar(slag, alle, funksjonsord, O.ORD):
                forstavelser[(forledd, binding)] = slag
                ordbok[slag] = tekst
                alle[slag] = tekst
                break

    # 3. ta ut sammensatte ord som forstavelse + resten skriver riktig
    kandidater = {}
    for slag, (forledd, binding, rest) in sammensatt.items():
        fs = forstavelser.get((forledd, binding))
        if fs and rest in kort and ordbok.get(slag) == forledd + binding + rest:
            kandidater[slag] = fs + "/" + kort[rest]
    oppslag = dict(alle)
    for slag in kandidater:
        del oppslag[slag]
    lengste = max(s.count("/") + 1 for s in oppslag)
    tast = [(t, oppslag[t]) for t in FB.ENDELSESTASTER if t in oppslag]
    for _ in range(4):
        feil = [s for s, nytt in kandidater.items()
                if FB.oversett(nytt.split("/"), oppslag, tast, lengste) != ordbok[s]]
        if not feil:
            break
        for s in feil:
            oppslag[s] = ordbok[s]
            del kandidater[s]
    for slag in kandidater:
        del ordbok[slag]

    base = os.path.splitext(a.ut or a.ordbok)[0]
    with open(base + "_forstavelser.txt", "w", encoding="utf-8") as f:
        f.write(f"{len(forstavelser)} nye forstavelser, {len(kandidater)} sammensatte ord tatt ut.\n\n")
        for (forledd, binding), slag in sorted(forstavelser.items()):
            f.write(f"{forledd + binding + '{^}':30} {slag:25} ({teller[(forledd, binding)]} sammensatte ord)\n")
        f.write("\nTatt ut (skrives nå som forstavelse + ord):\n")
        for slag, nytt in sorted(kandidater.items(), key=lambda x: alle[x[0]]):
            f.write(f"{alle[slag]:35} {slag:35} -> {nytt}\n")
    print(f"{len(forstavelser)} nye forstavelser, {len(kandidater)} sammensatte ord tatt ut. "
          f"Liste: {base}_forstavelser.txt")
    if a.ut:
        if os.path.abspath(a.ut) == os.path.abspath(a.ordbok) and not os.path.exists(a.ordbok + ".bak"):
            shutil.copyfile(a.ordbok, a.ordbok + ".bak")
        with open(a.ut, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(ordbok.items())), f, ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
