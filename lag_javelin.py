"""Lager ordbøker og stavingsregler for Javelin (stenofastvare) fra Plover-oppsettet.

Javelin bruker ikke Plover-tillegg, så tre ting må gjøres annerledes:

1. Stavingsreglene står i systemfila (orthography-delen). Ordlisten i fastvaren er engelsk,
   så Javelin får egne regler som er sikre uten norsk ordliste (ortografi.JAVELIN_RULES).
2. Vipes endelser som også er ord ({:endelse:de:det}) finnes ikke i Javelin. De blir vanlige
   endelser ({^de}); skriv ordene med de andre slagene (det = TK, alle = AEL, ta = TA, sted = STED).
3. Ordboken får tilbake bøyningene som Plover lager selv, men som Javelin-reglene ikke klarer.
   Bare bøyninger Javelin skriver riktig selv, tas ut.

    python lag_javelin.py --vipe vipe_hoved-ordbok.json --ordbok norsk_ordbank.json \\
        --boyninger norsk_ordbank_boyninger.json --system "norsk javelin systemfil.yaml" -o javelin

Lager i mappen -o: javelin_vipe_hoved-ordbok.json, javelin_norsk_ordbank.json og en liste over det som er
tatt ut. Med --system skrives orthography-delen i systemfila om (en .bak-kopi lages først).
"""

import argparse
import json
import os
import re
import shutil

import fjern_boyninger as FB
import ortografi as O

VILKAR_RE = re.compile(r"\{:endelse:([a-zæøå]+):?[^}]*\}")


def javelin_vipe(vipe):
    """{:endelse:de:det} -> {^de}; alt annet som før."""
    ut, endret = {}, []
    for slag, tekst in vipe.items():
        m = VILKAR_RE.fullmatch(tekst)
        if m:
            ut[slag] = "{^" + m.group(1) + "}"
            endret.append((slag, tekst, ut[slag]))
        else:
            ut[slag] = tekst
    return ut, endret


def bytt_orthography(sti):
    """Skriver om orthography-delen (til slutten av fila) i en Javelin-systemfil."""
    with open(sti, encoding="utf-8") as f:
        tekst = f.read()
    i = tekst.find("\northography:")
    if i < 0:
        ny = tekst.rstrip("\n") + "\n" + O.javelin_yaml()
    else:
        ny = tekst[:i + 1] + O.javelin_yaml()
    if not os.path.exists(sti + ".bak"):
        shutil.copyfile(sti, sti + ".bak")
    with open(sti, "w", encoding="utf-8", newline="\n") as f:
        f.write(ny)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vipe", required=True, help="vipe_hoved-ordbok.json")
    ap.add_argument("--ordbok", required=True, help="norsk_ordbank.json")
    ap.add_argument("--boyninger", help="norsk_ordbank_boyninger.json (bøyningene Plover lager selv)")
    ap.add_argument("--engelsk", help="american_english_words.txt (Javelins innebygde ordliste)")
    ap.add_argument("--system", help="Javelin-systemfil (.yaml) som skal få de nye reglene")
    ap.add_argument("-o", "--ut", default="javelin")
    a = ap.parse_args()
    O.last_engelsk(a.engelsk)
    os.makedirs(a.ut, exist_ok=True)

    with open(a.vipe, encoding="utf-8") as f:
        vipe, endret = javelin_vipe(json.load(f))
    with open(os.path.join(a.ut, "javelin_vipe_hoved-ordbok.json"), "w", encoding="utf-8") as f:
        json.dump(vipe, f, ensure_ascii=False, indent=0)

    with open(a.ordbok, encoding="utf-8") as f:
        ordbok = json.load(f)
    if a.boyninger:
        with open(a.boyninger, encoding="utf-8") as f:
            for slag, ord_ in json.load(f).items():
                ordbok.setdefault(slag, ord_)
    hele = len(ordbok)

    # Fjern bøyninger slik Javelin ville skrevet dem: Javelin-reglene og Javelins endelsestaster
    FB.ENDELSESTASTER = tuple(t for t, _ in O.JAVELIN_AUTO_SUFFIX)
    O.add_suffix = O.javelin_add_suffix
    fjern = FB.finn_overflodige(ordbok, [vipe])
    ny = {s: o for s, o in ordbok.items() if s not in fjern}
    with open(os.path.join(a.ut, "javelin_norsk_ordbank.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(ny.items())), f, ensure_ascii=False, indent=0)
    with open(os.path.join(a.ut, "javelin_boyninger_fjernet.txt"), "w", encoding="utf-8") as f:
        f.write(f"{len(fjern)} av {hele} oppføringer skriver Javelin selv med reglene i systemfila.\n\n")
        for s in sorted(fjern, key=lambda s: ordbok[s].lower()):
            f.write(f"{s:30} {ordbok[s]}\n")
    with open(os.path.join(a.ut, "javelin_orthography.yaml"), "w", encoding="utf-8", newline="\n") as f:
        f.write(O.javelin_yaml())
    if a.system:
        bytt_orthography(a.system)

    print(f"javelin_vipe_hoved-ordbok.json: {len(vipe)} oppføringer, {len(endret)} endelser gjort om: "
          + ", ".join(f"{s} = {n}" for s, _, n in endret))
    print(f"javelin_norsk_ordbank.json: {len(ny)} oppføringer ({len(fjern)} bøyninger skriver Javelin selv, "
          f"{hele - len(ny) - 0} tatt ut av {hele})")


if __name__ == "__main__":
    main()
