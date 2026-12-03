# -*- coding: utf-8 -*-
"""
Lager en uttalefil til generatoren fra NB Uttale (Språkbanken, CC0).

Bruk:
    python lag_uttale.py e_written_pronunciation_lexicon.csv uttale_nb.tsv

For hvert ord kobles bokstavene til lydene i IPA-transkripsjonen. Ut kommer:

  ord <TAB> skrivemåte etter uttale <TAB> lånordstavemåte <TAB> trykk

- Skrivemåte etter uttale: ordet med stumme bokstaver fjernet og stavelsesgrenser
  som punktum, f.eks. godt -> got, sommeren -> so.mmern, europa -> eu.ro.pa.
  k som uttales kj (foran i og y), skrives kj: kilde -> kjil.de, kyss -> kjyss.
  Vokalene beholder stavemåten (o forblir o selv om den uttales å).
- Lånordstavemåte: hele ordet skrevet slik det uttales med norske bokstaver,
  f.eks. rock -> rok, chips -> kjips. Brukes bare når reglene ikke klarer
  ordet etter stavemåten.

- Trykk: én siffer per stavelse i skrivemåten, 1 = trykk (hovedtrykk eller bitrykk),
  0 = trykklett. Brukes til forkortelser (kapitalkravene -> KAP/TAL/KRA/VE/TPHE).

Finnes det flere uttaler, velges den som ligger nærmest stavemåten.
Bare ord der noe skiller seg fra vanlig stavemåte, eller som har stavelsesgrenser
som avviker fra generatorens egen deling, trenger å stå i filen, men alle tas med
for enkelhets skyld.
"""
import csv
import sys

# ---------------------------------------------------------------- IPA -> lyder
TRYKK = set("'\"ˈˌ")
SYLLABISK = "̩"   # n̩, l̩
BINDEBUE = "͡"    # æ͡ɪ


IPA_VOKALER = set("ɑæeɛəɪiɔoʊuʉʏyœø")
# Stavelsesbærende konsonanter skrives med e i bokmål: n̩ = en, l̩ = el, ɳ̩ = ren, ɭ̩ = rel.
SYLLABISK_SOM = {"n": ["ə", "n"], "l": ["ə", "l"], "m": ["ə", "m"],
                 "ɳ": ["ɾ", "ə", "n"], "ɭ": ["ɾ", "ə", "l"]}


def tolk_ipa(ipa):
    """IPA-streng -> liste av (lyd, stavelsesnummer). Lengde (ː) og trykk fjernes.
    Stavelsesbærende konsonanter (n̩, l̩, ɳ̩) gjøres om til e + konsonant, og konsonanten
    flyttes til neste stavelse når den begynner med vokal (potetene: tn̩.ə -> te.ne)."""
    stavelser = []
    for stavelse in ipa.split("."):
        tegn = [c for c in stavelse if c not in TRYKK and c != "ː"]
        lyder, flyttbar = [], False
        i = 0
        while i < len(tegn):
            if i + 2 < len(tegn) and tegn[i + 1] == BINDEBUE:
                lyder.append(tegn[i] + BINDEBUE + tegn[i + 2])
                i += 3
                flyttbar = False
            elif i + 1 < len(tegn) and tegn[i + 1] == SYLLABISK and tegn[i] in SYLLABISK_SOM:
                lyder.extend(SYLLABISK_SOM[tegn[i]])
                i += 2
                flyttbar = i >= len(tegn)  # konsonanten står sist i stavelsen
            elif tegn[i] == SYLLABISK:
                i += 1
            else:
                lyder.append(tegn[i])
                i += 1
                flyttbar = False
        stavelser.append([lyder, flyttbar])
    for nr in range(len(stavelser) - 1):
        lyder, flyttbar = stavelser[nr]
        neste = stavelser[nr + 1][0]
        if flyttbar and neste and neste[0] and neste[0][0] in IPA_VOKALER:
            neste.insert(0, lyder.pop())
    return [(lyd, nr) for nr, (lyder, _) in enumerate(stavelser) for lyd in lyder]


# ---------------------------------------------------------------- bokstaver <-> lyder
D = BINDEBUE
ENKEL = {
    "a": ["ɑ", "æ", "ə", "ɔ"], "b": ["b", "p"], "c": ["k", "s", "ʃ", "ç"], "d": ["d", "ɖ", "t"],
    "e": ["e", "ɛ", "ə", "æ", "ɪ", "i", f"æ{D}ɪ"], "f": ["f", "v"], "g": ["g", "k", "j", "ŋ", "ʃ"],
    "h": ["h"], "i": ["ɪ", "i", "j", "ə", "ʏ"], "j": ["j", "ʃ"], "k": ["k", "ç", "g"],
    "l": ["l", "ɭ"], "m": ["m"], "n": ["n", "ɳ", "ŋ"], "o": ["ʊ", "u", "ɔ", "o", "ʉ", "ə", "œ"],
    "p": ["p", "b"], "q": ["k"], "r": ["r", "ɾ"], "s": ["s", "ʂ", "ʃ", "z"],
    "t": ["t", "ʈ", "d"], "u": ["ʉ", "ʊ", "u", "ʏ", "y", "ɔ", "œ", "ə"], "v": ["ʋ", "v", "f", "w"],
    "w": ["ʋ", "v", "w"], "x": ["k s", "s"], "y": ["ʏ", "y", "j", "ɪ", "i"], "z": ["s", "z", "t s"],
    "æ": ["æ", "e", "ɛ"], "ø": ["œ", "ø", "ə"], "å": ["ɔ", "o"],
    "é": ["e", "ɛ"], "è": ["e", "ɛ"], "ê": ["e", "ɛ"], "ü": ["ʏ", "y"], "ö": ["œ", "ø"], "ä": ["æ", "ɛ"],
}
GRUPPER = {
    "skj": ["ʃ"], "sch": ["ʃ"], "sj": ["ʃ"], "sh": ["ʃ"], "sk": ["ʃ"], "ch": ["ʃ", "ç", "k"],
    "kj": ["ç"], "tj": ["ç"], "gj": ["j"], "hj": ["j"], "lj": ["j"], "dj": ["j"], "hv": ["ʋ", "v"],
    "ng": ["ŋ"], "nk": ["ŋ k"], "rt": ["ʈ"], "rd": ["ɖ"], "rn": ["ɳ"], "rl": ["ɭ"], "rs": ["ʂ"],
    "ei": [f"æ{D}ɪ"], "eg": [f"æ{D}ɪ"], "ai": [f"ɑ{D}ɪ"], "aj": [f"ɑ{D}ɪ"],
    "au": [f"æ{D}ʉ"], "eu": [f"æ{D}ʉ"], "øy": [f"œ{D}ʏ"], "oi": [f"ɔ{D}ʏ"], "oy": [f"ɔ{D}ʏ"],
    "oj": [f"ɔ{D}ʏ"], "ou": [f"ɔ{D}ʉ", "u"], "ck": ["k"], "ph": ["f"], "th": ["t"], "qu": ["k ʋ", "k v"],
}
# Grupper der en bokstav inni er stum og fjernes: sommeren (ren -> ɳ) -> sommern.
GRUPPER_MED_STUM = {"ren": (["ɳ"], {1}), "rer": (["ɾ", "r"], {1}),
                    "dt": (["t"], {0})}   # godt -> got

# Stumme bokstaver som fjernes i skrivemåten etter uttale (godt, billige, sommeren).
FJERNBARE = set("edghtvji")

KOST_STUM = 1          # bokstav uten lyd, som kan fjernes
KOST_STUM_ANNEN = 3    # bokstav uten lyd, som beholdes
KOST_EKSTRA_LYD = 2    # lyd uten bokstav


def _former(bokstaver, i):
    """Mulige bokstavgrupper fra posisjon i: (lengde, [lydsekvenser], stumme posisjoner i gruppen)."""
    ut = []
    for g, (sek, stumme) in GRUPPER_MED_STUM.items():
        if bokstaver.startswith(g, i):
            ut.append((len(g), [x.split() for x in sek], stumme))
    for lengde in (3, 2):
        g = bokstaver[i:i + lengde]
        if len(g) == lengde and g in GRUPPER:
            ut.append((lengde, [s.split() for s in GRUPPER[g]], set()))
    c = bokstaver[i] if i < len(bokstaver) else ""
    if c in ENKEL:
        sek = [s.split() for s in ENKEL[c]]
        # dobbel konsonant = én lyd (takk, sommer)
        if i + 1 < len(bokstaver) and bokstaver[i + 1] == c and c not in "aeiouyæøå":
            ut.append((2, sek, set()))
        ut.append((1, sek, set()))
    return ut


def juster(ord_, lyder):
    """Kobler bokstaver til lyder. Returnerer (kostnad, kobling, fremmed).
    kobling: per bokstav lydindeks, eller None for stum bokstav. Bokstaver i samme gruppe
    får samme lydindeks (første lyd i sekvensen). fremmed: stavemåten passer ikke uttalen
    etter norske regler (stumme bokstaver som ikke kan fjernes, eller lyder uten bokstav)."""
    n, m = len(ord_), len(lyder)
    base = [l for l, _ in lyder]
    INF = 10 ** 9
    best = [[INF] * (m + 1) for _ in range(n + 1)]
    fra = [[None] * (m + 1) for _ in range(n + 1)]
    best[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            k0 = best[i][j]
            if k0 >= INF:
                continue
            if i < n:
                for lengde, sekvenser, stumme in _former(ord_, i):
                    for sek in sekvenser:
                        if base[j:j + len(sek)] == sek:
                            ni, nj = i + lengde, j + len(sek)
                            k1 = k0 + 0.5 * len(stumme)
                            if k1 < best[ni][nj]:
                                best[ni][nj], fra[ni][nj] = k1, ("match", i, j, lengde, frozenset(stumme))
                # stum bokstav; bokstaver lenger bak er litt billigere (sommeren -> sommern, lie -> li)
                kost = (KOST_STUM if ord_[i] in FJERNBARE else KOST_STUM_ANNEN) + 0.001 * (n - i)
                if k0 + kost < best[i + 1][j]:
                    best[i + 1][j], fra[i + 1][j] = k0 + kost, ("stum", i, j, 1, None)
            if j < m and k0 + KOST_EKSTRA_LYD < best[i][j + 1]:
                best[i][j + 1], fra[i][j + 1] = k0 + KOST_EKSTRA_LYD, ("ekstra", i, j, 0, None)
    if best[n][m] >= INF:
        return INF, None, True
    kobling = [None] * n
    fremmed = False
    i, j = n, m
    while (i, j) != (0, 0):
        typ, pi, pj, lengde, stumme = fra[i][j]
        if typ == "match":
            for b in range(pi, pi + lengde):
                kobling[b] = None if (b - pi) in stumme else pj
        elif typ == "ekstra" or (typ == "stum" and ord_[pi] not in FJERNBARE):
            fremmed = True
        i, j = pi, pj
    return best[n][m], kobling, fremmed


VOKALER = set("aeiouyæøåéèêüöä")
FREMMEDE_PAR = {"ch", "sh", "th", "ph", "ck"}
RETROFLEKS = set("ɖɭɳʈʂ")


def _sett_sammen(bokstaver, trykk=None):
    """[(bokstav, stavelse, lyd)] -> skrivemåte med punktum mellom stavelser.
    Med trykk (liste: har IPA-stavelse nr. trykk?) returneres også trykk per stavelse
    i skrivemåten som en streng av 1 og 0.
    - r som er del av en retrofleks lyd først i en stavelse, flyttes til stavelsen foran
      (skjorte: sjo.rte -> skjor.te).
    - stavelser uten vokal slås sammen med stavelsen foran (mɛ.st -> mest)."""
    stav = [s for _, s, _ in bokstaver]
    for b in range(1, len(bokstaver)):
        c, s, lyd = bokstaver[b]
        if c == "r" and lyd in RETROFLEKS and stav[b - 1] < s:
            stav[b] = stav[b - 1]
    grupper = []
    for (c, _, _), s in zip(bokstaver, stav):
        if grupper and grupper[-1][0] == s:
            grupper[-1][1].append(c)
        else:
            grupper.append([s, [c]])
    slatt, nr = [], []   # bokstaver og IPA-stavelser per stavelse i skrivemåten
    for s, bokst in grupper:
        if slatt and not any(c in VOKALER for c in bokst):
            slatt[-1].extend(bokst)
            nr[-1].add(s)
        else:
            slatt.append(list(bokst))
            nr.append({s})
    if len(slatt) > 1 and not any(c in VOKALER for c in slatt[0]):
        slatt[1] = slatt[0] + slatt[1]
        nr[1] |= nr[0]
        slatt.pop(0)
        nr.pop(0)
    form = ".".join("".join(b) for b in slatt)
    if trykk is None:
        return form
    return form, "".join("1" if any(trykk[i] for i in n if i < len(trykk)) else "0" for n in nr)


def uttaleform(ord_, ipa):
    """(kostnad, skrivemåte etter uttale med stavelsesgrenser, fremmed) for én uttale."""
    lyder = tolk_ipa(ipa)
    kost, kobling, fremmed = juster(ord_, lyder)
    if kobling is None:
        return None
    bokstaver, forrige = [], 0
    hopp = set()
    for b, c in enumerate(ord_):
        if b in hopp:
            continue
        lydnr = kobling[b]
        # utenlandske bokstavpar skrives med norske bokstaver for lyden (chips -> kjips, show -> sjow)
        par = ord_[b:b + 2]
        if par in FREMMEDE_PAR and lydnr is not None and b + 1 < len(ord_) and kobling[b + 1] == lydnr:
            forrige = lyder[lydnr][1]
            for ny in LYD_TIL_BOKSTAV.get(lyder[lydnr][0], lyder[lydnr][0]):
                bokstaver.append((ny, forrige, lyder[lydnr][0]))
            hopp.add(b + 1)
            continue
        if lydnr is not None:
            forrige = lyder[lydnr][1]
            lyd = lyder[lydnr][0]
            if c in "iy" and lyd == "j":
                c = "j"  # york -> jork
            if c == "k" and lyd == "ç" and ord_[b + 1:b + 2] != "j":
                # kilde (çɪldə) -> kjil.de, så k skrives som kj (KH) slik den uttales
                bokstaver.append(("k", forrige, lyd))
                c = "j"
        else:
            lyd = None
            if c in FJERNBARE:
                continue  # stum bokstav: fjernes
        bokstaver.append((c, forrige, lyd))
    if not any(c in VOKALER for c, _, _ in bokstaver):
        return None
    form, trykk = _sett_sammen(bokstaver, trykk_per_stavelse(ipa))
    return kost, form, fremmed, trykk


def trykk_per_stavelse(ipa):
    """For hver IPA-stavelse: har den trykk (hovedtrykk eller bitrykk)?"""
    return [any(c in TRYKK for c in s) for s in ipa.split(".")]


# ---------------------------------------------------------------- lånord: lyd -> bokstaver
LYD_TIL_BOKSTAV = {
    "ɑ": "a", "æ": "æ", "e": "e", "ɛ": "e", "ə": "e", "ɪ": "i", "i": "i", "ɔ": "o", "o": "å",
    "ʊ": "o", "u": "o", "ʉ": "u", "ʏ": "y", "y": "y", "œ": "ø", "ø": "ø",
    f"æ{D}ɪ": "ei", f"ɑ{D}ɪ": "ai", f"æ{D}ʉ": "au", f"œ{D}ʏ": "øy", f"ɔ{D}ʏ": "oj", f"ɔ{D}ʉ": "ou",
    "ç": "kj", "ʃ": "sj", "ʂ": "rs", "ŋ": "ng", "ɖ": "rd", "ɭ": "rl", "ɳ": "rn", "ʈ": "rt",
    "ʋ": "v", "w": "v", "ɾ": "r", "z": "s",
}


def laanordform(ipa):
    """Hele ordet skrevet etter uttale: york (joːrk) -> jork, journalist -> sjur.na.list."""
    bokstaver = []
    for lyd, stav in tolk_ipa(ipa):
        tekst = LYD_TIL_BOKSTAV.get(lyd, lyd)
        for c in tekst:
            bokstaver.append((c, stav, lyd))
    form = _sett_sammen(bokstaver) if bokstaver else ""
    return form if form and all(c in "abcdefghijklmnopqrstuvwxyzæøå." for c in form) else ""


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    uttaler = {}
    with open(sys.argv[1], encoding="utf-8") as f:
        for rad in csv.DictReader(f):
            ord_ = rad["wordform"].lower()
            if ord_.isalpha():
                uttaler.setdefault(ord_, []).append(rad["ipa_transcription"])
    skrevet = 0
    with open(sys.argv[2], "w", encoding="utf-8") as ut:
        for ord_, ipas in uttaler.items():
            forslag = []
            for ipa in dict.fromkeys(ipas):
                u = uttaleform(ord_, ipa)
                if u:
                    forslag.append((u[0], u[1], u[2], ipa, u[3]))
            if not forslag:
                continue
            _, form, fremmed, beste_ipa, trykk = min(forslag)
            ut.write(f"{ord_}\t{form}\t{laanordform(beste_ipa)}\t{trykk}\n")
            skrevet += 1
    print(f"Skrev uttale for {skrevet} ord til {sys.argv[2]}")


if __name__ == "__main__":
    main()
