"""Leser Ploverʼs slaglogg (strokes.log) og finner ord du skriver tungvint:
ord du bokstaverer, og ord du skriver med mange slag.

Plover skriver loggen når «Log strokes» og «Log translations» er slått på
(Konfigurer → Logging). Linjene ser slik ut:

    2026-12-02 21:54:01,123 Stroke(SOEU : ['S-', 'O-', 'E-', 'U-'])
    2026-12-02 21:54:01,124 Translation(('SOEU',) : "sy")
    2026-12-02 21:54:01,300 *Translation(('SOEU',) : "sy")
    2026-12-02 21:54:01,301 Translation(('SOEU', 'KEL') : "sykkel")

En linje som begynner med * betyr at en oversettelse ble tatt tilbake: enten fordi neste slag
gjorde den til et lengre ord, eller fordi du rettet med stjernetasten (*Stroke).
"""

import os
import re
from collections import Counter, defaultdict

_TRANSLATION = re.compile(r"(\*?)Translation\(\((.*?)\) : (None|\"(.*)\")\)\s*$")
_STROKE = re.compile(r"(\*?)Stroke\(")
_SLAG = re.compile(r"'((?:[^'\\]|\\.)*)'")
# bokstavering: {&a}, {>}{&a}, {&A}, {>}{&æ} ...
_BOKSTAV = re.compile(r"^(?:\{>\})?\{&([^{}]+)\}$")
_ORD = re.compile(r"^[A-Za-zÆØÅæøåÉéÜüÖöÄä][A-Za-zÆØÅæøåÉéÜüÖöÄä'-]*$")


def standard_mapper():
    """Mapper der Plover vanligvis ligger (strokes.log ligger der)."""
    ut = []
    lokal = os.environ.get("LOCALAPPDATA")
    if lokal:
        ut.append(os.path.join(lokal, "plover", "plover"))
    hjem = os.path.expanduser("~")
    ut += [os.path.join(hjem, "AppData", "Local", "plover", "plover"),
           os.path.join(hjem, "Library", "Application Support", "plover"),
           os.path.join(hjem, ".config", "plover")]
    return [m for m in dict.fromkeys(ut) if os.path.isdir(m)]


def les_logg(linjer):
    """Spiller av loggen og returnerer (oversettelser som ble stående, rettet).
    oversettelser: liste av (slag-tuppel, tekst eller None).
    rettet: Counter med tekst som ble tatt bort med stjernetasten."""
    stabel = []
    rettet = Counter()
    retting = False  # siste slag var en retting (*Stroke)
    for linje in linjer:
        m = _STROKE.search(linje)
        if m and "Translation(" not in linje:
            retting = bool(m.group(1))
            continue
        m = _TRANSLATION.search(linje)
        if not m:
            continue
        angre, slag_tekst, _, tekst = m.groups()
        slag = tuple(_SLAG.findall(slag_tekst))
        if tekst is not None:
            tekst = tekst.replace('\\"', '"')
        if angre:
            # ta bort siste like oversettelse (den som ble angret)
            for i in range(len(stabel) - 1, max(len(stabel) - 50, -1), -1):
                if stabel[i] == (slag, tekst):
                    del stabel[i]
                    break
            if retting and tekst:
                rettet[tekst.lower()] += 1
        else:
            stabel.append((slag, tekst))
    return stabel, rettet


def tungvinte_ord(linjer, min_slag=3):
    """Finner ord som er bokstavert, eller skrevet med min_slag slag eller flere.
    Returnerer dict: ord -> {"ganger", "bokstavert", "slag": Counter(slagtekst), "rettet"}."""
    stabel, rettet = les_logg(linjer)
    ut = defaultdict(lambda: {"ganger": 0, "bokstavert": 0, "slag": Counter(), "rettet": 0})

    bokstaver, slag_bokstaver = [], []

    def avslutt_bokstavering():
        if len(bokstaver) >= 2:
            ord_ = "".join(bokstaver).lower()
            if _ORD.match(ord_):
                ut[ord_]["ganger"] += 1
                ut[ord_]["bokstavert"] += 1
        bokstaver.clear()
        slag_bokstaver.clear()

    for slag, tekst in stabel:
        m = _BOKSTAV.match(tekst or "")
        if m and len(m.group(1)) == 1:
            bokstaver.append(m.group(1))
            slag_bokstaver.append(slag)
            continue
        avslutt_bokstavering()
        if tekst and len(slag) >= min_slag:
            ren = tekst.strip()
            if _ORD.match(ren):
                ord_ = ren.lower()
                ut[ord_]["ganger"] += 1
                ut[ord_]["slag"]["/".join(slag)] += 1
    avslutt_bokstavering()
    for ord_, n in rettet.items():
        if ord_ in ut:
            ut[ord_]["rettet"] = n
    return dict(ut)


def les_filer(stier):
    """Leser loggfilene i rekkefølge (eldste først: strokes.log.2, .1, så strokes.log)."""
    def alder(sti):
        slutt = sti.rsplit(".", 1)[-1]
        return -int(slutt) if slutt.isdigit() else 0
    linjer = []
    for sti in sorted(stier, key=alder):
        with open(sti, encoding="utf-8", errors="replace") as f:
            linjer.extend(f)
    return linjer
