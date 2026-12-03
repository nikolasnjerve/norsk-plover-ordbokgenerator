#!/usr/bin/env python3
"""Sjekker at slagene følger tasterekkefølgen slik Plover-teorien krever.

Regelen (Plover-teorien, «inversion»): to lyder som står ved siden av hverandre i ordet, kan
bytte plass én gang per slag, og bare når det gjør at ordet får plass i færre slag. Flere bytter
i samme slag, en lyd som hopper over flere andre, eller en tast lagt inni en annen akkord
(n = TPH med K midt inni) gjør slaget til en forkortelse som ikke kan gjettes ut fra reglene.

Vipes egne akkorder kn = TKPH, mj = SKPVHR og lk = -BLG regnes som lovlige.

Slik virker sjekken: tastene i hvert slag deles opp i akkorder fra regler.py (forlyd, vokaler,
utlyd og endelser), akkordene finnes igjen i ordet, og det telles hvor mange par som står i
motsatt rekkefølge av ordet.

Brukes av generator.py (kandidater_for og forkortelser) og lag_forstavelser.py, og kan kjøres
alene på en ordbok:
    python tasterekkefolge.py norsk_ordbank.json [-o rapport.txt]
"""
import argparse
import json
import re
import sys
from functools import lru_cache
from itertools import product

import regler as R

V, M, H = R.VENSTRE_TASTER, R.MIDT_TASTER, "FRPBLGTSDZ"
NV, NM = len(V), len(M)
VOK = set("aeiouyæøå")
STJ = NV + M.index("*")
MIDT = frozenset(range(NV, NV + NM))

REN, NABO, STOR, UKJENT = "ren", "nabo", "stor", "ukjent"


def _g():
    import generator
    return generator


def parse(slag):
    """Ett slag skrevet som tekst (Plover-standard, V/N eller W/Z) -> tastesett, eller None."""
    s = slag.replace("V", "W").replace("N", "Z")
    keys, side = set(), 0
    pos_v = pos_m = pos_h = 0
    for c in s:
        if c == "-":
            pos_v, pos_m, side = NV, NM, 1
            continue
        if side == 0:
            j = V.find(c, pos_v)
            if j >= 0:
                keys.add(j)
                pos_v = j + 1
                continue
            side = 1
        j = M.find(c, pos_m) if pos_h == 0 else -1
        if j >= 0:
            keys.add(NV + j)
            pos_m, pos_v = j + 1, NV
            continue
        j = H.find(c, pos_h)
        if j < 0:
            return None
        keys.add(NV + NM + j)
        pos_h, pos_m, pos_v = j + 1, NM, NV
    return frozenset(keys)


_TABELLER = None


def _tabeller():
    global _TABELLER
    if _TABELLER is None:
        G = _g()

        def tabell(t, side, ekstra=()):
            ut = {}
            for bokst, lst in t.items():
                for streng in lst:
                    ut.setdefault(G.taster(streng.replace("*", ""), side), set()).add(bokst)
            for streng, bokst in ekstra:
                ut.setdefault(G.taster(streng, side), set()).add(bokst)
            return {k: sorted(v) for k, v in ut.items()}

        _TABELLER = (
            tabell(R.FORLYD, "V"),
            tabell(R.VOKALER, "M"),
            tabell({**R.UTLYD, **R.UTLYD_ORDSLUTT}, "H",
                   [("G", "ing"), ("GS", "sjon"), ("BGS", "ksjon"), ("R", "er"), ("Z", "en"), ("T", "et"),
                    ("S", "es"), (R.Y_RESERVE, "y"), ("PB", "ing"), ("T", "te"), ("D", "de")]),
        )
    return _TABELLER


def _partisjoner(keys, side):
    return _part(keys, side)


@lru_cache(maxsize=50000)
def _part(keys, side):
    tab = _tabeller()[0 if side == "V" else 2]
    if not keys:
        return ((),)
    lav = min(keys)
    ut = []
    for k, b in tab.items():
        if lav in k and k <= keys:
            for rest in _part(keys - k, side):
                ut.append(((k, tuple(b)),) + rest)
    return tuple(ut[:60])


@lru_cache(maxsize=50000)
def _dekod(keys):
    """Mulige dekodinger av ett slag: hver er en liste med (tastesett, bokstav-alternativer) i stenorekkefølge."""
    keys = keys - {STJ}
    v = frozenset(k for k in keys if k < NV)
    m = frozenset(k for k in keys if NV <= k < NV + NM)
    h = frozenset(k for k in keys if k >= NV + NM)
    mt = _tabeller()[1]
    if m and m not in mt:
        return ()
    mid = (((m, tuple(mt[m])),),) if m else ((),)
    ut = []
    for a, b, c in product(_partisjoner(v, "V"), mid, _partisjoner(h, "H")):
        enh = tuple(sorted(a + b + c, key=lambda e: min(e[0])))
        # brutt akkord: en tast fra en annen konsonantakkord ligger mellom ytterkantene av akkorden
        brutt = any(x is not y and min(x[0]) < k < max(x[0]) for x in enh for y in enh for k in y[0]
                    if not (x[0] | y[0]) & MIDT)
        ut.append((enh, brutt))
    return tuple(ut)


def _finn(ordet, bokst, start, slutt):
    """Hvor bokstavene står (vokaler inni kan være tatt bort, dobbel konsonant teller som én)."""
    ut = []
    for p in range(start, min(slutt, len(ordet))):
        if ordet[p] != bokst[0]:
            continue
        q, ok = p + 1, True
        for c in bokst[1:]:
            while q < len(ordet) and ordet[q] != c and (ordet[q] in VOK or ordet[q] == ordet[q - 1]) and c not in VOK:
                q += 1
            if q < len(ordet) and ordet[q] == c:
                q += 1
            else:
                ok = False
                break
        if ok:
            ut.append((p, q - 1))
    return ut


def _inversjoner(ps):
    return sum(1 for i in range(len(ps)) for j in range(i + 1, len(ps)) if ps[i] > ps[j])


def _hopp(ps):
    return max([sum(1 for j in range(i + 1, len(ps)) if ps[j] < ps[i]) for i in range(len(ps))] + [0])


@lru_cache(maxsize=200000)
def _ett_slag(ordet, keys, start):
    best = None
    for enh, brutt in _dekod(keys):
        valg = []
        for _, alts in enh:
            occ = []
            for b in alts:
                occ += [(p, e) for p, e in _finn(ordet, b, max(0, start - 1), start + 16)]
            valg.append(sorted(set(occ))[:8] or [None])
        for kombo in product(*valg):
            treff = [x for x in kombo if x]
            if len({x[0] for x in treff}) < len(treff):
                continue
            mangler = len(kombo) - len(treff)
            ps = [x[0] for x in treff]
            dekket = {p for x in treff for p in range(x[0], x[1] + 1)}
            hopp = sum(1 for p in range(min(ps, default=0), max(dekket, default=-1) + 1)
                       if p not in dekket and ordet[p] not in VOK and not (p and ordet[p] == ordet[p - 1]))
            inv = _inversjoner(ps)
            span = (max(x[1] for x in treff) - min(ps)) if treff else 0
            deling = sum(1 for p in ps if p < start)
            kost = (mangler, span + 3 * inv + 3 * hopp + 2 * deling + max(0, min(ps, default=start) - start))
            if best is None or kost < best[0]:
                best = (kost, inv, _hopp(ps), max((x[1] for x in treff), default=start - 1), mangler, brutt)
    return best


def analyser(ord_, slag):
    """Per slag: (bytter, største hopp, akkorder som ikke ble funnet i ordet, brutt akkord), eller None."""
    if isinstance(slag, str):
        slag = slag.split("/")
    former = [re.sub(r"[^a-zæøåçéèêüöäóò]", "", ord_.lower())]
    try:
        alle = [f.replace(".", "") for f, _ in _g().skrivemaater(ord_.lower())]
    except Exception:
        alle = []
    for form in alle:  # også uttalestavemåten (tanke = tang.ke = TAPB/KE)
        if form not in former:
            former.append(form)
    beste = None
    for ordet in former:
        res, start, sum_m = [], 0, 0
        for s in slag:
            k = parse(s)
            b = _ett_slag(ordet, k, start) if k is not None else None
            if b is None:
                res.append(None)
                sum_m += 9
                continue
            res.append((b[1], b[2], b[4], b[5]))
            sum_m += b[4]
            start = b[3] + 1
        if beste is None or sum_m < beste[0]:
            beste = (sum_m, res)
    return beste[1]


def _konvensjon(s):
    s = s.lstrip("*")
    return "BLG" in s or s.startswith(("TKPH", "SKPVHR"))


def vurder(ord_, slag):
    """REN (ingen avvik), NABO (ett nabobytte i minst ett slag, ellers rent), STOR eller UKJENT."""
    if isinstance(slag, str):
        slag = slag.split("/")
    try:
        r = analyser(ord_, slag)
    except Exception:
        return UKJENT
    if not r or any(x is None or x[2] for x in r):
        return UKJENT
    for s, x in zip(slag, r):
        if x[0] >= 2 or x[1] >= 2 or (x[3] and not _konvensjon(s)):
            return STOR
    return NABO if any(x[0] for x in r) else REN


def ordne(ord_, kandidater, antall=12):
    """Sorterer kandidater (slagtuple, straff, merknad) fra generatoren etter tasterekkefølgen:
    - slag med stort avvik får +5000 i straff og merknaden «stort avvik fra tasterekkefølgen»
    - et nabobytte er bare lov når det sparer et slag: finnes et like kort slag uten avvik,
      havner byttet bak det.
    Bare de første 'antall' sjekkes; resten beholdes som de er."""
    if not getattr(R, "SJEKK_TASTEREKKEFOLGE", True) or not kandidater:
        return kandidater
    G = _g()
    tekst = lambda s: "/".join(G.slag_tekst(k) for k in s)
    memo = {}  # * endrer ikke rekkefølgen: SK*EUP vurderes som SKEUP

    def v(s):
        nokkel = tuple(k - {STJ} for k in s)
        if nokkel not in memo:
            memo[nokkel] = vurder(ord_, tekst(nokkel))
        return memo[nokkel]
    sjekket = [(s, st, m, v(s)) for s, st, m in kandidater[:antall]]
    if all(x[3] == STOR for x in sjekket):
        # ingen av de første følger regelen: se gjennom resten også (investerings blir ikke EU/TPVHE/...)
        sjekket += [(s, st, m, v(s)) for s, st, m in kandidater[antall:]]
    rest = kandidater[len(sjekket):]
    rene = [len(s) for s, st, m, vv in sjekket if vv == REN and st < 1000]
    korteste_ren = min(rene, default=None)
    ut = []
    for s, st, m, vv in sjekket:
        if vv == STOR:
            st, m = st + 5000, m | {"stort avvik fra tasterekkefølgen"}
        elif (vv == NABO and korteste_ren is not None and len(s) >= korteste_ren and st < 1000
              and "satt sammen av leddene" not in m):  # byttet hører til leddet (arbeids = AR/PVAEUSD)
            st, m = st + 200, m | {"unødvendig bytte i tasterekkefølgen"}
        ut.append((s, st, m))
    ut += list(rest)
    ut.sort(key=lambda x: x[1])
    return tuple(ut)


def main():
    p = argparse.ArgumentParser(description="Finn slag som bryter tasterekkefølgen mer enn Plover-teorien tillater.")
    p.add_argument("ordbok")
    p.add_argument("-o", "--ut", help="rapportfil (standard: <ordbok>_tasterekkefolge.txt)")
    p.add_argument("--uttale", default=None, help="uttalefil (standard: uttale_nb.tsv ved siden av generatoren)")
    a = p.parse_args()
    import os
    G = _g()
    uttale = a.uttale or os.path.join(os.path.dirname(os.path.abspath(__file__)), "uttale_nb.tsv")
    if os.path.exists(uttale):
        G.last_uttale(uttale)
    d = json.load(open(a.ordbok, encoding="utf-8"))
    grupper = {REN: [], NABO: [], STOR: [], UKJENT: []}
    for nr, (slag, ord_) in enumerate(sorted(d.items())):
        if not isinstance(ord_, str) or "{" in ord_:
            continue
        grupper[vurder(ord_, slag)].append((ord_, slag))
        if nr % 20000 == 0:
            print(f"  {nr}/{len(d)}", file=sys.stderr)
    ut = a.ut or os.path.splitext(a.ordbok)[0] + "_tasterekkefolge.txt"
    with open(ut, "w", encoding="utf-8") as f:
        f.write(f"Tasterekkefølgen i {os.path.basename(a.ordbok)}\n")
        f.write(f"Uten avvik: {len(grupper[REN])}\nEtt nabobytte per slag: {len(grupper[NABO])}\n")
        f.write(f"Stort avvik: {len(grupper[STOR])}\nKunne ikke sjekkes: {len(grupper[UKJENT])}\n")
        f.write("\n=== Stort avvik (flere bytter i samme slag, lange hopp eller brutt akkord)\n")
        for o, s in sorted(grupper[STOR], key=lambda x: x[0].lower()):
            f.write(f"{o:34} {s}\n")
    print(f"Uten avvik {len(grupper[REN])}, ett nabobytte {len(grupper[NABO])}, "
          f"stort avvik {len(grupper[STOR])}, kunne ikke sjekkes {len(grupper[UKJENT])}. Rapport: {ut}")


if __name__ == "__main__":
    main()
