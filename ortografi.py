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
