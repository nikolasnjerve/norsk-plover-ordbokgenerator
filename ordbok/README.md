# Ferdig ordbok

Ordboken laget av generatoren fra Norsk ordbank, klar til bruk i Plover sammen med Vipe.

- `norsk_ordbank.json`: selve ordboken. Legg den til i Plover under *Dictionaries → Add*.
- `norsk_ordbank_boyninger.json`: bøyninger som Plover lager selv med Vipes endelser. Den brukes
  av appen (slag som er opptatt) og trengs ikke i Plover.
- `briefs.txt`: briefene for de 20 000 vanligste ordene (lagt til ved siden av de vanlige slagene),
  med regelen hver brief følger.
- `norsk_ordbank_forstavelser.txt`: forstavelsene med binde-s og binde-e, og de sammensatte ordene
  som skrives med dem.

Javelin-versjonen ligger i Javelin-repoet (`Ordbøker/javelin_norsk_ordbank.json`).
