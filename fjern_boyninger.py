"""Fjerner bøyningsformer som Plover lager selv med Vipes stavingsregler.

Med reglene og ordlisten i Vipe (se ortografi.py) skriver Plover for eksempel
SOEUBLG/TPHE (sykkel + {^ene}) som «syklene» og SOEURBLG (sykkel + -R) som «sykler»,
uten at ordene står i ordboken. Dette skriptet finner oppføringer der Plover ville skrevet
nøyaktig det samme ordet uten oppføringen, og fjerner dem:

  - slaget er grunnordets slag + et endelsesslag fra Vipe ({^er}, {^ene}, {^te} ...), eller
  - siste slag er grunnordets siste slag + en endelsestast (-R, -G, -S, -N),
  - grunnordet står i en av ordbøkene, og reglene gir nøyaktig ordet.

Grunnord som andre ord trenger, blir alltid stående.

    python fjern_boyninger.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --ordliste norske_ord.txt -o norsk_ordbank.json

Uten -o skrives bare en rapport. Originalen får en sikkerhetskopi (.bak) hvis den skrives over.
Slagene som ble fjernet, lagres i <ordbok>_boyninger.json. Den skal IKKE inn i Plover, men appen
leser den, så den ikke foreslår slag som Plover allerede bruker til bøyninger (SOEURBLG = sykler).
Generatoren kan bruke den med --beskytt.
"""

import argparse
import json
import os
import re
import shutil

import generator as G
import ortografi as O

# Vipes endelsestaster (SUFFIX_KEYS), i den rekkefølgen Plover prøver dem. -D er ordet «de»,
# ikke en endelse, men Plover prøver den likevel, så den må med når vi oversetter som Plover.
ENDELSESTASTER = ("-R", "-G", "-S", "-D", "-N")
ENDELSE_RE = re.compile(r"\{\^([a-zæøå]+)\}")
# {:endelse:de:det}: limes bare på når det blir et ord, ellers skrives reserveordet (Vipes meta)
VILKAR_RE = re.compile(r"\{:endelse:([a-zæøå]+):?([^}]*)\}")
_FUNKSJONSORD = None


def funksjonsord():
    """Ord som aldri får en {:endelse:...} (uten_endelse.txt, samme som i Vipe)."""
    global _FUNKSJONSORD
    if _FUNKSJONSORD is None:
        sti = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uten_endelse.txt")
        try:
            with open(sti, encoding="utf-8") as f:
                _FUNKSJONSORD = {l.strip().lower() for l in f if l.strip() and not l.startswith("#")}
        except OSError:
            _FUNKSJONSORD = set()
    return _FUNKSJONSORD


def vilkar_endelse(forran, endelse):
    """Det Vipes {:endelse:...} gir etter ordet forran, eller None hvis reserveordet brukes."""
    if not forran or forran.lower() in funksjonsord():
        return None
    ny = O.add_suffix(forran, endelse)
    return ny if (ny in O.ORD or ny.lower() in O.ORD) else None
ORD_RE = re.compile(r"[A-Za-zÆØÅæøåÉéÜüÖöÄä]+")


def endelser(ordbok):
    """slag -> endelse for alle oppføringer som er endelser ({^er} eller {:endelse:a:alle})."""
    ut = {}
    for slag, tekst in ordbok.items():
        m = ENDELSE_RE.fullmatch(tekst) or VILKAR_RE.fullmatch(tekst)
        if m:
            ut[slag] = (m.group(1), bool(VILKAR_RE.fullmatch(tekst)))
    return ut


def _legg_til(forran, endelse_info):
    endelse, vilkar = endelse_info
    if vilkar:
        return vilkar_endelse(forran, endelse)
    return O.add_suffix(forran, endelse)


def plover_lager(slag, alle, endelse_slag, tastendelser):
    """Ordene Plover kan skrive for slaget når det ikke står i ordboken: [(ord, grunnslag)]."""
    deler = slag.split("/")
    ut = []
    # endelsen som eget slag (ett eller to slag til slutt)
    for i in range(max(1, len(deler) - 2), len(deler)):
        grunn, ende = "/".join(deler[:i]), "/".join(deler[i:])
        if ende in endelse_slag and grunn in alle and ORD_RE.fullmatch(alle[grunn]):
            laget = _legg_til(alle[grunn], endelse_slag[ende])
            if laget:
                ut.append((laget, grunn))
    # endelsestasten i siste slag
    siste = G.tolk_slag(deler[-1])
    if siste and len(siste) == 1:
        taster = siste[0]
        for tast, endelse in tastendelser.items():
            tsett = G.tolk_slag(tast)[0]
            if tsett <= taster and taster - tsett:
                grunn = "/".join(deler[:-1] + [G.slag_tekst(taster - tsett)])
                if grunn in alle and ORD_RE.fullmatch(alle[grunn]):
                    laget = _legg_til(alle[grunn], endelse)
                    if laget:
                        ut.append((laget, grunn))
    return ut


def _minus(slag, tast):
    """Slaget uten endelsestasten, eller None hvis tasten ikke er med (eller ingenting blir igjen)."""
    s = G.tolk_slag(slag)
    t = G.tolk_slag(tast)
    if not s or len(s) != 1 or not t or not (t[0] <= s[0]) or not (s[0] - t[0]):
        return None
    return G.slag_tekst(s[0] - t[0])


def oversett(slagliste, oppslag, tastoppslag, lengste):
    """Oversetter slag slik Plover gjør (plover.translation.Translator): først lengste treff over
    flere slag, så slaget alene, så med endelsestast. Returnerer teksten Plover skriver."""
    oversatt = []  # [(slag-liste, tekst)]
    for slag in slagliste:
        funnet = None
        # 1) lengre treff som tar med tidligere oversettelser (minst to slag)
        antall, start = 1, len(oversatt)
        for i in range(len(oversatt) - 1, -1, -1):
            antall += len(oversatt[i][0])
            if antall > lengste:
                break
            start = i
        for i in range(start, len(oversatt) + 1):
            alle_slag = [s for t in oversatt[i:] for s in t[0]] + [slag]
            if len(alle_slag) >= 2:
                tekst = oppslag.get("/".join(alle_slag))
                if tekst is not None:
                    funnet = (i, alle_slag, tekst)
                    break
        # 2) slaget alene
        if funnet is None and slag in oppslag:
            funnet = (len(oversatt), [slag], oppslag[slag])
        # 3) med endelsestast i siste slag
        if funnet is None:
            for i in range(start, len(oversatt) + 1):
                tidligere = [s for t in oversatt[i:] for s in t[0]]
                for tast, tilegg in tastoppslag:
                    rest = _minus(slag, tast)
                    if rest is None:
                        continue
                    tekst = oppslag.get("/".join(tidligere + [rest]))
                    if tekst is not None:
                        funnet = (i, tidligere + [slag], tekst + " " + tilegg)
                        break
                if funnet:
                    break
        if funnet is None:
            funnet = (len(oversatt), [slag], slag)
        i, s, tekst = funnet
        del oversatt[i:]
        oversatt.append((s, tekst))
    # formater: ord med mellomrom, {^endelse} limes på med stavingsreglene, og forstavelser
    # (medlems{^} eller {medlems^}) limes til ordet etter
    ord_ = []
    lim = False
    for _, tekst in oversatt:
        for del_ in tekst.split(" "):
            m = re.fullmatch(r"\{([^{}^]+)\^\}|([^{}]+)\{\^\}", del_)
            if m:
                fs = m.group(1) or m.group(2)
                if lim and ord_:
                    ord_[-1] += fs
                else:
                    ord_.append(fs)
                lim = True
                continue
            if lim and ord_ and not ENDELSE_RE.fullmatch(del_) and not VILKAR_RE.fullmatch(del_):
                ord_[-1] += del_
                lim = False
                continue
            lim = False
            m = ENDELSE_RE.fullmatch(del_)
            v = VILKAR_RE.fullmatch(del_)
            if m and ord_:
                ord_[-1] = O.add_suffix(ord_[-1], m.group(1))
            elif v:
                laget = vilkar_endelse(ord_[-1], v.group(1)) if ord_ else None
                if laget:
                    ord_[-1] = laget
                else:
                    ord_.append(v.group(2) or v.group(1))
            else:
                ord_.append(del_)
    return " ".join(ord_)


def finn_overflodige(ordbok, andre, runder=6):
    """Oppføringer i ordbok som Plover lager selv. Returnerer {slag: grunnslag}.
    Fjerner alle kandidater, oversetter slagene på nytt slik Plover gjør, og setter tilbake de
    som ikke blir riktige, helt til alt stemmer."""
    alle = {}
    for d in andre:
        for s, o in d.items():
            alle.setdefault(s, o)
    for s, o in ordbok.items():
        alle.setdefault(s, o)
    endelse_slag = {}
    for d in [ordbok] + list(andre):
        endelse_slag.update(endelser(d))
    tastendelser = {t: endelse_slag[t] for t in ENDELSESTASTER if t in endelse_slag}
    kandidater = {}
    for slag, ord_ in ordbok.items():
        if not ORD_RE.fullmatch(ord_) or alle.get(slag) != ord_:
            continue
        for laget, grunn in plover_lager(slag, alle, endelse_slag, tastendelser):
            if laget == ord_:
                kandidater[slag] = grunn
                break
    lengste = max((s.count("/") + 1 for s in alle), default=1)
    tastoppslag = [(t, alle[t]) for t in ENDELSESTASTER if t in alle]
    oppslag = dict(alle)
    for s in kandidater:
        del oppslag[s]
    for _ in range(runder):
        feil = [s for s in kandidater if oversett(s.split("/"), oppslag, tastoppslag, lengste) != ordbok[s]]
        if not feil:
            break
        for s in feil:
            oppslag[s] = ordbok[s]
            del kandidater[s]
    return kandidater


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordbok")
    ap.add_argument("--vipe", action="append", default=[], help="andre ordbøker Plover bruker (kan gjentas)")
    ap.add_argument("--ordliste", default=O.ORDLISTE_NAVN, help="norske_ord.txt (samme som i Vipe)")
    ap.add_argument("-o", "--ut", help="lagre den ryddede ordboken her")
    a = ap.parse_args()
    if not O.last_ordliste(a.ordliste):
        raise SystemExit(f"Fant ikke ordlisten {a.ordliste} (lag den med lag_ortografi_ordliste.py)")
    with open(a.ordbok, encoding="utf-8") as f:
        ordbok = json.load(f)
    andre = []
    for sti in a.vipe:
        with open(sti, encoding="utf-8") as f:
            andre.append(json.load(f))
    fjern = finn_overflodige(ordbok, andre)
    base = os.path.splitext(a.ut or a.ordbok)[0]
    rapport = base + "_boyninger_fjernet.txt"
    alle = {**{k: v for d in andre for k, v in d.items()}, **ordbok}
    with open(rapport, "w", encoding="utf-8") as f:
        f.write(f"{len(fjern)} av {len(ordbok)} oppføringer lages av Plover selv og er fjernet.\n"
                f"Format: slag  ord  (grunnord-slag = grunnord)\n\n")
        for s in sorted(fjern, key=lambda s: ordbok[s].lower()):
            f.write(f"{s:30} {ordbok[s]:25} ({fjern[s]} = {alle.get(fjern[s])})\n")
    # slagene er fortsatt «i bruk» (Plover lager ordene): appen og generatoren sjekker mot denne
    reservert = base + "_boyninger.json"
    with open(reservert, "w", encoding="utf-8") as f:
        json.dump({s: ordbok[s] for s in sorted(fjern)}, f, ensure_ascii=False, indent=0)
    print(f"{len(fjern)} av {len(ordbok)} oppføringer lages av Plover selv ({100 * len(fjern) / max(len(ordbok), 1):.1f} %).")
    print(f"Liste: {rapport}")
    print(f"Slagene som Plover bruker til bøyningene: {reservert} (ikke legg denne inn i Plover)")
    if a.ut:
        if os.path.abspath(a.ut) == os.path.abspath(a.ordbok) and not os.path.exists(a.ordbok + ".bak"):
            shutil.copyfile(a.ordbok, a.ordbok + ".bak")
        ny = {s: o for s, o in ordbok.items() if s not in fjern}
        with open(a.ut, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(ny.items())), f, ensure_ascii=False, indent=0)
        print(f"Skrev {len(ny)} oppføringer til {a.ut}")


if __name__ == "__main__":
    main()
