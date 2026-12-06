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
    "lj": ["SKWR"],                  # uttales j: ljå = SKVRAU
    "c": ["KR"], "z": ["S", "STKPW"], "q": ["KW"], "x": ["KP"],
}

# Vokaler (tomler).
VOKALER = {
    "a": ["A"], "o": ["O"], "e": ["E"], "u": ["U"],   # ANTATT (enkeltvokaler = én tast)
    "i": ["EU"],           # *EU brukes når EU-slaget er opptatt (vil = WEUL, hvil = W*EUL)
    "y": ["OEU"],          # alternativ: -PBLG på høyre side (se Y_RESERVE)
    "å": ["AU"], "æ": ["AE"], "ø": ["OU"],
    "oo": ["O"],            # zoo = SO (én stavelse)
    "eu": ["AOU"],           # diftong som au: europa = AOU/RO/PA
    "oi": ["AOE"],           # diftong som oj: statoil
    "ei": ["AEU"], "ai": ["AOEU"], "au": ["AOU"], "øy": ["OEU"], "oj": ["AOE"],
}

# Bokstavgrupper uten automatisk konfliktløsning. Hvis et ord med en slik gruppe
# kolliderer med et annet ord, beholder det vanligste ordet slaget, og det andre
# havner under «Må løses manuelt» i rapporten i stedet for å få en reserve.
MANUELL_KONFLIKT = ["lm"]

# Bokstavkombinasjoner uten regel, som skrives manuelt (f.eks. i appen).
# Ord med disse havner under «Må skrives manuelt» i rapporten, gruppert etter kombinasjon.
MANUELLE_KOMBINASJONER = ["mp", "gn", "dj", "fn", "spj", "pn"]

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
    "aluminium": "AL/PHEUN/SKVRUPL",
}

# Reserve for y når OEU gir konflikt: vokalen skrives med -PBLG i stedet.
Y_RESERVE = "PBLG"

# Utlyd (høyre hånd).
UTLYD = {
    "f": ["F"], "r": ["R"], "p": ["P"], "b": ["B"], "l": ["L"], "g": ["G"],
    "t": ["T"], "s": ["S"], "d": ["D"], "n": ["Z"],
    "v": ["F"],            # ANTATT (som i engelsk Plover)
    "lp": ["*PL"],                # hjelp = SKVR*EPL, hjalp = SKVRA*PL
    "lj": ["PBLG"],               # som j: detalj = TKE/TAPBLG
    "lm": ["*PL"],                # film = TP*EUPL (konflikter løses manuelt, se MANUELL_KONFLIKT)
    "k": ["BG"], "m": ["PL"], "ng": ["PB"], "sj": ["RB"], "kj": ["FP"],
    "rv": ["FRB"], "nk": ["PBG", "FRPB"], "j": ["PBLG"],
    "sk": ["BGS"], "x": ["BGS"],  # sex = SEBGS (som seks)
    "nst": ["SZ"],  # som i Vipe: kunst = KUSN, gevinst = TKPVE/VEUSN
    "z": ["S"],                   # jazz = SKWRAS (som jass)
    "c": ["BG"],
}

# Utlyd sist i ordet (eller sist foran en endelse). Overstyrer UTLYD der.
# (ng skrives -PB både inni og sist i ordet, se UTLYD.)
UTLYD_ORDSLUTT = {
    "n": ["Z"],   # n-endelser skrives -N
}

# Endelser fra regnearket: førstevalg. Tastene legges i utlyden til stavelsen
# foran (spising -> SPEUSG). Ved konflikt prøves endelsen også som eget slag (SPEUS/-G).
ENDELSER = {
    "ksjon": "BGS",
    "sjon": "GS",
    "ing": "G",
}

# Endelser fra Plover Vipe (vipe_hoved-ordbok.json, {^...}-oppføringene). Brukes når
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


# «ing» inni ordet skrives med -G på slaget med konsonanten foran, uten vokal, og en binde-s
# kommer på samme slag: forsoningsdagen -> TP/SO/TPH-GS/TKAGN (som Vipe: beslutnings = PVE/SHRUT/TPH-GS).
ING_INNI = True

# Trykklette forstavelser med eget slag (førstevalg): for -> TP (forsoning -> TP/SO/...).
# Brukes når uttalefilen viser at forstavelsen er trykklett (for.so.ning, trykk 010), eller når
# ordet begynner med et slikt ord (forsoningsdagen -> forsoning). Former og forum får ikke TP.
FORSTAVELSER = {"for": "TP"}

# False: reglene fra regnearket er førstevalg, endelser og forstavelser fra Vipe er reserve.
# True: Vipe-formene konkurrerer fritt, og den korteste skrivemåten vinner (arbeidsplass -> ARBS/PHRAS).
VIPE_SOM_FORSTEVALG = False

# Forstavelser fra Plover Vipe (vipe_hoved-ordbok.json, {...^}- og ...{^}-oppføringene).
# Brukes når førstevalget er opptatt, sammen med endelsene og før *.
# Resten av ordet skrives etter reglene: arbeidsplass -> ARBS/PHRAS.
# Står det flere slag, prøves de i rekkefølge.
FORSTAVELSER_ALTERNATIV = {
    "anleggs": ["AN/HREGS"],
    "ansettelses": ["AN/SET/SES"],
    "ansvars": ["AN/SVARB", "AN/SVARS"],
    "arbeids": ["ARBS"],
    "arkiverings": ["ARBG/VE/R-GS"],
    "avdelings": ["AFD/HR-GS"],
    "barne": ["PVAR/TPHE"],
    "beredskaps": ["PVRED/SKAPS"],
    "beskyttelses": ["PVE/SHOEUT/SES", "PVE/SHOEUT/EL/SES"],
    "beslutnings": ["PVE/SHRUT/TPH-GS"],
    "bevissthets": ["PVE/VEUFT/HETS", "PVE/VEUTS/HETS"],
    "blandings": ["PVHRAN/-GS"],
    "draps": ["TKRAPS"],
    "døds": ["TKOUTS"],
    "eksponerings": ["EBGS/PO/TPHERGS", "EBGS/PO/TPH-RGS"],
    "endrings": ["EN/TKR-GS"],
    "erke": ["ERBG"],
    "etter": ["TR*"],
    "evaluerings": ["VAL/ERGS"],
    "farts": ["TPARTS"],
    "flerbruks": ["TPHRER/PVRUBGS"],
    "flervalgs": ["TPHRER/VALGS"],
    "forbrennings": ["TP/PVREN/-GS"],
    "forbruks": ["TPOR/PVRUBGS"],
    "forbunds": ["TP/PVUSN", "TPOR/PVUSN"],
    "fordøyelses": ["TPOR/TKOEUL/SES", "TPOR/TKOEU/EL/SES"],
    "forhandlings": ["TPOR/HAN/TKHR-GS"],
    "forhørs": ["TP/HOURS", "TPOR/HOURS"],
    "forsikrings": ["TPOR/SEUBG/R-GS"],
    "forsknings": ["TPORBGS/TPH-GS"],
    "frihets": ["TPREU/HETS"],
    "fylkes": ["TPOEUL/KES"],
    "gjen": ["SKVR*EN"],
    "handlings": ["HAN/TKHR-GS"],
    "heldags": ["HEL/TKA*GS"],
    "helhets": ["HEL/HETS"],
    "holdnings": ["HOLD/TPH-GS"],
    "hørings": ["HOURGS", "HOU/R-GS"],
    "il": ["*EUL"],
    "inne": ["*EUN/E"],
    "inntaks": ["EUN/TABGS"],
    "jordbruks": ["SKVROR/PVRUBGS"],
    "jule": ["SKVREUL"],
    "kjøps": ["KHOUPS"],
    "krigs": ["KREUGS"],
    "kryo": ["KR-PBLG/O"],
    "kunnskaps": ["KUN/SKAPS"],
    "kvalitets": ["KVAL/TETS"],
    "kvantums": ["KVAN/TUPLS"],
    "lagrings": ["HRAG/R-GS"],
    "lags": ["HRAGS"],
    "lagtings": ["HRAG/TEUPBS"],
    "lakse": ["HRABG/SE", "HRABGS/E"],
    "lamme": ["HRAPL/PHE"],
    "landbruks": ["HRAN/PVRUBGS"],
    "landevegs": ["HRAN/VEGS"],
    "landeveis": ["HRAN/VAEUS"],
    "landings": ["HRAN/-GS"],
    "landmålings": ["HRAN/PHAULGS", "HRAN/PHAU/HREUPBS"],
    "lands": ["HRASN"],
    "landskaps": ["HRAN/SKAPS"],
    "landslags": ["HRASN/HRAGS"],
    "langrenns": ["HRAPB/RESN"],
    "lanserings": ["HRAN/SE/R-GS"],
    "ledelses": ["HRED/SES"],
    "lednings": ["HRED/TPH-GS"],
    "leverings": ["HREF/R-GS"],
    "lærings": ["HRAERGS", "HRAE/R-GS"],
    "lønns": ["HROUSN"],
    "løsnings": ["HROUS/TPH-GS"],
    "mandags": ["PHAN/TKAGS"],
    "markeds": ["PHAR/KEFD"],
    "mis": ["PH*EUS"],
    "nyhets": ["TPHOEU/HETS"],
    "nærings": ["TPHAERGS", "TPHAE/R-GS"],
    "omsorgs": ["OPL/SORGS"],
    "oppdretts": ["OP/TKRETS"],
    "oppfølgings": ["OP/TPOUL/-GS"],
    "oppholds": ["OP/HOLS"],
    "opplærings": ["OP/HRAERGS"],
    "oppsamlings": ["OP/SAPL/HR-GS"],
    "organisasjons": ["ORGS"],
    "overgreps": ["OFR/TKPVREPS"],
    "parkerings": ["PARBG/R-GS"],
    "personlighets": ["PERB/HETS", "PERB/HREU/HETS"],
    "planleggings": ["PHRAN/HREG/-GS"],
    "profesjons": ["PROF/SHOSN"],
    "refleksjons": ["REF/HREBG/SHOSN", "RE/TPHREBG/SHOUSN"],
    "regions": ["REG/SKVROSN"],
    "rekrutterings": ["REBG/RUT/R-GS"],
    "renholds": ["REN/HOLS"],
    "restitusjons": ["RES/TEU/SHOSN"],
    "retnings": ["RET/TPH-GS"],
    "samordnings": ["SAPL/ORD/TPH-GS"],
    "selskaps": ["SEL/SKAPS"],
    "sikkerhets": ["SEUBG/HETS", "SEURBG/HETS"],
    "spesial": ["SPES/SKVRAL"],
    "stats": ["STATS"],
    "stillings": ["STEULGS", "STEUL/-GS"],
    "storhets": ["STOR/HETS"],
    "stortings": ["STOR/TEUPBS"],
    "styrings": ["STOEURGS", "STOEU/R-GS"],
    "taushets": ["TAOUS/HETS"],
    "tids": ["TEUTS"],
    "tilleggs": ["TEUL/HREGS"],
    "tilstands": ["TEUL/STASN"],
    "u": ["*U"],
    "ulykkes": ["U/HROEUBGS"],
    "undervisnings": ["URN/VEUS/TPH-GS"],
    "ute": ["*UT/E"],
    "utgangs": ["UT/TKPVAPBS"],
    "utvelgelses": ["UT/VELG/SES"],
    "utviklings": ["UT/VEUBG/HR-GS"],
    "veilednings": ["VAEU/HRED/TPH-GS"],
    "velferds": ["VEL/TPEFRD", "VEL/TPERD/-S"],
    "vurderings": ["VURD/R-GS"],
    "yrkes": ["OEURBGS", "KVR-RBGS"],
    "åpnings": ["AUP/TPH-GS"],
    "øvings": ["OUFGS", "OUF/-GS"],
}

# Vokaler som kan tas bort i forkortelser når stavelsen er trykklett etter uttalen
# (kapitalkravene -> KAP/TAL/KRA/VE/TPHE). e-stavelser kan alltid tas bort. Lange
# vokaler og diftonger (y, æ, ø, å, ei, au, øy) er ikke med: de er oftest ordstammer.
TRYKKLETTE_VOKALER = ["i", "a", "o", "u"]

# Dobbel konsonant (takk, katt) skrives som enkel. Konflikter (tak/takk) løses
# med ordfrekvens, og det sjeldneste ordet får * i siste stavelse.  (bekreftet)
# Er også *-varianten opptatt, får et ord med dobbel konsonant et ekstra slag
# med konsonanten på høyre side: vill = WEUL/-L.
DOBBEL_KONSONANT_SOM_ENKEL = True

VOKALBOKSTAVER = set("aeiouyæøå")

# Bokstavgrupper som ikke deles mellom to stavelser (mange -> MAPB/E, ikke MAN/GE).  # ANTATT
IKKE_DEL = ["ng", "sj", "kj", "tj"]  # skj kan deles s|kj når uttalen gjør det (utslipps.kjil.de)

# Plover-regelen for tasterekkefølgen (tasterekkefolge.py): to nabolyder kan bytte plass én gang
# per slag, og bare når det sparer et slag. Slag med større avvik velges bare når ingenting annet
# går, og står da i rapporten med merknaden «stort avvik fra tasterekkefølgen».
SJEKK_TASTEREKKEFOLGE = True
# Straff for hvert brudd på tasterekkefølgen i en konsonantgruppe (et ekstra slag koster 10).
# 8 gjør at en annen stavelsesdeling uten brudd velges når den gir like mange slag.
BRUDD_STRAFF = 8

# Trykksvak «el» i -else tas bort, og ordet skrives stamme + endelse (som i Vipe):
# ledelse = HRED/SE, ansettelse = AN/SET/SE, bankledelser = PVAFRPB/HRED/SER
ELSE_ENDELSER = {"elsene": "STPHE", "elsen": "SEN", "elser": "SER", "elses": "SES", "else": "SE"}

# Ord på -ere/-ering: stammen + endelsen som eget slag, så e-en faller bort og konsonanten blir i
# stammen (oppdatere = OP/TKAT/RE, parkerer = PARBG/RER, spillere = SPEUL/RE). Bare når det sparer slag.
ERE_VERB_ENDELSER = {"eringene": "R-G/TPHE", "eringer": "R-G/ER", "eringen": "R-GN", "eringa": "R-G/A",
                     "ering": "R-G", "erer": "RER", "ere": "RE"}
