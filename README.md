# norsk-plover ordbokgenerator

En generator som lager en norsk stenoordbok for [Plover](https://www.openstenoproject.org/plover/).
Den deler hvert ord i stavelser og gjør dem om til stenoslag etter reglene i `regler.py`.

## Bruk

Krever Python 3.9 eller nyere. Ingen andre pakker er nødvendige.

```
python3 generator.py ordliste.txt norsk.json
```

- `ordliste.txt`: ett ord per linje med de vanligste først, eller `ord antall` per linje.
- `norsk.json`: ordboken. Legg den til i Plover under *Dictionaries → Add*.
- `norsk_rapport.txt`: ord som fikk et annet slag på grunn av konflikt, eller som bør sjekkes.

`testord.txt` er en liten testliste med vanlige ord.

## Lage ordboken fra Norsk ordbank

1. Sett sammen ordlisten fra frekvenslisten (arket «frekvens …» i `ordlister.xlsx`), lemmalisten
   og eventuelt fullformslisten (alle bøyningsformer) fra Norsk ordbank:
   ```
   python lag_ordliste.py ordlister.xlsx lemma.txt ordliste.txt --fullform fullformsliste.txt --utelat engelske_ord.txt --utelat nynorske_ord.txt --utelat gamle_og_dialektord.txt --utelat utenlandske_stavemaater.txt --frekvens 1gram_nob_abc.srt --min-frekvens 20
   ```
   Rekkefølgen: ordene i frekvenslisten, så bøyningsformene av disse, så resten av ordbanken
   (hver grunnform fulgt av sine bøyningsformer). Uten `--fullform` blir det bare grunnformer.
   `engelske_ord.txt`, `nynorske_ord.txt` og `gamle_og_dialektord.txt` er engelske, nynorske, gamle og
   dialektale ord fra frekvenslisten som ikke skal med (the, you …; ikkje, kva …; paa, efter, ka …).
   `--frekvens` tar bort ord som er brukt færre enn 20 ganger (alle bøyningsformer regnet sammen) i
   Språkbankens «N-gram – bokmål» (`1gram_nob_abc.zip`, 1,175 milliarder ord avistekst, CC0).
   Engelske ord som er godkjent i norsk (weekend, sorry, team), står i Norsk ordbank og er med.
2. Lag ordboken med Vipe beskyttet, så ingen av slagene dine overskrives:
   ```
   python generator.py ordliste.txt norsk_ordbank.json --beskytt vipe_hoved-ordbok.json
   ```
3. Forkort ord med mer enn 4 slag. Med `--erstatt` fjernes de gamle slagene der det finnes en
   forkortelse; uten blir forkortelsene lagt til ved siden av:
   ```
   python legg_til_forkortelser.py norsk_ordbank.json ordliste.txt --beskytt vipe_hoved-ordbok.json --uttale uttale_nb.tsv --erstatt
   ```
4. Legg `norsk_ordbank.json` i Plover **under** `vipe_hoved-ordbok.json`, eller slå den sammen med Vipe-ordboken (slik den nyeste Vipe-versjonen er).

## Skrive etter uttale (NB Uttale)

Med uttaleleksikonet [NB Uttale](https://www.nb.no/sprakbanken/ressurskatalog/oai-nb-no-sbr-79/)
fra Språkbanken (CC0) skrives ordene etter uttalen i stedet for bare stavemåten:

- **Stavelser:** stavelsesgrensene følger uttalen (museum `PHU/SE/UPL`, ikke diftong).
- **Stumme bokstaver fjernes:** godt `TKPVOT`, billige `PVEU/HREU/E`, vanlig `VAN/HREU`, hva `VA`.
- **-eren uttales -ern:** sommeren `SO/PHERN`, vinteren `VEUN/TERN`.
- **eu og oi er diftonger:** europa `AOU/RO/PA` (eu = au), statoil (oi = oj).
- **Trykk** per stavelse lagres også, og brukes til forkortelser (se under).
- **Lånord** skrives som de uttales når stavemåten ikke er norsk: journalist `SHOR/TPHA/HREUTS`,
  rock `ROBG`, chips → kjips. Bokstavene c, z, q og x følger fortsatt reglene dine.

Slik lager du uttalefilen (`e_written_pronunciation_lexicon.csv` ligger i `nb_uttale_leksika.zip`):
```
python lag_uttale.py e_written_pronunciation_lexicon.csv uttale_nb.tsv
python generator.py ordliste.txt norsk_ordbank.json --beskytt vipe_hoved-ordbok.json --uttale uttale_nb.tsv
```
Appen bruker `uttale_nb.tsv` automatisk når den ligger i samme mappe. Ord du har lagt i `UTTALE`
i `regler.py`, går foran uttalefilen.

## App for egne ord

Dobbeltklikk på `ordbok_app.pyw` (eller kjør `python ordbok_app.pyw`). Den trenger ingen ekstra pakker.

- Skriv et ord, så viser appen forslag fra reglene og om slaget er ledig.
- Du kan velge et forslag eller skrive slaget selv, med V/N eller W/Z og gjerne bindestreker mellom tastene (`VEU-L/-L`, `S-T-H`).
- Ordene lagres i `egne_ord.json`. Appen sjekker konflikter mot `norsk_ordbank.json` (eller `norsk.json`) og `vipe_hoved-ordbok.json`.
- **Legg til flere ord** (knappen, *Fil*-menyen eller Ctrl+L): lim inn en liste med ord, trykk
  *Vis forslag*, og se slagene i en tabell. Ord som finnes fra før hoppes over, konflikter løses i
  rekkefølgen du limte inn, og ord uten regel (kamp, gni) eller med konflikt kan du gi eget slag
  ved å dobbeltklikke. Mellomrom slår av og på om et ord tas med. *Legg til* legger alle valgte
  ord inn samtidig.
- **Forkortelser:** under de vanlige forslagene viser appen kortere slag:
  1. stammen + en eksisterende endelse: potetene `PO/TET/TPHE`, bilen `PVEULN`. Finnes stammen i
     ordbøkene dine, brukes slaget derfra (telefonene `TEL/TPHE`, siden telefon er `TEL` i Vipe);
  2. trykklette stavelser tatt bort, med konsonantene flyttet til stavelsen foran (bare når de kan
     skrives i rekkefølge: utslippskilde blir ikke `*UPLTS/...`): badeball
     `PVA/TKE/PVAL` → `PVAD/PVAL`. e-stavelser tas alltid med; i, a, o og u (`TRYKKLETTE_VOKALER`
     i `regler.py`) når uttalefilen sier at stavelsen er trykklett: kapitalkravene
     `KAP/TAL/KRA/VE/TPHE`, terroristiske `TER/REU/STEU/SKE`. Lange vokaler og diftonger tas
     ikke bort, fordi de oftest er ordstammer.
  Opptatte slag vises i grått, og appen viser om delene er egne ord hver for seg (bad + ball).
  I *Legg til flere ord* gir **Forkort valgte** de valgte ordene den første ledige forkortelsen.
- **Gå gjennom en ordbok:** *Fil → Gå gjennom en ordbok (JSON) og endre slag…* åpner en hvilken
  som helst Plover-ordbok (for eksempel `norsk_ordbank.json`). Søk etter ord eller slag,
  dobbeltklikk et ord, endre slaget og trykk *Lagre endring*. Kryss av for *Vis også
  hovedordboken* for å se ord fra de andre ordbøkene (Vipe); endrer du et av dem, spør appen om
  slaget skal endres i den ordboken (lagres med en gang, med `.bak`) eller legges i ordboken du har
  åpnet. Etter hver endring tilbyr appen å bruke slaget i sammensatte ord (se under). Trykk Ctrl+S
  for å lagre ordboken du har åpnet; første gang lages en `.bak`-kopi.
- *Fil → Importer ordliste…* legger til mange ord fra en tekstfil med første ledige slag.
- **Bruk slaget i sammensatte ord:** gir du et ord et annet slag enn reglene foreslår (for
  eksempel sykkel `SOEUBLG` i stedet for `SOEU/KEL`), spør appen om slaget skal brukes i alle ord
  som inneholder ordet. Du får en liste med nåværende og nytt slag (bysykkel `PVOEU/SOEUBLG`,
  sykkelen `SOEUBLGN`), og kolonnen *Slag* viser om ordet får færre (−) eller flere (+) slag.
  - Bare ordene du krysser av, blir endret; resten blir som de er. Klikk i boksen eller trykk
    mellomrom. *Velg alle*, *Velg ingen* og *Velg dem som blir kortere* krysser av flere på en gang.
  - *Endre alle* endrer alle ordene, også dem fra Vipe, etter at du har bekreftet.
  - **Stammeformer:** når e-en faller bort i bøyning (sykkel → sykler, syklist), foreslår appen
    stammen (`sykl`) i feltet øverst, så de ordene også kommer med. Du kan skrive flere former
    skilt med komma og trykke *Finn på nytt*. Sjekk listen: stammen kan treffe andre ord (syklus).
    Stammeformene brukes bare der og da; selve ordet (sykkel) lagres som regel i `ledd_slag.json`,
    så generatoren bruker den også neste gang ordboken lages.
  - Du kan også starte det fra *Fil → Bruk slaget i sammensatte ord…*. Appen leter i
    `norsk_ordbank.json` (eller `norsk.json`) og `vipe_hoved-ordbok.json` i samme mappe, eller ordbøkene du
    velger i *Fil → Velg ordbøker*.
- Appen husker ordbøkene du velger i *Fil → Velg ordbøker* (i `innstillinger.json`).
- **Angre (Ctrl+Z eller *Rediger → Angre*):** angrer de siste endringene én om gangen (opptil 50):
  nye ord, endrede og slettede slag, import, endringer i sammensatte ord og endringer i andre
  ordbøker (som Vipe). Ordbøker som allerede var lagret, lagres på nytt slik de var, og regelen i
  `ledd_slag.json` tas også tilbake. Store endringer spør først.
- **Finn tungvinte ord i Plover-loggen (*Verktøy*-menyen):** leser Ploverʼs `strokes.log` og viser
  ordene du bokstaverer eller skriver med mange slag, sortert etter hvor mange slag du kan spare.
  Slå på logging i Plover først: *Konfigurer → Logging*, kryss av for *Log strokes* og
  *Log translations*. På Windows ligger loggen i `%LOCALAPPDATA%\plover\plover` (velg gjerne også
  `strokes.log.1` osv.). For hvert ord ser du hvordan du skrev det, slaget det har nå og et kortere
  ledig slag. «finnes: …» betyr at ordet allerede har et kortere slag du kan lære deg. Dobbeltklikk
  et ord for å se alle forslagene i hovedvinduet, eller velg ord og trykk *Legg til forslagene* for å
  legge dem inn som et ekstra slag (det gamle slaget virker fortsatt).

Legg til `egne_ord.json` i Plover og plasser den **øverst**, så går dine egne ord foran de genererte.

## Forstavelsen for, -ing og sj

- **for → `TP`**, først i ordet og først i et ledd (forsoningsforsøk `TP/SO/TPH-GS/TP/SOUBG`), når
  for er en forstavelse: trykklett i uttalefilen (for.an.dring, 010) eller resten er et ord
  (forsøk, forsvar). Begynner resten med vokal, blir `TP` forlyd i neste slag: forandring
  `TPAN/TKR-G`, foreldre `TPEL/TKRE`. Det er ingen unntak, men slag som ville gitt et vanlig
  ordpar, brukes ikke: former blir ikke `TP/PHER`, fordi det er «for mer» (se `frasekonflikter.py`).
  Står i `FORSTAVELSER` i `regler.py`.
- **-ing → konsonant + `-G`**, uten vokal, i alle stavelser (ring `R-G`, regning `REG/TPH-G`).
  En binde-s kommer på samme slag, som i Vipe (beslutnings `PVE/SHRUT/TPH-GS`):
  forsoningsdagen `TP/SO/TPH-GS/TKAGN`. Etter én konsonant kan -ing fortsatt bakes inn i slaget
  foran (spising `SPEUGS`), men ikke etter flere (forandring). `ING_INNI` i `regler.py`.
- **k som uttales kj → `KH`**: uttalefila skriver kilde som kjil.de, så kilde blir `KHEUL/TKE` og
  utslippskilde `UT/SHREUPS/KHEUL/TKE`. s og kj kan deles mellom to stavelser når uttalen gjør det.
- **sj → `-RB`**: sj står aldri foran en annen konsonant i forlyden, så hasjrøyker blir
  `HARB/ROEURBG` (som hasj `HARB`), ikke `HA/SHROEU/KER`.
- `bruk_nye_regler.py` gir ordene i en ferdig ordbok nye slag etter slike regelendringer (bare
  når det ikke gir flere slag og slaget er ledig), og bøyninger følger grunnordet
  (forsoningsdag + -en = `.../TKAGN`). Kjør `fjern_boyninger.py` etterpå.
  Med `--omskriv --behold-gamle` skrives de eksisterende slagene om i stedet (`EUPB` → `-G`,
  `TPOR` → `TP`), og det nye slaget legges til ved siden av det gamle. Det er brukt på Vipe.

## Bøyninger med Vipes stavingsregler

Vipe har stavingsregler og en norsk ordliste (`norske_ord.txt`), så Plover limer endelser riktig
på ordet foran: sykkel + `{^er}` = sykler, problem + `{^et}` = problemet, gå + `{^er}` = går,
vakker + `{^ere}` = vakrere. Endelsen kan skrives som eget slag (`SOEUBLG/TPHE` = syklene) eller
med en endelsestast i samme slag (`SOEURBLG` = sykler: -R = er, -G = ing, -S = es, -N = en).
Reglene står i `ortografi.py` (samme som i Vipe) og ga riktig form for 97 % av bøyningsformene i
Norsk ordbank (95 % vektet etter bruk); uregelmessige ord (ha → hadde) står i ordboken.

`TPHE` ({^ene}) velger selv mellom -ene og -ende ut fra ordet: bil → bilene, les/lese → lesende,
sykkel → syklene. Er begge ekte ord (tid: tidene/tidende), vinner det vanligste; vanlige unntak
står i ordboken (Vipe har `TEUD/TPHE` = tidene). `TPH*E` gir alltid -ende.

Endelser som også er ord: `T` = {^t} eller «ta», `TKE` = {^de} eller «det», `STE` = {^ste} eller
«sted», `A` = {^a} eller «alle». Vipe limer endelsen på bare når det blir et ord i ordlisten
(stor + T = stort, leve + TKE = levde, jente + A = jenta). Ellers skrives ordet: er + TKE = er det.
Etter vanlige funksjonsord og hjelpeverb (`uten_endelse.txt`) skrives alltid ordet: har + TKE =
har det, kan + T = kan ta.

- `lag_ortografi_ordliste.py` lager `norske_ord.txt` fra Norsk ordbank og Språkbankens N-gram.
- `fjern_boyninger.py` tar ut oppføringer Plover lager selv (19 % av `norsk_ordbank.json`). Den
  oversetter slagene slik Plover gjør og tar bare ut det som blir nøyaktig likt. Slagene lagres i
  `<ordbok>_boyninger.json` ved siden av ordboken. Den fila skal *ikke* inn i Plover, men appen
  leser den, så den ikke foreslår slag Plover bruker til bøyninger.

      python fjern_boyninger.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json -o norsk_ordbank.json

- `generator.py ... --uten-boyninger vipe_hoved-ordbok.json` gjør det samme når ordboken lages.
- `frasekonflikter.py` gir nye slag til ord som ville skjult et ordpar: står «ode» på `O/TKE`, kan
  du aldri skrive «og det». Slike ord får første ledige slag fra reglene eller * i siste slag
  (`O/TKE` → `OD/E`). Appen foreslår heller ikke slike slag.

      python frasekonflikter.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --uttale uttale_nb.tsv -o norsk_ordbank.json

  Med `--tale tale_no_50k.txt` sjekkes også ordpar i daglig tale. Plover velger alltid det lengste
  oppslaget, så `TKU/HRES` = dulles gjør at «du leste» (`TKU` + `HRES/TE`) blir «dulles te». Et ord
  må vike når det skjuler et ordpar der ord 1 er blant de 1000 vanligste ordene i tale og ord 2 blant
  de 10 000 vanligste (`--tale-ord1`, `--tale-ord2`), og ordet selv ikke er blant de 10 000 vanligste.
  Det gjelder både når ord 2 står helt i oppslaget (`VEU/KE` = vikke skjuler «vi ikke») og når
  oppslaget slutter med begynnelsen av ord 2 (dulles). Sammensetninger (også, etterpå) og vanlige ord
  beholdes. Ord med eget slag i Vipe-ordboken endres ikke; de står ikke i rapporten.

      python frasekonflikter.py norsk_ordbank.json --vipe vipe_hoved-ordbok.json --uttale uttale_nb.tsv --tale tale_no_50k.txt -o norsk_ordbank.json

  `tale_no_50k.txt` er de 50 000 vanligste ordene i norske undertekster fra OpenSubtitles 2018
  ([FrequencyWords](https://github.com/hermitdave/FrequencyWords), Hermit Dave, CC BY-SA 4.0).
  Undertekster ligger nærmere samtale enn avistekst, så lista brukes som mål på daglig tale.
- `utenlandske_stavemaater.txt`: utenlandske stavemåter som tok slaget fra et vanligere norsk ord.
  Generatoren skriver etter uttalen, så «doctor» og «doktor» fikk samme slag (`TKOBG/TOR`), og fordi
  doktor har en egen forkortelse i Vipe, gikk slaget til doctor. Ordene i lista utelates
  (`lag_ordliste.py --utelat`), og det norske ordet får slaget. Vanlige lånord (hacker, jazz, rock,
  quiz, machete) står ikke i lista: de beholdes når de er vanligere i tale enn den norske formen.

## Forstavelser for sammensatte ord (binde-s og binde-e)

`lag_forstavelser.py` lager oppføringer som limer neste ord på, for forledd som står i minst fem
sammensatte ord: `PHED/HREPLS` = `medlems{^}`, så `PHED/HREPLS/TAL` = medlemstall, og
`TPU/TKPVHRE` = `fugle{^}`. Slaget for binde-s er forleddets slag med `-S`. Leddanalysen i Norsk
ordbank avgjør hva som er et sammensatt ord (asfaltering er ikke asfalt + e + ring). Sammensatte
ord som da skrives likt som forstavelse + ord, tas ut av ordboka (sjekket i Plover).

Sammensatte ord uten binde-s/e (sykkelhjelm) skrives fortsatt med egne oppføringer, fordi
forleddet (sykkel) også er et eget ord.

## Sammensatte ord og trykksvak -el

**Sammensatte ord skrives ledd for ledd.** Konsonantene blir i leddet de hører til, så slagskillet
går mellom leddene: *bankledelser* = bank + ledelser = PVAFRPB/HRED/SER, ikke PVAN/KHRE/TKEL/SER.
Leddet skrives slik det står i ordboka di (eller etter reglene), og binde-s bakes inn i forleddet
(medlems = PHEPL/HREPLS). Ledddelingen kommer fra Norsk ordbanks leddanalyse, laget med:

```
python lag_ledd.py leddanalyse.txt fullformsliste.txt
```

Det gir `leddeling.tsv`, som lastes sammen med `uttale_nb.tsv`. Uten den gjetter generatoren
leddene ut fra ord den kjenner. Når neste ledd begynner med vokal (ka.rak.ter), gjelder uttalen.

**Trykksvak -el i -else tas bort** (som i Vipe): ordet skrives stammen + SE, SEN, SER, STPHE
eller SES. *Ledelse* = HRED/SE, *ansettelse* = AN/SET/SE, *anmeldelsene* = AN/PHEL/STPHE.
Endelsene står i `ELSE_ENDELSER` i `regler.py`.

**Ord på -ere og -ering skrives stamme + endelse** (opp.da.te.re, spil.le.re):
*oppdatere* = OP/TKAT/RE, *parkerer* = PARBG/RER, *monteringen* = PHOTN/R-GN. Bare når det sparer
slag, og hvert slag i stammen må ha vokal (*spillere* = SPEUL/RE). Endelsene står i `ERE_VERB_ENDELSER`.

## Tasterekkefølgen

Generatoren følger Plover-teoriens regel for å bytte om på tastene (*inversion*): to lyder som står
ved siden av hverandre i ordet, kan bytte plass **én gang per slag**, og bare når det gjør at ordet
får plass i **færre slag**. Da kan man gjette seg fram til slaget ut fra reglene.

- Flere bytter i samme slag, en lyd som hopper over flere andre (orkester blir ikke OR/KERTS), eller en
  tast lagt inni en annen akkord (n = TPH med K midt inni) regnes som **stort avvik**. Slike slag velges
  bare når ingenting annet går, og står i rapporten med merknaden «stort avvik fra tasterekkefølgen».
- Et bytte som ikke sparer et slag, havner bak et like kort slag uten bytte («unødvendig bytte»).
- Stavelsesdelingen prøver delinger nær uttalen før den gir opp (investering = EUN/VE/STE/R-G, ikke EU/TPVHE/...).
- * som skiller ord, står alltid i siste stavelse (EFL/*N, ikke *EFL/-N), så Plovers {*} kan sette den på i ettertid.
- Vipes egne akkorder regnes som lovlige: kn = TKPH, mj = SKPVHR, lk = -BLG og nst = -SN (kunst = KUSN).

Sjekken ligger i `tasterekkefolge.py` og brukes av `generator.py`, forkortelsene i appen og
`lag_forstavelser.py`. Den kan også kjøres alene på en ferdig ordbok:

```
python tasterekkefolge.py norsk_ordbank.json
```

Det gir `norsk_ordbank_tasterekkefolge.txt` med alle slag som har stort avvik. I `regler.py` slår
`SJEKK_TASTEREKKEFOLGE = False` av sjekken, og `BRUDD_STRAFF` styrer hvor mye et bytte koster.

## Javelin

Javelin (stenofastvare) bruker ikke Plover-tillegg, og ordlisten i fastvaren er engelsk.
`lag_javelin.py` lager derfor egne filer:

- **Stavingsregler** som er sikre uten norsk ordliste (`JAVELIN_RULES` i `ortografi.py`). De skrives
  inn i orthography-delen av Javelin-systemfila (`--system`). Testet på alle bøyningsformene i Norsk
  ordbank: 88 % riktig vektet etter bruk, mot 54 % uten regler.
- **`javelin_vipe_hoved-ordbok.json`**: Vipe-ordboken der `{:endelse:de:det}` er gjort om til `{^de}` (Javelin
  har ikke sjekken mot ordlisten). Skriv ordene med de andre slagene: det `TK`, alle `AEL`, ta `TA`,
  sted `STED`.
- **`javelin_norsk_ordbank.json`**: full ordbok, der bare bøyningene Javelin-reglene skriver riktig
  selv, er tatt ut.

      python lag_javelin.py --vipe vipe_hoved-ordbok.json --ordbok norsk_ordbank.json --boyninger norsk_ordbank_boyninger.json \
          --engelsk american_english_words.txt --system "norsk javelin systemfil.yaml" -o javelin

## Tastatur

| Del | Taster |
|---|---|
| Venstre | `S T K P V H R` |
| Vokaler | `A O * E U` |
| Høyre | `F R P B L G T S D N` |

Ordboken bruker de norske tastenavnene V og N. Det krever at Plover bruker systemet
[Vipe](https://github.com/nikolasnjerve/Plover__Vipe) (*Configure → System → Vipe*).
Vil du ha W og Z for det engelske standardsystemet, setter du `BRUK_NORSKE_TASTENAVN = False` i `regler.py`.

## Teorien kort

**Venstre side (forlyd):**
d `TK`, f `TP`, g `TKPV`, b `PV`, m `PH`, l `HR`, n `TPH`, w `SR`, j `SKVR`, y `KVR`,
tj `TH`, kj `KH`, sj/skj `SH`, stj `STH`, bj `PVH`, hv `V`, gj/hj/lj `SKVR`,
c `KR`, q `KV`, x `KP`.

**Vokaler:**
a `A`, o `O`, e `E`, u `U`, i `EU`, y `OEU`, å `AU`, æ `AE`, ø `OU`,
ei `AEU`, ai `AOEU`, au/eu `AOU`, øy `OEU`, oj/oi `AOE`.

**Høyre side (utlyd):**
k `BG`, m `PL`, lp/lm `*PL`, n `N`, ng `PB`, sj `RB`, kj `FP`, rv `FRB`, nk `FRPB`, j/lj `PBLG`, sk `BGS`,
v `F`, c `BG`, z `S`, x `BGS`.

**Sist i ordet:** n skrives `-N` (mann `PHAN`) og ng skrives `-PB` (sang `SAPB`), som inni ord (mange `PHAPB/E`).

**Endelser** legges i stavelsen foran: -ing `G`, -sjon `GS`, -ksjon `BGS` (spising `SPEUGS`).

**Endelser fra Vipe** brukes når førstevalget er opptatt, før `*`:
-er `-R`, -en `-N`, -et `-T`, -es `-S`, -ene `TPHE`, -ere `RE`, -est `ST`, -het `H*ET`,
-isk `*EUBGS`, -ist `*EUTS`, -te `T*E`, -ing `*EUPB`. Endelser med bare høyre side kan bakes inn
i siste slag eller skrives som eget slag: lønner `HROURN` eller `HROUN/-R`.

**Forstavelser fra Vipe** (119 stk., f.eks. u- `*U`, mis- `PH*EUS`, gjen- `SKVR*EN`, arbeids- `ARBS`,
sikkerhets- `SEUBG/HETS`) brukes også som reserve. Resten av ordet skrives etter reglene:
arbeidsplass `AR/PVAEUD/SPHRAS`, eller `ARBS/PHRAS` hvis førstevalget er opptatt.
Med `VIPE_SOM_FORSTEVALG = True` i `regler.py` vinner i stedet den korteste skrivemåten.

## Konflikter

Når flere ord får samme slag, avgjør rekkefølgen i ordlisten. Det vanligste ordet får slaget,
og de andre prøver i denne rekkefølgen:

1. **Egne reserver i reglene:** y med `-PBLG` (bøy `PVOEU`, by `PV-PBLG`), og vikeplikt for fj og z.
   fj skrives `TPH` og z skrives `S`, men de viker alltid for ord som har slaget som førstevalg, og bruker da
   `STKPVR` og `STKPV`: fjes `STKPVRES` (nes `TPHES`), zoo `STKPVO` (so `SO`).
2. **Endelser og forstavelser fra Vipe:** lønner `HROURN` eller `HROUN/-R`, arbeidsplass `ARBS/PHRAS`.
3. **`*` i siste stavelse:** tak `TABG`, takk `TA*BG`, jome `SKVRO/PHE`, ljome `SKVRO/PH*E`.
4. **Andre stavelsesdelinger:** skremme `SKREPL/E`.
5. **Ekstra slag for dobbel konsonant:** vill `VEUL/-L`.

**Unntak, lm:** Ord med lm (film `TP*EUPL`) får ingen automatisk reserve. Ved konflikt beholder det
vanligste ordet slaget, og det andre står under «Må løses manuelt» i rapporten. Flere slike grupper
kan legges i `MANUELL_KONFLIKT` i `regler.py`.

## Ord som må skrives manuelt

Kombinasjonene mp, gn, dj, fn, spj og pn har ingen regel. Ord med dem (kamp, gni, djup, fnise,
spjeld, pneumoni) står under «Må skrives manuelt» i rapporten, gruppert etter kombinasjon, og kan
legges inn i appen. Andre ord reglene ikke klarer, står under «Kan ikke skrives» med bokstavgruppen
som stopper dem (f.eks. rock: ck sist).

## Tilpassing i `regler.py`

- `FASTE_SLAG`: egne korte slag (briefs) som går foran alt annet, f.eks. `"i": "*EU"`.
  Ord som begynner med et fast ord (minst fem bokstaver), bruker det faste slaget for den delen:
  aluminium `AL/PHEUN/SKVRUPL` gir aluminiumsboks `AL/PHEUN/SKVRUPLS/PVOBGS` og aluminiumen
  `AL/PHEUN/SKVRUPLN`.
- `UTTALE`: ord som skrives etter uttale, f.eks. `"quiz": "kvis"`.
- `VIKEPLIKT`: skrivemåter som viker for andre ord.
- `MANUELL_KONFLIKT`: bokstavgrupper der konflikter løses manuelt (lm).
- `MANUELLE_KOMBINASJONER`: bokstavgrupper uten regel, som skrives manuelt.
- `IKKE_DEL`: bokstavgrupper som ikke deles mellom stavelser.

## Lisens

MIT, se `LICENSE`. Unntak: `tale_no_50k.txt` er CC BY-SA 4.0 (Hermit Dave, FrequencyWords, fra OpenSubtitles).
