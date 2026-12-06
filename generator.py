# -*- coding: utf-8 -*-
"""
Norsk stenoordbok-generator for Plover.

Bruk:
    python3 generator.py ordliste.txt [norsk.json] [--beskytt vipe_hoved-ordbok.json ...] [--uttale uttale_nb.tsv]
                         [--uten-boyninger vipe_hoved-ordbok.json]

--uten-boyninger: tar ut bøyningsformer som Plover lager selv med Vipes stavingsregler
(sykkel + {^er} = sykler), og lagrer slagene deres i norsk_boyninger.json (se fjern_boyninger.py).
Krever norske_ord.txt i samme mappe som generatoren.

--uttale: uttalefil fra lag_uttale.py (NB Uttale). Da skrives ordene etter uttalen:
stavelsesgrensene følger uttalen, stumme bokstaver fjernes (godt -> got), -eren blir
-ern (sommeren -> SO/PHERN), og lånord som reglene ikke klarer, skrives som de uttales.

--beskytt: en eksisterende ordbok (kan gis flere ganger). Slagene der blir ikke
brukt på nytt, og ord som allerede finnes der hoppes over. Den nye ordboken
inneholder bare de nye ordene, så begge kan ligge i Plover samtidig.

Ordlisten: ett ord per linje, de vanligste først. En linje kan også være
"ord<mellomrom>antall" (f.eks. fra en frekvensliste); da sorteres etter antall.

Lager:
    norsk.json          ordboken som legges inn i Plover
    norsk_rapport.txt   ord som fikk *-variant, brøt tasterekkefølgen eller ikke kunne skrives
"""
import json
import re
import os
import sys
from functools import lru_cache
from itertools import product

import regler as R
import tasterekkefolge as TR

ALLE_TASTER = R.VENSTRE_TASTER + R.MIDT_TASTER + R.HOYRE_TASTER  # 22 taster
V0, M0, H0 = 0, len(R.VENSTRE_TASTER), len(R.VENSTRE_TASTER) + len(R.MIDT_TASTER)
STJERNE = M0 + R.MIDT_TASTER.index("*")

MAKS_KANDIDATER = 40
LAGREDE_FORSLAG = 15  # forslag per ord som huskes i lag_ordbok (sparer minne på store lister)


# ---------------------------------------------------------------- tastesett
def taster(streng, side):
    """'TKPW' + side -> frozenset med tasteindekser."""
    start, rad = {"V": (V0, R.VENSTRE_TASTER), "M": (M0, R.MIDT_TASTER), "H": (H0, R.HOYRE_TASTER)}[side]
    ut, pos = set(), 0
    for bokstav in streng:
        i = rad.index(bokstav, pos)  # tastene må stå i stenorekkefølge
        ut.add(start + i)
        pos = i + 1
    return frozenset(ut)


def taster_med_stjerne(streng, side):
    """Som taster(), men godtar * (f.eks. "*PL" i utlyden)."""
    if "*" in streng:
        return taster(streng.replace("*", ""), side) | {STJERNE}
    return taster(streng, side)


def slag_tekst(keys):
    """frozenset -> Plover-notasjon, f.eks. 'TKOG' eller 'PW-PBLG'."""
    v = "".join(ALLE_TASTER[i] for i in sorted(keys) if i < M0)
    m = "".join(ALLE_TASTER[i] for i in sorted(keys) if M0 <= i < H0)
    h = "".join(ALLE_TASTER[i] for i in sorted(keys) if i >= H0)
    if R.BRUK_NORSKE_TASTENAVN:
        v = v.replace("W", "V")
        h = h.replace("Z", "N")
    if not m and h:
        return v + "-" + h
    return v + m + h


# ---------------------------------------------------------------- konsonanter
def kollaps_dobbel(s):
    if not R.DOBBEL_KONSONANT_SOM_ENKEL:
        return s
    ut = ""
    for c in s:
        if not ut or ut[-1] != c:
            ut += c
    return ut


def koder_klynge(klynge, tabell, side, navn="", _memo={}):
    """Alle måter å skrive en konsonantklynge på.
    Returnerer liste av (tastesett, rekkefølgebrudd, alternativnummer)."""
    nokkel = (klynge, side, navn)
    if nokkel in _memo:
        return _memo[nokkel]
    if klynge == "":
        return [(frozenset(), 0, 0, False, False)]
    resultat = {}

    def gaa(rest, keys, sist_maks, brudd, alt, vik=False, manuell=False):
        if not rest:
            gammel = resultat.get(keys)
            if gammel is None or (brudd, alt, vik, manuell) < gammel:
                resultat[keys] = (brudd, alt, vik, manuell)
            return
        for lengde in range(min(4, len(rest)), 0, -1):
            bit = rest[:lengde]
            if bit not in tabell:
                continue
            # bokstavgrupper i tabellen skrives alltid samlet (hv, fj, skj, ng ...)
            if any(rest[:l] in tabell for l in range(lengde + 1, min(4, len(rest)) + 1)):
                continue
            for alt_nr, streng in enumerate(tabell.get(bit, [])):
                k = taster_med_stjerne(streng, side)
                if k & keys:
                    continue  # samme tast to ganger går ikke
                k_uten = k - {STJERNE} or k  # * teller ikke i tasterekkefølgen
                nytt_brudd = brudd + (1 if min(k_uten) < sist_maks else 0)
                ny_vik = vik or (side == "V" and (bit, streng) in R.VIKEPLIKT)  # gjelder forlyd
                # en vikepliktig skrivemåte regnes ikke som 'alternativ'
                ny_alt = alt + alt_nr - (1 if alt_nr and side == "V" and (bit, tabell[bit][0]) in R.VIKEPLIKT else 0)
                ny_manuell = manuell or bit in R.MANUELL_KONFLIKT
                gaa(rest[lengde:], keys | k, max(sist_maks, max(k_uten)), nytt_brudd, ny_alt, ny_vik, ny_manuell)

    gaa(klynge, frozenset(), -1, 0, 0)
    ut = sorted(((k, b, a, v, m) for k, (b, a, v, m) in resultat.items()), key=lambda x: (x[1], x[2], len(x[0])))
    _memo[nokkel] = ut
    return ut


# ---------------------------------------------------------------- stavelser
LANGE_VOKALER = sorted((v for v in R.VOKALER if len(v) > 1), key=len, reverse=True)


def del_grenser(tekst):
    """'so.mmern' -> ('sommern', {2}): ordet uten punktum og posisjonene der en ny stavelse begynner."""
    grenser, bare = set(), []
    for c in tekst:
        if c == ".":
            grenser.add(len(bare))
        else:
            bare.append(c)
    return "".join(bare), frozenset(grenser)


def med_grenser(bare, grenser):
    return "".join(("." if i in grenser else "") + c for i, c in enumerate(bare))


def segmenter(ord_, grenser=frozenset()):
    """'skjorte' -> ['skj', 'o', 'rt', 'e', ''] : konsonant, vokal, konsonant, ..., konsonant.
    grenser: stavelsesgrenser fra uttalen; en diftong deles aldri over en grense (mu.se.um)."""
    deler, kons, i = [], "", 0
    while i < len(ord_):
        treff = None
        for lv in LANGE_VOKALER:
            if any(i < p < i + len(lv) for p in grenser):
                continue
            if ord_.startswith(lv, i) and lv[0] in R.VOKALBOKSTAVER:
                # 'oj' bare som diftong når j ikke står foran en vokal
                if lv[-1] not in R.VOKALBOKSTAVER and i + len(lv) < len(ord_) and ord_[i + len(lv)] in R.VOKALBOKSTAVER:
                    continue
                treff = lv
                break
        if treff is None and ord_[i] in R.VOKALBOKSTAVER:
            treff = ord_[i]
        if treff:
            deler += [kons, treff]
            kons = ""
            i += len(treff)
        else:
            kons += ord_[i]
            i += 1
    deler.append(kons)
    return deler


def delinger(klynge, kollapset=None):
    """Mulige oppdelinger av konsonanter mellom to vokaler, flest i forlyden først.
    kollapset: klyngen med doble konsonanter allerede slått sammen (brukes når en
    stavelsesgrense går midt i en dobbel konsonant: pot.te -> t i begge stavelser)."""
    k = kollapset if kollapset is not None else kollaps_dobbel(klynge)
    ut = []
    for i in range(len(k) + 1):  # i = antall bokstaver i utlyden
        if any(k.find(g) != -1 and k.find(g) < i < k.find(g) + len(g) for g in R.IKKE_DEL):
            continue
        ut.append((k[:i], k[i:]))
    return ut  # i=0 betyr alt i forlyden (maksimal forlyd)


def vokal_valg(nukleus):
    """Liste av (vokaltaster, ekstra høyretaster, straff)."""
    valg = [(taster(s, "M"), frozenset(), i) for i, s in enumerate(R.VOKALER[nukleus])]
    if nukleus == "y":
        valg.append((frozenset(), taster(R.Y_RESERVE, "H"), 5))
    return valg


UTLYD_SLUTT = {**R.UTLYD, **R.UTLYD_ORDSLUTT}
# straff per brudd på tasterekkefølgen; under 10 (prisen for et ekstra slag), så et bytte
# fortsatt velges når det sparer et slag, men ikke ellers
BRUDD = getattr(R, "BRUDD_STRAFF", 3)


def stavelse_slag(forlyd, nukleus, utlyd, ekstra_utlyd=frozenset(), ordslutt=False, forste=False):
    """Alle slag for én stavelse: liste av (tastesett, straff, merknad).
    ordslutt: stavelsen står sist i ordet (eller sist foran en endelse)."""
    ut = []
    f_alt = koder_klynge(kollaps_dobbel(forlyd), R.FORLYD, "V")
    if ordslutt:
        u_alt = koder_klynge(kollaps_dobbel(utlyd), UTLYD_SLUTT, "H", "slutt")
    else:
        u_alt = koder_klynge(kollaps_dobbel(utlyd), R.UTLYD, "H")
    # «ing» inni ordet: konsonanten foran + -G (+ -S for binde-s), uten vokal (nings -> TPH-GS)
    if (getattr(R, "ING_INNI", False) and nukleus == "i" and forlyd
            and utlyd[:2] == "ng" and utlyd[2:] in ("", "s")):
        hoyre = taster("G", "H") | (taster("S", "H") if utlyd[2:] == "s" else frozenset())
        for fk, fb, fa, fv, fm in f_alt:
            if fk & hoyre or hoyre & ekstra_utlyd:
                continue
            merknad = {"ing skrevet -G"} | ({"løses manuelt"} if fm else set()) | ({"viker"} if fv else set())
            bonus = 8 if (utlyd[2:] and not forste) else 2
            ut.append((fk | hoyre | ekstra_utlyd, BRUDD * fb + 2 * fa - bonus, frozenset(merknad)))
    for (fk, fb, fa, fv, fm), (vk, vh, vs), (uk, ub, ua, uv, um) in product(f_alt, vokal_valg(nukleus), u_alt):
        hoyre = uk | vh
        if (uk & vh) or (hoyre & ekstra_utlyd) or (uk & vk) or (fk & (uk | vk)):
            continue
        straff = BRUDD * (fb + ub) + 2 * (fa + ua) + vs + (2 if vh else 0)
        merknad = set()
        if fb + ub:
            merknad.add("bryter tasterekkefølgen")
        if vh:
            merknad.add("y skrevet med -PBLG")
        elif fa + ua or vs:
            merknad.add("alternativ tastekombinasjon")
        if fm or um:
            merknad.add("løses manuelt")
        if fv or uv:
            merknad.add("viker")
        ut.append((fk | vk | hoyre | ekstra_utlyd, straff, frozenset(merknad)))
    return ut


@lru_cache(maxsize=20000)
def kandidater(ord_):
    """Alle skrivemåter for et ord, sortert etter straff. Returnerer liste av (slagtuple, straff).
    Ordet kan ha stavelsesgrenser fra uttalen som punktum (so.mmern); de styrer stavelsesdelingen."""
    ord_, grenser = del_grenser(ord_)
    alle = {}

    def legg_til(slag, straff, merknad):
        if slag not in alle or straff < alle[slag][0]:
            alle[slag] = (straff, merknad)

    # (stamme, taster bakt inn i siste slag, egne slag til slutt, grunnstraff, merknad)
    varianter = [(ord_, frozenset(), (), 0, frozenset())]
    # (grensene for en stamme er grensene som ligger inni den)
    alle_endelser = [(e, s, True) for e, s in R.ENDELSER.items()] + \
                    [(e, s, False) for e, s in R.ENDELSER_ALTERNATIV.items()]
    for endelse, streng, forstevalg in alle_endelser:
        stamme = ord_[: -len(endelse)]
        if not (ord_.endswith(endelse) and any(c in R.VOKALBOKSTAVER for c in stamme)):
            continue
        if forstevalg and getattr(R, "ING_INNI", False) and endelse == "ing":
            # «ing» bakes ikke inn i slaget foran når det står flere konsonanter foran, eller uttalen
            # deler dem (for.an.dring -> TPAN/TKR-G, ikke TPARGDN)
            hale = len(stamme) - max(i for i, c in enumerate(stamme) if c in R.VOKALBOKSTAVER) - 1
            klynge = kollaps_dobbel(stamme[len(stamme) - hale:]) if hale else ""
            if len(klynge) >= 3 or (len(klynge) == 2 and any(len(stamme) - hale < g < len(stamme) for g in grenser)):
                continue
        tolket = tolk_slag(streng if "/" in streng or not forstevalg else "-" + streng)
        if not tolket or len(tolket) != 1:
            continue
        keys = tolket[0]
        merk = frozenset() if forstevalg else frozenset({"endelse fra Vipe"})
        reserve = 0 if (forstevalg or R.VIPE_SOM_FORSTEVALG) else 600
        if all(k >= H0 for k in keys):  # bare høyre side: kan bakes inn i siste slag
            varianter.insert(0, (stamme, keys, (), reserve, merk))
        varianter.append((stamme, frozenset(), (keys,), 600, merk | {"endelse som eget slag"}))
    # -else uten trykksvak el: stamme + SE/SEN/SER/STPHE/SES (ledelse = HRED/SE)
    for endelse, streng in getattr(R, "ELSE_ENDELSER", {}).items():
        stamme = ord_[: -len(endelse)]
        if ord_.endswith(endelse) and len(stamme) >= 2 and any(c in R.VOKALBOKSTAVER for c in stamme):
            tolket = tolk_slag(streng)
            if tolket and len(tolket) == 1:
                varianter.append((stamme, frozenset(), (tolket[0],), 0, frozenset({"trykksvak el tatt bort"})))
            break

    for stamme, ekstra, tillegg, grunnstraff, endelse_merknad in varianter:
        funnet = []  # (slag, straff, merknad, delestraff) for denne varianten
        stamme_grenser = frozenset(p for p in grenser if p < len(stamme))
        deler = segmenter(stamme, stamme_grenser)
        vokaler = deler[1::2]
        klynger = deler[0::2]
        if not vokaler:
            continue
        # klynger[0] = forlyd i første stavelse, klynger[-1] = utlyd i siste
        # ønsket antall bokstaver i utlyden for hver klynge inni ordet, ut fra uttalens stavelsesgrenser
        mellom, onsket, pos = [], [], 0
        for nr, d in enumerate(deler):
            if nr % 2 == 0 and 0 < nr < len(deler) - 1:
                treff = [p - pos for p in stamme_grenser if pos <= p <= pos + len(d)]
                if treff and 0 < treff[0] < len(d) and d[treff[0] - 1] == d[treff[0]]:
                    # grensen går midt i en dobbel konsonant: én i hver stavelse
                    venstre, hoyre = kollaps_dobbel(d[:treff[0]]), kollaps_dobbel(d[treff[0]:])
                    mellom.append(delinger(d, venstre + hoyre))
                    onsket.append(len(venstre))
                else:
                    mellom.append(delinger(d))
                    onsket.append(len(kollaps_dobbel(d[:treff[0]])) if treff else None)
            pos += len(d)
        # Prøv de 31 oppdelingene som ligger nærmest uttalen (eller maksimal forlyd) først, ikke bare
        # de første i produktet: ellers blir første klynge aldri prøvd delt (in.ve.ste.ring -> EUN/VES,
        # ikke EU/TPVHE).
        rang = [{o: (abs(len(o[0]) - ø) if ø is not None else i) for i, o in enumerate(m)}
                for m, ø in zip(mellom, onsket)]
        alle_oppdelinger = []
        for nr, opp in enumerate(product(*mellom)):
            if nr >= 5000:
                break
            alle_oppdelinger.append((sum(r[o] for r, o in zip(rang, opp)), nr, opp))
        alle_oppdelinger.sort()
        for _, _, oppdeling in alle_oppdelinger[:31]:
            if any(neste and any(neste.startswith(g) and len(neste) > len(g) for g in ("skj", "sj", "kj", "tj"))
                   for _, neste in oppdeling):
                continue
            stavelser = []
            forlyd = klynger[0]
            for i, nuk in enumerate(vokaler):
                if i < len(oppdeling):
                    utlyd, neste = oppdeling[i]
                else:
                    utlyd, neste = klynger[-1], None
                stavelser.append((forlyd, nuk, utlyd))
                forlyd = neste
            # uten uttale: foretrekk maksimal forlyd; med uttale: følg stavelsesgrensene
            delestraff = sum(len(o[0]) if ø is None else (0 if len(o[0]) == ø else 2 + abs(len(o[0]) - ø))
                             for o, ø in zip(oppdeling, onsket))
            per_stavelse = []
            for j, (f, n, u) in enumerate(stavelser):
                siste = j == len(stavelser) - 1
                e = ekstra if siste else frozenset()
                alt = stavelse_slag(f, n, u, e, ordslutt=siste, forste=(j == 0))
                if not alt:
                    break
                per_stavelse.append(sorted(alt, key=lambda x: x[1])[:4])
            else:
                for kombo in product(*per_stavelse):
                    slag = tuple(k for k, _, _ in kombo) + tillegg
                    straff = 10 * len(slag) + sum(s for _, s, _ in kombo) + delestraff + grunnstraff
                    funnet.append((slag, straff, endelse_merknad.union(*(m for _, _, m in kombo)), oppdeling))
        # Bare den beste stavelsesdelingen (lavest straff) er førstevalg; andre delinger kommer etter *.
        if funnet:
            beste_deling = min(funnet, key=lambda x: x[1])[3]
            for slag, straff, merknad, d in funnet:
                if d != beste_deling:
                    legg_til(slag, straff + 1500, merknad | {"annen stavelsesdeling"})
                else:
                    legg_til(slag, straff, merknad)

    # Forstavelser fra Vipe: forstavelsens slag + resten av ordet etter reglene.
    for forstavelse, slagliste in R.FORSTAVELSER_ALTERNATIV.items():
        rest = ord_[len(forstavelse):]
        if not ord_.startswith(forstavelse) or len(rest) < 2 or not any(c in R.VOKALBOKSTAVER for c in rest):
            continue
        rest = med_grenser(rest, frozenset(p - len(forstavelse) for p in grenser if p > len(forstavelse)))
        for alt_nr, tekst in enumerate(slagliste):
            foran = tolk_slag(tekst)
            if not foran:
                continue
            for slag, straff, merknad in [k for k in kandidater(rest) if k[1] < 1000][:3]:
                reserve = 0 if R.VIPE_SOM_FORSTEVALG else 600
                legg_til(tuple(foran) + slag, straff + 10 * len(foran) + alt_nr + reserve,
                         merknad | {"forstavelse fra Vipe"})

    # Forstavelser med eget slag (for -> TP): først i ordet eller først i et ledd (forsoningsforsøk).
    # Begynner resten med vokal, blir TP forlyd i neste slag (forandring -> TPAN/TKR-G).
    for forstavelse, tekst in getattr(R, "FORSTAVELSER", {}).items():
        foran = tolk_slag(tekst)
        if not foran or len(foran) != 1:
            continue
        for p in _forstavelse_posisjoner(ord_, forstavelse):
            slutt = p + len(forstavelse)
            rest = ord_[slutt:]
            rest_kand = [k for k in kandidater(med_grenser(rest, frozenset(q - slutt for q in grenser if q > slutt)))
                         if k[1] < 1000][:3]
            if p == 0:
                fram = [((), 0, frozenset())]
            else:
                fram = [k for k in kandidater(med_grenser(ord_[:p], frozenset(q for q in grenser if q < p)))
                        if k[1] < 1000][:2]
            for fs, fst, fm in fram:
                for slag, straff, merknad in rest_kand:
                    m = fm | merknad | {"forstavelse " + forstavelse}
                    st = fst + straff + 10 - 5
                    legg_til(fs + (foran[0],) + slag, st, m)
                    if rest[0] in R.VOKALBOKSTAVER and all(k >= M0 for k in slag[0]) and not (slag[0] & foran[0]):
                        legg_til(fs + (foran[0] | slag[0],) + slag[1:], st - 11, m)

    # Endelser og forstavelser er første reserve: rett etter førstevalget, foran andre varianter.
    ENDELSE = {"endelse fra Vipe", "endelse som eget slag", "forstavelse fra Vipe"}
    vanlige = [st for st, m in alle.values() if not (m & ENDELSE)]
    if vanlige and not R.VIPE_SOM_FORSTEVALG:
        beste = min(vanlige)
        for slag, (straff, merknad) in list(alle.items()):
            if merknad & ENDELSE and straff >= beste:
                alle[slag] = (beste + 0.5 + straff / 10000, merknad)

    # Konfliktvarianter: 1) * i siste stavelse, 2) ekstra slag for dobbel konsonant
    dobbel = [ord_[i] for i in range(1, len(ord_)) if ord_[i] == ord_[i - 1] and ord_[i] not in R.VOKALBOKSTAVER]
    ekstra_slag = None
    if dobbel and dobbel[-1] in R.UTLYD:
        ekstra_slag = taster(R.UTLYD[dobbel[-1]][0], "H")
    for slag, (straff, merknad) in list(alle.items()):
        if STJERNE not in slag[-1]:
            legg_til(slag[:-1] + (slag[-1] | {STJERNE},), straff + 1000, merknad | {"*"})
        if ekstra_slag:
            legg_til(slag + (ekstra_slag,), straff + 2000, merknad | {"*"})
    return tuple(sorted(((s, st, m) for s, (st, m) in alle.items()), key=lambda x: x[1])[:MAKS_KANDIDATER])


def hindringer(ord_):
    """Konsonantgruppene som gjør at reglene ikke kan skrive ordet: liste av (plassering, gruppe)."""
    deler = segmenter(ord_)
    klynger = deler[0::2]
    ok_f = lambda k: bool(koder_klynge(kollaps_dobbel(k), R.FORLYD, "V"))
    ok_u = lambda k: bool(koder_klynge(kollaps_dobbel(k), R.UTLYD, "H"))
    ok_slutt = lambda k: bool(koder_klynge(kollaps_dobbel(k), UTLYD_SLUTT, "H", "slutt"))
    ut = []
    if not ok_f(klynger[0]):
        ut.append(("først", klynger[0]))
    if len(klynger) > 1 and not ok_slutt(klynger[-1]):
        ut.append(("sist", klynger[-1]))
    for k in klynger[1:-1]:
        if not any(ok_u(u) and ok_f(f) for u, f in delinger(k)):
            ut.append(("inni", k))
    return ut


def manuell_kombinasjon(ord_):
    """Første kombinasjon fra MANUELLE_KOMBINASJONER som stopper ordet, eller None."""
    for _, gruppe in hindringer(ord_):
        for komb in R.MANUELLE_KOMBINASJONER:
            if komb in gruppe:
                return komb
    return None


# ---------------------------------------------------------------- hovedprogram
def les_ordliste(sti):
    try:
        linjer = open(sti, encoding="utf-8").read().splitlines()
    except UnicodeDecodeError:  # eldre ordlister er ofte i Latin-1
        linjer = open(sti, encoding="latin-1").read().splitlines()
    ord_ = []
    for nr, linje in enumerate(linjer):
        deler = linje.strip().split()
        if not deler:
            continue
        antall = float(deler[1]) if len(deler) > 1 and deler[1].replace(".", "").isdigit() else -nr
        ord_.append((deler[0], antall))
    ord_.sort(key=lambda x: -x[1])
    sett, ut = set(), []
    for o, _ in ord_:
        if o not in sett:
            sett.add(o)
            ut.append(o)
    return ut


def lag_ordbok(ordliste, eksisterende=None, fremdrift=None):
    """Lager ordbok fra en ordliste. Oppføringer i 'eksisterende' beholdes og går foran."""
    ordbok, rapport = {}, {"stjerne": [], "rekkefolge": [], "ingen_plass": [], "kan_ikke_skrives": [],
                           "manuell": [], "manuelt_skrives": []}
    manuelle_slag = set()  # slag som tilhører et ord med en manuell regel (f.eks. lm)
    ordliste = list(dict.fromkeys(ordliste))  # fjern duplikater, behold rekkefølgen
    if eksisterende:
        ordbok.update(eksisterende)
        kjente = {o.lower() for o in eksisterende.values()}
        ordliste = [o for o in ordliste if o.lower() not in kjente]
    alle_kand = {}
    forstevalg = {}  # slag -> ord som har dette som førstevalg (uten vikeplikt)
    for nr, ord_ in enumerate(ordliste):
        if fremdrift and nr % 500 == 0:
            fremdrift(nr, len(ordliste))
        lav = ord_.lower()
        if all(c in "abcdefghijklmnopqrstuvwxyzæøå" for c in lav):
            # lagres som tekst og bare de første forslagene, for å spare minne på store lister
            _, kand = kandidater_for(lav)
            alle_kand[ord_] = tuple(("/".join(slag_tekst(s) for s in slag), merknad)
                                    for slag, _, merknad in kand[:LAGREDE_FORSLAG])
            for tekst, merknad in alle_kand[ord_][:1]:
                if "viker" not in merknad:
                    forstevalg.setdefault(tekst, ord_)
    for ord_, slag in R.FASTE_SLAG.items():
        ordbok[normaliser_slag(slag) or slag] = ord_  # godtar V/N og bindestreker
    for ord_ in ordliste:
        if ord_ in R.FASTE_SLAG:
            continue
        if ord_ not in alle_kand:
            rapport["kan_ikke_skrives"].append((ord_, "tegn utenfor a-å"))
            continue
        kand = alle_kand[ord_]
        if not kand:
            lav = del_grenser(skrivemaater(ord_.lower())[0][0])[0]
            komb = manuell_kombinasjon(lav)
            if komb:
                rapport["manuelt_skrives"].append((ord_, komb))
            else:
                grupper = ", ".join(f"{g} ({p})" for p, g in hindringer(lav)) or "ukjent"
                rapport["kan_ikke_skrives"].append((ord_, f"ingen regel for {grupper}"))
            continue
        beste = kand[0][0]
        if beste in ordbok and ordbok[beste] != ord_ and ("løses manuelt" in kand[0][1] or beste in manuelle_slag):
            rapport["manuell"].append((ord_, beste, ordbok[beste]))
            continue
        for tekst, merknad in kand:
            if tekst in ordbok:
                continue
            if "viker" in merknad and forstevalg.get(tekst, ord_) != ord_:
                continue
            ordbok[tekst] = ord_
            if "løses manuelt" in merknad:
                manuelle_slag.add(tekst)
            if tekst != beste:
                rapport["stjerne"].append((ord_, tekst, beste, ordbok.get(beste) or forstevalg.get(beste, "")))
            andre = sorted(m for m in merknad if m not in ("*", "viker", "løses manuelt"))
            if andre:
                rapport["rekkefolge"].append((ord_, tekst, ", ".join(andre)))
            break
        else:
            rapport["ingen_plass"].append((ord_, beste))
    return ordbok, rapport


# ---------------------------------------------------------------- uttale fra NB Uttale
UTTALE_AUTO = {}  # ord -> (skrivemåte etter uttale med stavelsesgrenser, lånordstavemåte)
TRYKK_AUTO = {}   # ord -> trykk per stavelse i skrivemåten ("001100"), når uttalefilen har det


def last_uttale(sti):
    """Leser uttalefilen fra lag_uttale.py (ord, skrivemåte etter uttale, lånordstavemåte)."""
    with open(sti, encoding="utf-8") as f:
        for linje in f:
            deler = linje.rstrip("\n").split("\t")
            if len(deler) >= 2:
                UTTALE_AUTO[deler[0]] = (deler[1], deler[2] if len(deler) > 2 else "")
                if len(deler) > 3 and deler[3]:
                    TRYKK_AUTO[deler[0]] = deler[3]
    # leddeling.tsv (fra lag_ledd.py) ved siden av uttalefilen eller generatoren lastes samtidig
    for mappe in (os.path.dirname(os.path.abspath(sti)), os.path.dirname(os.path.abspath(__file__))):
        ledd_sti = os.path.join(mappe, "leddeling.tsv")
        if os.path.exists(ledd_sti):
            last_leddeling(ledd_sti)
            break
    return len(UTTALE_AUTO)


LEDDELING = {}  # sammensatt ordform -> forledd med fuge, fra Norsk ordbanks leddanalyse (lag_ledd.py)


def last_leddeling(sti):
    with open(sti, encoding="utf-8") as f:
        for linje in f:
            deler = linje.rstrip("\n").split("\t")
            if len(deler) == 2:
                LEDDELING[deler[0]] = deler[1]
    sammensatt_deling.cache_clear()
    return len(LEDDELING)


def utenlandsk_vokalpar(form):
    """True hvis to vokaler står i samme stavelse uten å være en norsk diftong (jour.na.list)."""
    bare, grenser = del_grenser(form)
    for i in range(len(bare) - 1):
        a, b = bare[i], bare[i + 1]
        if a in R.VOKALBOKSTAVER and b in R.VOKALBOKSTAVER and (i + 1) not in grenser \
                and a + b not in R.VOKALER and a != b:
            return True
    return False


def _uttaleform(lav):
    if lav in R.UTTALE:
        return R.UTTALE[lav]
    if lav in UTTALE_AUTO:
        return UTTALE_AUTO[lav][0]
    return None


@lru_cache(maxsize=100000)
def sammensatt_form(lav, dybde=0):
    """Uttaleform for et sammensatt ord som ikke står i uttalefilen, satt sammen av leddenes uttale,
    så stavelsesgrensen går mellom leddene: bankledelser -> bank.le.del.ser (ikke ban.kle...).
    Lengste forledd først; forleddet kan ha binde-s eller binde-e (arbeids-, barne-)."""
    if dybde > 2:
        return None
    for p in range(len(lav) - 3, 2, -1):
        venstre, hoyre = lav[:p], lav[p:]
        vf = _uttaleform(venstre)
        if vf is None and venstre[-1] in "se" and len(venstre) > 3:
            grunn = _uttaleform(venstre[:-1])
            if grunn is not None:
                vf = grunn + venstre[-1]
        if vf is None:
            continue
        hf = _uttaleform(hoyre) or sammensatt_form(hoyre, dybde + 1)
        if hf:
            return vf + "." + hf
    return None


def skrivemaater(lav):
    """Hvordan et ord skal skrives, i prioritert rekkefølge: (skrivemåte, merknad).
    Egen uttaleliste (UTTALE) går foran NB Uttale; lånordstavemåten er reserve.
    Sammensatte ord uten uttale får leddenes uttale (bank.le.del.ser)."""
    if lav in R.UTTALE:
        return [(R.UTTALE[lav], frozenset())]
    if lav in UTTALE_AUTO:
        form, laan = UTTALE_AUTO[lav]
        ut = [(form, frozenset())]
        if laan and laan != form:
            ut.append((laan, frozenset({"skrevet etter uttale (lånord)"})))
            if utenlandsk_vokalpar(form):
                ut.reverse()  # journalist: ou er ingen norsk diftong -> skriv etter uttale
        return ut
    if UTTALE_AUTO and getattr(R, "SAMMENSATT_UTTALE", True):
        form = sammensatt_form(lav)
        if form:
            return [(form, frozenset()), (lav, frozenset())]
    return [(lav, frozenset())]


def _forstavelse_ok(komp, fs):
    """Kan fs (for) skrives med eget slag først i komp? Ja når resten har en vokal. Ord der det gir
    en konflikt med et ordpar (former = TP/PHER = «for mer»), sorteres bort der slagene velges
    (frasekonflikter.skjuler_ordpar)."""
    rest = komp[len(fs):]
    return len(rest) >= 2 and any(c in R.VOKALBOKSTAVER for c in rest)


def _forstavelse_posisjoner(lav, fs):
    """Hvor forstavelsen står først i ordet eller først i et ledd (etter et kjent ord, evt. + s/e)."""
    ut = []
    for p in range(0, len(lav) - len(fs) - 1):
        if not lav.startswith(fs, p):
            continue
        if p:
            foran = lav[:p]
            if len(foran) < 3 or not (_er_kjent_ord(foran) or (foran[-1] in "se" and _er_kjent_ord(foran[:-1]))):
                continue
        if _forstavelse_ok(lav[p:], fs):
            ut.append(p)
    return ut


def _trykklett_forstavelse(lav, forstavelse):
    """Sier uttalen at ordet begynner med forstavelsen som egen, trykklett stavelse (for.so.ning, 010)?
    Ord uten uttale (forsoningsdagen) avgjøres av det lengste ordet i starten som har uttale."""
    def sjekk(w):
        u, t = UTTALE_AUTO.get(w), TRYKK_AUTO.get(w)
        return bool(u and t and u[0].startswith(forstavelse + ".") and t[:1] == "0")
    if lav in UTTALE_AUTO:
        return sjekk(lav)
    for n in range(len(lav) - 1, len(forstavelse) + 2, -1):
        if lav[:n] in UTTALE_AUTO:
            return sjekk(lav[:n])
    return False


def _vanlige_kandidater(lav):
    for form, merknad in skrivemaater(lav):
        kand = kandidater(form)
        if kand:
            return form, tuple((s, st, m | merknad) for s, st, m in kand)
    return skrivemaater(lav)[0][0], ()


# Ledd-slag: egne slag for ord som også skal brukes inni sammensatte ord (sykkel -> motorsykkel).
# Lagres i ledd_slag.json ved siden av generatoren; appen legger til nye når du ber om det.
LEDD_SLAG = {}
KJENTE_ORD = set()  # ekstra kjente ord (f.eks. ordene i ordbøkene appen har lastet)
ORD_SLAG = {}       # ord -> slag fra ordbøkene, brukes for delen foran et ledd (motor-, barne-)
LEDD_STI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledd_slag.json")


def last_ledd(sti=LEDD_STI):
    if os.path.exists(sti):
        with open(sti, encoding="utf-8") as f:
            LEDD_SLAG.update(json.load(f))
    return len(LEDD_SLAG)


def lagre_ledd(sti=LEDD_STI):
    with open(sti, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(LEDD_SLAG.items())), f, ensure_ascii=False, indent=1)


def _er_kjent_ord(ord_):
    return (ord_ in UTTALE_AUTO or ord_ in R.UTTALE or ord_ in R.FASTE_SLAG
            or ord_ in LEDD_SLAG or ord_ in KJENTE_ORD)


def _ledd():
    """Alle ord med faste slag som kan brukes som ledd (minst 5 bokstaver)."""
    ut = {f: t for f, t in R.FASTE_SLAG.items() if len(f) >= 5}
    ut.update({f: t for f, t in LEDD_SLAG.items() if len(f) >= 3})
    return ut


def _forledd(forran):
    """Slag for delen foran et ledd (motor i motorsykkel), eller None hvis den ikke er et ord.
    En binde-s eller binde-e etter et kjent ord er lov (sikkerhets-, barne-)."""
    if not forran:
        return [()]
    if not (_er_kjent_ord(forran) or (forran[-1] in "se" and _er_kjent_ord(forran[:-1]))):
        return None
    ut = []
    if forran in ORD_SLAG:  # slik ordet står i ordbøkene dine
        t = tolk_slag(ORD_SLAG[forran])
        if t:
            ut.append(tuple(t))
    if forran[-1] == "s" and _er_kjent_ord(forran[:-1]):
        kand = _vanlige_kandidater(forran[:-1])[1]
        if kand:
            st = kand[0][0]
            s_tast = frozenset(tolk_slag("-S")[0])
            if not (st[-1] & s_tast):
                ut.append(st[:-1] + (st[-1] | s_tast,))
    kand = _vanlige_kandidater(forran)[1]
    ut += [k[0] for k in kand if k[1] < 1000][:2]
    return ut or None


def faste_ledd(lav, bare=None):
    """Kandidater for ord som inneholder et ord med fast slag, først, inni eller sist:
    delen foran (hvis noen) + det faste slaget + resten etter reglene.
    aluminiumsboks -> AL/PHEUN/SKVRUPLS/PVOBGS, aluminiumen -> AL/PHEUN/SKVRUPLN,
    motorsykkel -> motor + slaget for sykkel (når sykkel har et ledd-slag).
    bare: bruk bare dette leddet."""
    ut = []
    ledd = _ledd()
    if bare is not None:
        ledd = {bare: ledd[bare]} if bare in ledd else {}
    for fast, tekst in ledd.items():
        pos = lav.find(fast)
        if pos < 0 or lav == fast:
            continue
        foran_ledd = _forledd(lav[:pos])
        if foran_ledd is None:
            continue
        fast_slag = tolk_slag(tekst)
        if not fast_slag:
            continue
        rest = lav[pos + len(fast):]
        merk = frozenset({f"fast slag for {fast}"})
        forslag = []  # (slag, straff)
        for f_nr, forslag_foran in enumerate(foran_ledd):
            foran = tuple(forslag_foran) + tuple(fast_slag)
            grunn = f_nr * 3
            if not rest:
                forslag.append((foran, grunn))
                continue
            endelser = dict(R.ENDELSER_ALTERNATIV)
            for e, streng in R.ENDELSER.items():
                endelser.setdefault(e, "-" + streng)
            if rest in endelser and tolk_slag(endelser[rest]):
                keys = tolk_slag(endelser[rest])[0]
                if all(k >= H0 for k in keys) and not (foran[-1] & keys):
                    forslag.append((foran[:-1] + (foran[-1] | keys,), grunn))
                forslag.append((foran + (keys,), grunn + 1))
            else:
                # binde-s (aluminiumsboks) eller s som hører til neste ord (aluminiumsulfat)
                bindes = rest.startswith("s") and len(rest) > 2 and any(c in R.VOKALBOKSTAVER for c in rest[1:])
                mulige = []
                if bindes:
                    s_tast = frozenset(tolk_slag("-S")[0])
                    if not (foran[-1] & s_tast):
                        mulige.append((foran[:-1] + (foran[-1] | s_tast,), rest[1:]))
                    else:
                        mulige.append((foran + (s_tast,), rest[1:]))
                mulige.append((foran, rest))
                if bindes and not _er_kjent_ord(rest[1:]) and _er_kjent_ord(rest):
                    mulige.reverse()
                for nr, (start, resten) in enumerate(mulige):
                    kand = _vanlige_kandidater(resten)[1]
                    for slag, straff, _ in [k for k in kand if k[1] < 1000][:3]:
                        forslag.append((start + slag, grunn + nr * 5 + straff / 1000))
        for slag, straff in forslag:
            ut.append((slag, straff, merk))
            if STJERNE not in slag[-1]:
                ut.append((slag[:-1] + (slag[-1] | {STJERNE},), straff + 1000, merk | {"*"}))
    return tuple(sorted(ut, key=lambda x: x[1]))


def ledd_endringer(ledd_ord, ordbok_lister, brukte_slag):
    """Hva som endres når ledd_ord skal skrives med sitt ledd-slag i alle ord som inneholder det.
    ordbok_lister: liste av (navn, {slag: ord}). brukte_slag: alle slag som er i bruk.
    Returnerer liste av (ord, ordbok-navn, gammelt slag, nytt slag), uten konflikter."""
    brukt = set(brukte_slag)
    ut = []
    sett = set()
    for navn, d in ordbok_lister:
        for gammelt, ord_ in sorted(d.items(), key=lambda x: x[1].lower()):
            lav = ord_.lower()
            if ledd_ord not in lav or lav == ledd_ord or (ord_, navn) in sett:
                continue
            ledd_tekst = normaliser_slag(_ledd().get(ledd_ord, "")) or ""
            if ledd_tekst and ("/" + ledd_tekst + "/") in ("/" + gammelt + "/"):
                continue  # bruker allerede slaget for leddet (sykkelsete = SOEUBLG/SE/TE)
            ledige = []
            for slag, straff, _ in faste_ledd(lav, bare=ledd_ord):
                tekst = "/".join(slag_tekst(k) for k in slag)
                if tekst == gammelt:
                    ledige = []
                    break  # har allerede riktig slag
                if tekst not in brukt and tekst not in ledige:
                    ledige.append(tekst)
                    if len(ledige) >= 8:
                        break
            if not ledige:
                continue
            # behold slagene foran leddet når det går (amatørsykling beholder amatør-slagene)
            gamle = gammelt.split("/")

            def felles(t):
                n = 0
                for a, b in zip(t.split("/"), gamle):
                    if a != b:
                        break
                    n += 1
                return n
            beste = min(ledige, key=lambda t: (t.count("/"), -felles(t), ledige.index(t)))  # færrest slag først
            brukt.add(beste)
            ut.append((ord_, navn, gammelt, beste))
            sett.add((ord_, navn))
    return ut


def stammeformer(lav):
    """Former ordet får når e-en i siste stavelse faller bort i bøyning og avledning:
    sykkel -> sykl (sykler, syklist), vinter -> vintr (vintre), åpen -> åpn (åpne)."""
    ut = []
    if len(lav) >= 4 and lav[-2] == "e" and lav[-1] in "lnr" and lav[-3] not in "aeiouyæøå":
        stamme = lav[:-2]
        if len(stamme) >= 2 and stamme[-1] == stamme[-2]:
            stamme = stamme[:-1]  # sykk -> syk
        if len(stamme) + 1 >= 3:
            ut.append(stamme + lav[-1])
    return ut


@lru_cache(maxsize=100000)
def sammensatt_deling(lav):
    """(forledd, resten) når ordet er sammensatt av kjente ord (forleddet kan ha binde-s/-e).
    Lengste rest først (opp|levelse, ikke opplev|else). Forleddet må ha minst 3 bokstaver og resten
    minst 4 (bil|ene er ikke sammensatt). Forstavelser med egen regel (for) tas ikke med.
    Med leddeling.tsv (Norsk ordbanks leddanalyse) brukes bare delingene derfra."""
    if LEDDELING:
        forledd = LEDDELING.get(lav)
        if forledd and forledd not in getattr(R, "FORSTAVELSER", {}):
            return forledd, lav[len(forledd):]
        return None
    for p in range(4, len(lav) - 3):
        venstre, hoyre = lav[:p], lav[p:]
        if venstre in getattr(R, "FORSTAVELSER", {}):
            continue
        if not (_er_kjent_ord(venstre) or (venstre[-1] in "se" and len(venstre) > 3 and _er_kjent_ord(venstre[:-1]))):
            continue
        if hoyre.startswith("else"):
            continue  # -else er en endelse, ikke et ledd (opplev|else)
        if _er_kjent_ord(hoyre) or sammensatt_deling(hoyre):
            return venstre, hoyre
    return None


def _trykk_paa(lav, pos):
    """Har stavelsen som bokstav nr. pos står i, trykk etter uttalefilen?"""
    form, trykk = (UTTALE_AUTO.get(lav) or (None,))[0], TRYKK_AUTO.get(lav, "")
    if not form or not trykk:
        return False
    stavelser = form.split(".")
    if len(stavelser) != len(trykk) or "".join(stavelser) != lav:
        return False
    n = 0
    for i, st in enumerate(stavelser):
        if n <= pos < n + len(st):
            return trykk[i] == "1"
        n += len(st)
    return False


def _ere_verb_kandidater(lav, kand):
    """oppdatere = oppdat + RE = OP/TKAT/RE, spillere = SPEUL/RE (ERE_VERB_ENDELSER)."""
    for endelse, streng in getattr(R, "ERE_VERB_ENDELSER", {}).items():
        if not lav.endswith(endelse):
            continue
        stamme = lav[: -len(endelse)]
        if len(stamme) < 2 or not any(c in R.VOKALBOKSTAVER for c in stamme):
            return kand
        hale = tuple(TR.parse(x) for x in streng.split("/"))
        st_kand = [k for k in kandidater_for(stamme)[1] if k[1] < 1000
                   and all(s & TR.MIDT - {TR.STJ} for s in k[0])]  # hvert slag i stammen har vokal
        if not st_kand or None in hale:
            return kand
        slag = st_kand[0][0] + hale
        vanlige = [(s_, len(s)) for s, s_, m in kand if s_ < 1000]
        if vanlige and len(slag) >= min(vanlige)[1]:
            return kand  # bare når det sparer slag
        st = min(vanlige)[0] - 0.5 if vanlige else st_kand[0][1] + 10
        ny = [(slag, st, st_kand[0][2] | {"-ere-verb: stamme + endelse"})]
        return tuple(sorted(ny + [k for k in kand if k[0] != slag], key=lambda x: x[1]))
    return kand


def _fra_ordboka(ord_):
    """Slaget ordet har i ordbøkene dine (ORD_SLAG), som tastesett, hvis det følger tasterekkefølgen."""
    tekst = ORD_SLAG.get(ord_)
    if not tekst or "*" in tekst:  # * er for å skille ord, ikke en del av leddet (folke = TPOL/KE)
        return None
    slag = tuple(TR.parse(x) for x in tekst.split("/"))
    if any(k is None for k in slag) or TR.vurder(ord_, tekst) not in (TR.REN, TR.NABO):
        return None
    # forkortelser brukes ikke som ledd (vei = V, system = SOEUS, problem = PROBL): ett slag med
    # vokal per stavelse; bare trykksvak el i -else kan tas bort (ledelse = HRED/SE)
    stavelser = len(re.findall("[aeiouyæøå]+", ord_))
    if re.search("else(n|r|ne|s)?$", ord_):
        stavelser -= 1
    med_vokal = sum(1 for k in slag if k & TR.MIDT - {TR.STJ})
    if med_vokal < max(1, stavelser):
        return None
    return slag


def _ledd_kandidater(ledd):
    """Slag for ett ledd i et sammensatt ord: slik leddet står i ordbøkene dine først
    (medlems = medlem + -S bakt inn), så etter reglene."""
    ut = []
    regel = [k for k in kandidater_for(ledd)[1] if k[1] < 1000]
    slag = _fra_ordboka(ledd)
    # leddet fra ordboka brukes når det har like mange slag som etter reglene (tanke = TAPB/KE),
    # ikke når det er en forkortet variant
    if slag and (not regel or len(slag) == len(regel[0][0])):
        ut.append((slag, 10 * len(slag), frozenset({"leddets slag fra ordboka"})))
    elif ledd[-1] == "s" and len(ledd) > 3:
        slag = _fra_ordboka(ledd[:-1])
        s_tast = TR.parse("-S")
        if slag and not (slag[-1] & s_tast) and max(slag[-1]) < min(s_tast):
            ut.append((slag[:-1] + (slag[-1] | s_tast,), 10 * len(slag), frozenset({"leddets slag fra ordboka"})))
    ut += regel
    return ut


def _sammensatte_kandidater(lav, kand):
    """Sammensatte ord skrives som leddene hver for seg når uttalen ikke gir en bedre deling:
    bankledelser = bank (PVAFRPB) + ledelser (HRED/SER), ikke PVAN/KHRE/TKEL/SER."""
    if not getattr(R, "SAMMENSATT_UTTALE", True):
        return kand
    deling = sammensatt_deling(lav)
    # neste ledd må begynne med konsonant (bank|ledelser), ellers gjelder uttalen (ka.rak.ter)
    if not deling or (deling[1][0] in R.VOKALBOKSTAVER and _uttaleform(lav) is not None):
        return kand
    venstre, hoyre = deling
    kv = _ledd_kandidater(venstre)
    kh = _ledd_kandidater(hoyre)
    if not kv or not kh:
        return kand
    slag = kv[0][0] + kh[0][0]
    st = kv[0][1] + kh[0][1]
    vanlige = [(s_, len(s)) for s, s_, m in kand if s_ < 1000]
    if vanlige and len(slag) <= min(vanlige)[1]:  # ikke flere slag enn førstevalget
        st = min(st, min(vanlige)[0] - 0.5)
    merk = kv[0][2] | kh[0][2] | {"satt sammen av leddene"}
    ny = [(slag, st, merk)]
    if STJERNE not in slag[-1]:
        ny.append((slag[:-1] + (slag[-1] | {STJERNE},), st + 1000, merk | {"*"}))
    ny += [k for k in kand if k[0] not in {x[0] for x in ny}]
    return tuple(sorted(ny, key=lambda x: x[1]))


def kandidater_for(lav):
    """Kandidater for et ord etter skrivemåtene over: første skrivemåte som gir noe.
    Ord som begynner med et ord fra FASTE_SLAG, bruker det faste slaget for den delen først.
    Sammensatte ord kan skrives som leddene hver for seg (se _sammensatte_kandidater)."""
    form, kand = _vanlige_kandidater(lav)
    kand = _ere_verb_kandidater(lav, kand)
    kand = _sammensatte_kandidater(lav, kand)
    ledd = faste_ledd(lav)
    if ledd:
        kand = ledd + tuple((s, st + 5000, m) for s, st, m in kand)
    # Plover-regelen for tasterekkefølgen: stort avvik bakerst, nabobytte bare når det sparer et slag
    return form, TR.ordne(lav, _stjerne_sist(kand))


_PL = None


def _stjerne_sist(kand):
    """* som skiller ord, står i siste stavelse, så Plovers {*} (sett * på forrige stenogram i
    ettertid) virker: EFL/*N, ikke *EFL/-N. * som er del av en akkord (lm/lp = *PL), blir stående."""
    global _PL
    if _PL is None:
        _PL = taster("PL", "H")
    ut, sett = [], set()
    for slag, st, m in kand:
        tidlig = [i for i, k in enumerate(slag[:-1]) if STJERNE in k and not _PL <= k]
        if tidlig:
            slag = tuple((k - {STJERNE}) if i in tidlig else k for i, k in enumerate(slag[:-1])) + \
                (slag[-1] | {STJERNE},)
        if slag not in sett:
            sett.add(slag)
            ut.append((slag, st, m))
    return tuple(ut)


# ---------------------------------------------------------------- for appen
def tolk_slag(tekst):
    """Tolker et slag skrevet for hånd. Returnerer en liste med tastesett (ett per slag), eller None.

    Godtar V/N og W/Z, og bindestreker mellom tastene (S-T-H, F-R-PB, VEU-L).
    Tastene leses i stenorekkefølge: hver bokstav havner på første mulige tast etter den forrige.
    En bindestrek først i slaget betyr at det bare er høyre side (-RB).
    """
    tekst = tekst.strip().upper().replace(" ", "")
    if not tekst:
        return None
    ut = []
    for del_ in tekst.split("/"):
        bare_hoyre = del_.startswith("-")
        bokstaver = del_.replace("-", "").replace("V", "W").replace("N", "Z")
        if not bokstaver:
            return None
        pos = H0 if bare_hoyre else 0
        keys = set()
        for b in bokstaver:
            while pos < len(ALLE_TASTER) and ALLE_TASTER[pos] != b:
                pos += 1
            if pos == len(ALLE_TASTER):
                return None
            keys.add(pos)
            pos += 1
        ut.append(frozenset(keys))
    return ut


def normaliser_slag(tekst):
    """Som tolk_slag, men returnerer slaget i Plover-notasjon (eller None)."""
    tolket = tolk_slag(tekst)
    return "/".join(slag_tekst(k) for k in tolket) if tolket else None


def foreslaa(ord_, ordbok, antall=8):
    """Forslag til slag for ett ord, gitt en ordbok (slag -> ord).
    Returnerer liste av (slag, merknad, opptatt_av) — opptatt_av er None når slaget er ledig."""
    lav = ord_.lower()
    if lav in R.FASTE_SLAG:
        slag = normaliser_slag(R.FASTE_SLAG[lav]) or R.FASTE_SLAG[lav]
        return [(slag, "fast slag", ordbok.get(slag) if ordbok.get(slag) != ord_ else None)]
    if not all(c in "abcdefghijklmnopqrstuvwxyzæøå" for c in lav) or not lav:
        return []
    ut = []
    for slag, _, merknad in kandidater_for(lav)[1]:
        tekst = "/".join(slag_tekst(s) for s in slag)
        m = ", ".join(sorted(x for x in merknad if x not in ("viker",)))
        eier = ordbok.get(tekst)
        ut.append((tekst, m, eier if eier != ord_ else None))
        if len(ut) >= antall:
            break
    return ut


# ---------------------------------------------------------------- forkortelser
def stavelser(form):
    """Ordet delt i stavelser: etter punktumene fra uttalen, ellers etter reglene (maksimal forlyd)."""
    bare, grenser = del_grenser(form)
    if grenser:
        return form.split(".")
    deler = segmenter(bare)
    vokaler, klynger = deler[1::2], deler[0::2]
    if not vokaler:
        return [bare]
    ut, forlyd = [], klynger[0]
    for i, nuk in enumerate(vokaler):
        if i < len(vokaler) - 1:
            k = klynger[i + 1]
            # flest mulig konsonanter i neste stavelse, så lenge de kan skrives som forlyd
            kutt = next((len(k) - len(f) for u, f in [(k[:j], k[j:]) for j in range(len(k) + 1)]
                         if koder_klynge(kollaps_dobbel(f), R.FORLYD, "V")), len(k))
            ut.append(forlyd + nuk + k[:kutt])
            forlyd = k[kutt:]
        else:
            ut.append(forlyd + nuk + klynger[-1])
    return ut


def forkortelser(ord_, ordbok=None, maks_fjernet=3, slag_for=None):
    """Forkortede slag (færre slag enn vanlig).

    1. Stamme + eksisterende endelse (fra Vipe og regnearket): potetene = potet PO/TET + -ene TPHE
       -> PO/TET/TPHE; bilen -> PVEULN eller PVEUL/-N. Finnes stammen i ordbøkene dine
       (slag_for), brukes slaget derfra: telefonene = TEL/TPON + TPHE.
    2. Trykklette stavelser tatt bort, med konsonantene flyttet til stavelsen foran
       (badeball: PVA/TKE/PVAL -> PVAD/PVAL). e-stavelser tas alltid med; stavelser med
       vokalene i TRYKKLETTE_VOKALER (i, a, o, u) bare når uttalefilen sier at de er
       trykklette (kapitalkravene -> KAP/TAL/KRA/VE/TPHE). Første stavelse tas aldri bort.

    ordbok: noe med .get(slag) for å se om slaget er opptatt. slag_for(ord) -> liste av slag
    ordet har i ordbøkene. Returnerer liste av (slag, antall stavelser spart, opptatt_av,
    [ord for hvert enkeltslag], hvordan): først stammer fra ordbøkene + endelse, så stammer
    etter reglene + endelse, så e-stavelser tatt bort."""
    from itertools import combinations
    lav = ord_.lower()
    form = skrivemaater(lav)[0][0]
    stav = stavelser(form)
    vanlig = kandidater_for(lav)[1]
    vanlig_slag = "/".join(slag_tekst(s) for s in vanlig[0][0]) if vanlig else None
    vanlig_bryter = bool(vanlig) and "bryter tasterekkefølgen" in vanlig[0][2]
    sett, ut = set(), []

    def legg(variant, spart, hvordan):
        slag = "/".join(slag_tekst(k) for k in variant)
        if spart < 1 or slag == vanlig_slag or slag in sett:
            return
        if getattr(R, "SJEKK_TASTEREKKEFOLGE", True) and TR.vurder(ord_, slag) == TR.STOR:
            return  # flytter bokstaver for langt fra rekkefølgen (utslippskilde blir ikke *UPLTS/...)
        sett.add(slag)
        eier = ordbok.get(slag) if ordbok is not None else None
        if eier and eier.lower() == lav:
            eier = None
        deler = [ordbok.get(d) if ordbok is not None else None for d in slag.split("/")] \
            if "/" in slag else []
        ut.append((slag, spart, eier, deler, hvordan))

    # 1. stamme + eksisterende endelse
    endelser = dict(R.ENDELSER_ALTERNATIV)
    for e, streng in R.ENDELSER.items():
        endelser.setdefault(e, "-" + streng)
    for endelse, streng in endelser.items():
        stamme = lav[: -len(endelse)]
        if not lav.endswith(endelse) or not any(c in R.VOKALBOKSTAVER for c in stamme):
            continue
        tolket = tolk_slag(streng)
        if not tolket or len(tolket) != 1:
            continue
        keys = tolket[0]
        stammer = []
        for slag in (slag_for(stamme) if slag_for else []):  # stammen slik den står i ordbøkene
            t = tolk_slag(slag)
            if t:
                stammer.append((tuple(t), f"{stamme} ({slag}) + -{endelse}"))
        regel = kandidater_for(stamme)[1]
        if regel:
            stammer.append((regel[0][0], f"{stamme} + -{endelse}"))
        for st, hvordan in stammer:
            varianter = [st + (keys,)]
            if all(k >= H0 for k in keys) and not (st[-1] & keys):
                varianter.insert(0, st[:-1] + (st[-1] | keys,))  # bakt inn i siste slag
            for variant in varianter:
                legg(variant, len(stav) - len(variant), hvordan)

    # 2. trykklette stavelser tatt bort: e-stavelser alltid, og i, a, o, u når uttalen sier
    #    at stavelsen er trykklett (kapitalkravene -> KAP/TAL/KRA/VE/TPHE)
    trykk = TRYKK_AUTO.get(lav, "") if form == UTTALE_AUTO.get(lav, ("",))[0] else ""
    if len(trykk) != len(stav):
        trykk = ""
    fjernbare = []
    for i, s in enumerate(stav):
        vok = [c for c in s if c in R.VOKALBOKSTAVER]
        if i == 0 or len(vok) != 1:
            continue
        if vok == ["e"] or (vok[0] in R.TRYKKLETTE_VOKALER and trykk and trykk[i] == "0"):
            fjernbare.append(i)
    for antall in range(1, min(maks_fjernet, len(fjernbare)) + 1):
        for fjern in combinations(fjernbare, antall):
            ny = []
            for i, s in enumerate(stav):
                if i in fjern:
                    ny[-1] += "".join(c for c in s if c not in R.VOKALBOKSTAVER)  # konsonantene flyttes
                else:
                    ny.append(s)
            # konsonantene som flyttes, må kunne skrives i rekkefølge; legg() sjekker tasterekkefølgen
            kand = [k for k in kandidater(".".join(ny))
                    if "bryter tasterekkefølgen" not in k[2] or vanlig_bryter
                    or getattr(R, "SJEKK_TASTEREKKEFOLGE", True)]
            if kand:
                vok = sorted({c for i in fjern for c in stav[i] if c in R.VOKALBOKSTAVER})
                hvordan = "e-stavelse tatt bort" if vok == ["e"] else \
                    f"trykklett stavelse tatt bort ({', '.join(vok)})"
                legg(kand[0][0], antall, hvordan)

    # stamme fra dine ordbøker + endelse først, så stamme etter reglene + endelse, så e-stavelser;
    # innenfor hver gruppe færrest stavelser spart først
    def gruppe(x):
        if " + -" not in x[4]:
            return 2                              # stavelser tatt bort
        return 0 if ") + -" in x[4] else 1        # stamme fra ordbøkene / etter reglene + endelse
    ut.sort(key=lambda x: (gruppe(x), x[1], x[0].count("/")))
    return ut


def skriv_rapport(sti, ordbok, rapport):
    with open(sti, "w", encoding="utf-8") as f:
        f.write(f"Ord i ordboken: {len(ordbok)}\n\n")
        f.write("== Fikk et annet slag fordi et vanligere ord hadde førstevalget ==\n")
        for o, slag, beste, opptatt in rapport["stjerne"]:
            f.write(f"  {o:20} {slag:25} ({beste} = {opptatt})\n")
        f.write("\n== Bryter tasterekkefølgen eller bruker alternativ (bør sjekkes) ==\n")
        for o, slag, merk in rapport["rekkefolge"]:
            f.write(f"  {o:20} {slag:25} {merk}\n")
        f.write("\n== Må løses manuelt (regel uten automatisk reserve, f.eks. lm) ==\n")
        for o, slag, eier in rapport["manuell"]:
            f.write(f"  {o:20} {slag:25} (brukes av: {eier})\n")
        f.write("\n== Må skrives manuelt (bokstavkombinasjoner uten regel) ==\n")
        grupper = {}
        for o, komb in rapport["manuelt_skrives"]:
            grupper.setdefault(komb, []).append(o)
        for komb in R.MANUELLE_KOMBINASJONER:
            if komb in grupper:
                f.write(f"  {komb} ({len(grupper[komb])} ord): {', '.join(grupper[komb])}\n")
        f.write("\n== Fant ingen ledig skrivemåte ==\n")
        for o, slag in rapport["ingen_plass"]:
            f.write(f"  {o:20} (ville vært {slag})\n")
        f.write("\n== Kan ikke skrives med reglene ==\n")
        for o, grunn in rapport["kan_ikke_skrives"]:
            f.write(f"  {o:20} {grunn}\n")


def main():
    args = sys.argv[1:]
    beskytt = []
    if "--uttale" in args:
        i = args.index("--uttale")
        antall = last_uttale(args[i + 1])
        print(f"Leste uttale for {antall} ord fra {args[i + 1]}")
        del args[i:i + 2]
    uten_boyninger = []
    while "--uten-boyninger" in args:
        i = args.index("--uten-boyninger")
        uten_boyninger.append(args[i + 1])
        del args[i:i + 2]
    while "--beskytt" in args:
        i = args.index("--beskytt")
        beskytt.append(args[i + 1])
        del args[i:i + 2]
    if not args:
        print(__doc__)
        sys.exit(1)
    inn = args[0]
    ut = args[1] if len(args) > 1 else "norsk.json"
    eksisterende = {}
    for sti in beskytt:
        with open(sti, encoding="utf-8") as f:
            eksisterende.update(json.load(f))
    ordbok, rapport = lag_ordbok(les_ordliste(inn), eksisterende=eksisterende)
    nye = {s: o for s, o in ordbok.items() if s not in eksisterende}
    if uten_boyninger:
        # bøyninger Plover lager selv med Vipes stavingsregler, tas ut (se fjern_boyninger.py)
        import fjern_boyninger as FB
        import ortografi as O
        O.last_ordliste(os.path.join(os.path.dirname(os.path.abspath(__file__)), O.ORDLISTE_NAVN))
        andre = []
        for sti in uten_boyninger:
            with open(sti, encoding="utf-8") as f:
                andre.append(json.load(f))
        fjern = FB.finn_overflodige(nye, andre)
        with open(os.path.splitext(ut)[0] + "_boyninger.json", "w", encoding="utf-8") as f:
            json.dump({s: nye[s] for s in sorted(fjern)}, f, ensure_ascii=False, indent=0)
        nye = {s: o for s, o in nye.items() if s not in fjern}
        print(f"  {len(fjern)} bøyninger tatt ut fordi Plover lager dem selv")
    with open(ut, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(nye.items())), f, ensure_ascii=False, indent=0)
    rapport_sti = os.path.splitext(ut)[0] + "_rapport.txt"
    skriv_rapport(rapport_sti, nye, rapport)
    print(f"Skrev {len(nye)} ord til {ut}")
    if beskytt:
        print(f"  {len(eksisterende)} slag fra {', '.join(beskytt)} er beskyttet; ord som finnes der er hoppet over")
    if rapport["manuell"]:
        print(f"  {len(rapport['manuell'])} konflikter må løses manuelt (se rapporten)")
    if rapport["manuelt_skrives"]:
        print(f"  {len(rapport['manuelt_skrives'])} ord må skrives manuelt (se rapporten)")
    print(f"  {len(rapport['stjerne'])} fikk annet slag pga. konflikt, {len(rapport['ingen_plass'])} uten ledig slag, "
          f"{len(rapport['kan_ikke_skrives'])} kunne ikke skrives")
    print(f"  Detaljer: {rapport_sti}")


last_ledd()

if __name__ == "__main__":
    main()
