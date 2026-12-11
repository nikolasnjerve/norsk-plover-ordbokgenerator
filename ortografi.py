"""Norske stavingsregler for bøyningsendelser i Plover (ORTHOGRAPHY_RULES).

Når et slag gir en endelse skrevet som {^er}, {^ene}, {^te} osv., limer Plover den til ordet foran
og bruker reglene under: sykkel + {^er} = sykler, problem + {^et} = problemet, gå + {^er} = går.

Reglene lager forslag, og ordlisten (norske_ord.txt) avgjør hvilket forslag som er et ekte ord.
Dette er de samme reglene som ligger i Vipe (plover_vipe/system.py), og add_suffix() gjør det
samme som plover.orthography, så generatoren kan sjekke hva Plover skriver.
"""

import os
import re

# (mønster, erstatning) — mønsteret matches mot "ord ^ endelse", som i Plover.
ORTHOGRAPHY_RULES = [
    # jente + er = jenter, lese + er = leser: e-en faller bort foran en endelse som begynner med vokal
    (r"^(.+)e \^ ([aeiouyæøå].*)$", r"\1\2"),
    # sykkel + er = sykler, gammel + e = gamle: dobbel konsonant + e[lnr] mister e og én konsonant
    (r"^(.*[aeiouyæøå])([bdfgklmnprstv])\2e([lnr]) \^ ([aeiouyæøå].*)$", r"\1\2\3\4"),
    # vinter + er = vintrer, åpen + e = åpne, vakker + ere = vakrere: e[lnr] mister e
    (r"^(.+[^aeiouyæøå])e([lnr]) \^ ([aeiouyæøå].*)$", r"\1\2\3"),
    # rom + et = rommet, dum + e = dumme: kort vokal + én konsonant dobles
    (r"^(.*[^aeiouyæøå][aeiouyæøå])([bdfgklmnprstv]) \^ ([aeiouyæøå].*)$", r"\1\2\2\3"),
    # viktig + t = viktig
    (r"^(.+ig) \^ t$", r"\1"),
    # grønn + t = grønt
    (r"^(.*)([bdfgklmnprstv])\2 \^ t$", r"\1\2t"),
    # leve + de = levde, lese + te = leste
    (r"^(.+)e \^ (de|te|t)$", r"\1\2"),
    # kjenne + te = kjente, spille + te = spilte
    (r"^(.*)([bdfgklmnprstv])\2e? \^ (te|t|de)$", r"\1\2\3"),
    # lærer + ene = lærerne, spiller + ene = spillerne
    (r"^(.+)er \^ ene$", r"\1erne"),
    # gå + er = går, tro + er = tror
    (r"^(.+[aiouyæøå]) \^ er$", r"\1r"),
    # ny + t = nytt, blå + t = blått
    (r"^(.+[aeiouyæøå]) \^ t$", r"\1tt"),
    # nasjonal + et = nasjonalt (fra de første Vipe-reglene)
    (r"^(.+)nal \^ et$", r"\1nalt"),
    # les + ende = lesende (trengs for aliaset ene -> ende under)
    (r"^(.+) \^ (ende)$", r"\1\2"),
]

# {^ene} prøver også -ende, og ordlisten velger: bil + ene = bilene, les + ene = lesende.
# Er begge ekte ord (bad: badene/badende), vinner det vanligste.
ORTHOGRAPHY_RULES_ALIASES = {"ene": "ende"}

ORDLISTE_NAVN = "norske_ord.txt"

_REGLER = [(re.compile(m, re.IGNORECASE), e) for m, e in ORTHOGRAPHY_RULES]
ORD = {}  # ord -> rang (1 = vanligst), som Plovers ORTHOGRAPHY_WORDS


def last_ordliste(sti):
    """Leser ordlisten (ord og rang, skilt med mellomrom) slik Plover gjør."""
    ORD.clear()
    if sti and os.path.exists(sti):
        with open(sti, encoding="utf-8") as f:
            felt = f.read().split()
        it = iter(felt)
        ORD.update(zip(it, map(int, it)))
    return len(ORD)


def _kandidater(ord_, endelse, sjekk=lambda x: True):
    ut = []
    for regel, erstatning in _REGLER:
        m = regel.match(ord_ + " ^ " + endelse)
        if m:
            e = m.expand(erstatning)
            if sjekk(e):
                ut.append(e)
    return ut


def add_suffix(ord_, endelse):
    """Samme fremgangsmåte som plover.orthography._add_suffix."""
    def i_lista(x):
        return x in ORD
    kand = []
    alias = ORTHOGRAPHY_RULES_ALIASES.get(endelse)
    if alias is not None:
        kand.extend(_kandidater(ord_, alias, i_lista))
    enkel = ord_ + endelse
    if i_lista(enkel):
        kand.append(enkel)
    kand.extend(_kandidater(ord_, endelse, i_lista))
    if kand:
        kand.sort(key=lambda x: ORD[x])
        return kand[0]
    kand = _kandidater(ord_, endelse)
    return kand[0] if kand else enkel


# ---------------------------------------------------------------- Javelin
# Javelin (stenofastvare) har samme slags regler, men ordlisten i fastvaren er engelsk. Uten norsk
# ordliste vinner den første regelen som passer (Javelin gir regelforslag 16 poeng og «lim rett på»
# 17), så reglene må være sikre alene. Disse ble valgt ved å teste alle bøyningsformene i Norsk
# ordbank uten norsk ordliste: 88 % riktig (vektet etter bruk), mot 54 % uten regler og 71 % med
# Plover-reglene over.
JAVELIN_RULES = [
    # ny + t = nytt, blå + t = blått
    (r"^(.+[aeiouyæøå]) \^ t$", r"\1tt"),
    # kjenne + te = kjente, grønn + t = grønt (før regelen under, ellers blir det kjennte)
    (r"^(.*)([bdfgklmnprstv])\2e? \^ (te|t|de)$", r"\1\2\3"),
    # leve + de = levde, lese + te = leste
    (r"^(.+)e \^ (de|te|t)$", r"\1\2"),
    # lærer + ene = lærerne (fra den første Javelin-systemfila; vinter + ene blir da vinterne)
    (r"^(.+)er \^ ene$", r"\1erne"),
    # jente + er = jenter, jente + ene = jentene
    (r"^(.+)e \^ ([aeiouyæøå].*)$", r"\1\2"),
]

# Javelin: endelsestastene i systemfila (auto-suffix), i den rekkefølgen de står der
JAVELIN_AUTO_SUFFIX = [("-N", "en"), ("-R", "er"), ("-T", "et"), ("-S", "es"), ("-G", "ing")]

_JAVELIN = [(re.compile(m.replace(r" \^ ", r" \^").encode("utf-8"), re.IGNORECASE), e.encode())
            for m, e in JAVELIN_RULES]
ENGELSK = {}  # Javelins innebygde (engelske) ordliste: ord -> prioritet 0-15


def last_engelsk(sti):
    """american_english_words.txt (Plover/Javelin): ord og tall; Javelin lagrer 16 nivåer."""
    ENGELSK.clear()
    if sti and os.path.exists(sti):
        with open(sti, encoding="utf-8") as f:
            for linje in f:
                deler = linje.split()
                if len(deler) == 2:
                    ENGELSK[deler[0]] = min(15, int(deler[1]) // 10)
    return len(ENGELSK)


def javelin_add_suffix(ord_, endelse):
    """Som Javelins StenoCompiledOrthography::AddSuffix (uten aliaser), med reglene kjørt på
    UTF-8-bytes slik fastvaren gjør."""
    beste, poeng = ord_ + endelse, ENGELSK.get(ord_ + endelse, 17)
    if poeng == 0:
        return beste
    tekst = (ord_ + " ^" + endelse).encode("utf-8")
    for regel, erstatning in _JAVELIN:
        m = regel.match(tekst)
        if not m:
            continue
        kandidat = m.expand(erstatning).decode("utf-8", "replace")
        p = ENGELSK.get(kandidat, 16)
        if p < poeng:
            beste, poeng = kandidat, p
            if p == 0:
                break
    return beste


def javelin_yaml():
    """Orthography-delen av Javelin-systemfila (YAML)."""
    ut = ["orthography:", "  rules:"]
    for m, e in JAVELIN_RULES:
        m = m.replace(r" \^ ", r" \^")
        ut.append('    - pattern: "' + m.replace("\\", "\\\\") + '"')
        ut.append('      replacement: "' + e.replace("\\", "\\\\") + '"')
    ut.append("  aliases: []")
    ut.append("  auto-suffix:")
    for tast, endelse in JAVELIN_AUTO_SUFFIX:
        ut.append(f'    - key: "{tast}"')
        ut.append(f'      suffix: "{{^{endelse}}}"')
    ut.append("  reverse-suffix: []")  # kreves av Firmware Builder på lim.au
    ut.append("  reverse-auto-suffix: []")
    return "\n".join(ut) + "\n"
