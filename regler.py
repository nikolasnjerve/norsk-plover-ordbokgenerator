# -*- coding: utf-8 -*-
"""
Norske stenoregler (basert på Steno_bokstaver_norsk.xlsx).

Tastatur (fysisk):  venstre  S T K P V H R   |  A O * E U  |  høyre  F R P B L G T S D N
Ordboken skrives med V og N, slik Plover-systemet Vipe (plover_vipe) bruker dem.
Sett BRUK_NORSKE_TASTENAVN = False for å skrive W og Z i stedet
(standard engelsk Plover-system).

Tabellene under bruker de engelske navnene W og Z internt; V og N settes inn
når ordboken skrives.

Endre tabellene under for å justere teorien. Flere alternativer for samme
bokstav(er) er lov: generatoren prøver dem i rekkefølgen de står.
Merket med  # ANTATT  = ikke i regnearket, valgt av Claude.
"""

BRUK_NORSKE_TASTENAVN = True

VENSTRE_TASTER = "STKPWHR"
MIDT_TASTER = "AO*EU"
HOYRE_TASTER = "FRPBLGTSDZ"

# Forlyd (venstre hånd). Taster oppgis med engelske navn (W = V, Z = N).
FORLYD = {
    "s": ["S"], "t": ["T"], "k": ["K"], "p": ["P"], "v": ["W"], "h": ["H"], "r": ["R"],
    "d": ["TK"], "f": ["TP"], "g": ["TKPW"], "b": ["PW"], "m": ["PH"], "l": ["HR"],
    "n": ["TPH"], "w": ["SR"], "j": ["SKWR"], "y": ["KWR"],
    "tj": ["TH"], "kj": ["KH"], "sj": ["SH"], "skj": ["SH"], "stj": ["STH"], "bj": ["PWH"],
    "hv": ["W"],               # stum h: hva, hvil
    "fj": ["TPH", "STKPWR"],  # TPH viker for ord med n (se VIKEPLIKT), ellers STKPWR
    "gj": ["SKWR"], "hj": ["SKWR"],  # ANTATT (uttales j: gjennom, hjem)
    "c": ["KR"], "z": ["S", "STKPW"], "q": ["KW"], "x": ["KP"],
}

# Vokaler (tomler).
VOKALER = {
    "a": ["A"], "o": ["O"], "e": ["E"], "u": ["U"],   # ANTATT (enkeltvokaler = én tast)
    "i": ["EU"],           # *EU brukes når EU-slaget er opptatt (vil = WEUL, hvil = W*EUL)
    "y": ["OEU"],          # alternativ: -PBLG på høyre side (se Y_RESERVE)
    "å": ["AU"], "æ": ["AE"], "ø": ["OU"],
    "oo": ["O"],            # zoo = SO (én stavelse)
    "ei": ["AEU"], "ai": ["AOEU"], "au": ["AOU"], "øy": ["OEU"], "oj": ["AOE"],
}

# Vikeplikt (gjelder forlyd, venstre side): når disse bokstavene skrives med disse tastene, viker ordet for
# ethvert annet ord som har det samme slaget som førstevalg (uansett frekvens).
# Ordet går da videre til neste alternativ i tabellen.
VIKEPLIKT = [("fj", "TPH"), ("z", "S")]   # zoo = SO, eller STKPWO ved konflikt

# Uttale: ord som skrives etter uttale i stedet for stavemåte.
# Venstre side er ordet, høyre side er hvordan det uttales (skrevet på norsk).
UTTALE = {
    "quiz": "kvis",
}

# Faste slag (briefs): settes først og går foran alle genererte slag.
# Ordene tas med i ordboken selv om de ikke står i ordlisten.
FASTE_SLAG = {
    "i": "*EU",
}

# Reserve for y når OEU gir konflikt: vokalen skrives med -PBLG i stedet.
Y_RESERVE = "PBLG"

# Utlyd (høyre hånd).
UTLYD = {
    "f": ["F"], "r": ["R"], "p": ["P"], "b": ["B"], "l": ["L"], "g": ["G"],
    "t": ["T"], "s": ["S"], "d": ["D"], "n": ["Z"],
    "v": ["F"],            # ANTATT (som i engelsk Plover)
    "k": ["BG"], "m": ["PL"], "ng": ["PB"], "sj": ["RB"], "kj": ["FP"],
    "rv": ["FRB"], "nk": ["FRPB"], "j": ["PBLG"],
    "sk": ["BGS"], "x": ["BGS"],  # sex = SEBGS (som seks)
    "z": ["S"],                   # jazz = SKWRAS (som jass)
    "c": ["BG"],
}

# Endelser fra regnearket: førstevalg. Tastene legges i utlyden til stavelsen
# foran (spising -> SPEUSG). Ved konflikt prøves endelsen også som eget slag (SPEUS/-G).
ENDELSER = {
    "ksjon": "BGS",
    "sjon": "GS",
    "ing": "G",
}

# Endelser fra Plover Vipe (vipe_main.json, {^...}-oppføringene). Brukes når
# førstevalget er opptatt, før *. Endelser med bare høyre side kan også bakes inn
# i siste slag (lønner -> HROURN eller HROUN/-R).
ENDELSER_ALTERNATIV = {
    "er": "-R",
    "en": "-N",
    "et": "-T",
    "es": "-S",
    "ene": "TPHE",
    "ere": "RE",
    "est": "ST",
    "het": "H*ET",
    "isk": "*EUBGS",
    "ist": "*EUTS",
    "te": "T*E",
    "ing": "*EUPB",
}

# Dobbel konsonant (takk, katt) skrives som enkel. Konflikter (tak/takk) løses
# med ordfrekvens, og det sjeldneste ordet får * i siste stavelse.  (bekreftet)
# Er også *-varianten opptatt, får et ord med dobbel konsonant et ekstra slag
# med konsonanten på høyre side: vill = WEUL/-L.
DOBBEL_KONSONANT_SOM_ENKEL = True

VOKALBOKSTAVER = set("aeiouyæøå")

# Bokstavgrupper som ikke deles mellom to stavelser (mange -> MAPB/E, ikke MAN/GE).  # ANTATT
IKKE_DEL = ["ng", "skj", "sj", "kj", "tj"]
