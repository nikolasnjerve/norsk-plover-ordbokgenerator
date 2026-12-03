# -*- coding: utf-8 -*-
"""
Norsk Plover – app for å legge inn egne ord.

Start: dobbeltklikk på ordbok_app.pyw (Windows), eller kjør  python ordbok_app.pyw
Krever bare Python med tkinter (følger med Python på Windows).

Appen redigerer en egen ordbok (standard: egne_ord.json) og sjekker konflikter
mot hovedordboken (standard: norsk.json). Legg egne_ord.json øverst i Plover,
så går dine egne ord foran de genererte.
"""
import json
import os
import sys
import threading
import traceback
import tkinter as tk
import re
from tkinter import filedialog, messagebox, simpledialog, ttk

MAPPE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, MAPPE)
import generator as G  # noqa: E402
import plover_logg as PL  # noqa: E402
import ortografi as O  # noqa: E402
import fjern_boyninger as FB  # noqa: E402
import frasekonflikter as FK  # noqa: E402

# ordlisten Vipe bruker til bøyninger (se ortografi.py)
ORTOGRAFI_ORD = O.last_ordliste(os.path.join(MAPPE, O.ORDLISTE_NAVN))

MAKS_RADER = 3000
INNSTILLINGER = os.path.join(MAPPE, "innstillinger.json")


def les_json(sti):
    if not sti or not os.path.exists(sti):
        return {}
    with open(sti, encoding="utf-8") as f:
        return json.load(f)


MANGLER = object()  # slaget fantes ikke før endringen


def skriv_ordbok(sti, d):
    """Lagrer en ordbok, med en sikkerhetskopi (.bak) første gang filen skrives over."""
    kopi = sti + ".bak"
    if os.path.exists(sti) and not os.path.exists(kopi):
        with open(sti, encoding="utf-8") as f, open(kopi, "w", encoding="utf-8") as k:
            k.write(f.read())
    with open(sti, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(d.items())), f, ensure_ascii=False, indent=0)


class App:
    def __init__(self, rot):
        self.rot = rot
        self.sti = os.path.join(MAPPE, "egne_ord.json")
        self.ordbok = les_json(self.sti)
        # ordbøkene det sjekkes mot, i prioritert rekkefølge: [sti, {slag: ord}]
        self.hoved_filer = []
        # ordbøkene du valgte sist (Fil → Velg ordbøker), lagret i innstillinger.json
        try:
            husket = [p for p in les_json(INNSTILLINGER).get("ordboker", []) if os.path.exists(p)]
        except Exception:
            husket = []
        for sti in husket:
            try:
                self.hoved_filer.append([sti, les_json(sti)])
            except Exception:
                pass
        for navn in (() if self.hoved_filer else ("norsk_ordbank.json", "norsk.json", "vipe_hoved-ordbok.json", "vipe_main.json")):
            sti = os.path.join(MAPPE, navn)
            if os.path.exists(sti):
                self.hoved_filer.append([sti, les_json(sti)])
                if navn == "norsk_ordbank.json":
                    break  # den store ordboken erstatter testordboken
        for vipe in ("vipe_hoved-ordbok.json", "vipe_main.json"):  # vipe_main.json er det gamle navnet
            if not husket and os.path.exists(os.path.join(MAPPE, vipe)) and \
                    not any(f[0].endswith(vipe) for f in self.hoved_filer):
                self.hoved_filer.append([os.path.join(MAPPE, vipe), les_json(os.path.join(MAPPE, vipe))])
                break
        self.bygg_hoved()
        self.endret = False
        self.redigerer = None  # slaget som redigeres, eller None
        self.redigerer_fil = None  # (sti, ordbok, gammelt slag) når et ord fra en annen ordbok redigeres
        self.angre_liste = []  # endringer som kan angres (Ctrl+Z), den siste til slutt
        # uttalefil fra lag_uttale.py (NB Uttale): skriv ord etter uttale hvis den finnes
        self.uttale_sti = os.path.join(MAPPE, "uttale_nb.tsv")
        self.uttale_antall = G.last_uttale(self.uttale_sti) if os.path.exists(self.uttale_sti) else 0

        rot.geometry("980x620")
        rot.minsize(800, 480)
        rot.protocol("WM_DELETE_WINDOW", self.avslutt)
        self.lag_meny()
        self.lag_vindu()
        rot.bind("<Control-s>", lambda e: self.lagre())
        rot.bind("<Control-l>", lambda e: self.flere_ord())
        rot.bind("<Control-z>", lambda e: self.angre())
        rot.bind("<Control-Z>", lambda e: self.angre())
        self.oppdater_tittel()
        self.oppdater_liste()
        self.ord_felt.focus_set()
        if self.uttale_antall:
            self.sett_status(f"Skriver etter uttale: leste {self.uttale_antall} ord fra uttale_nb.tsv")

    # ------------------------------------------------------------ oppsett
    def lag_meny(self):
        meny = tk.Menu(self.rot)
        fil = tk.Menu(meny, tearoff=0)
        fil.add_command(label="Ny ordbok…", command=self.ny)
        fil.add_command(label="Åpne ordbok…", command=self.aapne)
        fil.add_command(label="Gå gjennom en ordbok (JSON) og endre slag…", command=self.gaa_gjennom)
        fil.add_command(label="Lagre", accelerator="Ctrl+S", command=self.lagre)
        fil.add_command(label="Lagre som…", command=self.lagre_som)
        fil.add_separator()
        fil.add_command(label="Velg ordbøker å sjekke mot (f.eks. Vipe)…", command=self.velg_hoved)
        fil.add_command(label="Legg til flere ord…", accelerator="Ctrl+L", command=self.flere_ord)
        fil.add_command(label="Bruk slaget i sammensatte ord…", command=self.ledd_fra_skjema)
        fil.add_command(label="Importer ordliste…", command=self.importer)
        fil.add_separator()
        fil.add_command(label="Avslutt", command=self.avslutt)
        meny.add_cascade(label="Fil", menu=fil)
        rediger = tk.Menu(meny, tearoff=0)
        rediger.add_command(label="Angre", accelerator="Ctrl+Z", command=self.angre)
        meny.add_cascade(label="Rediger", menu=rediger)
        verktoy = tk.Menu(meny, tearoff=0)
        verktoy.add_command(label="Finn tungvinte ord i Plover-loggen…", command=self.plover_logg)
        meny.add_cascade(label="Verktøy", menu=verktoy)
        self.rot.config(menu=meny)

    def lag_vindu(self):
        hoved = ttk.Frame(self.rot, padding=10)
        hoved.pack(fill="both", expand=True)
        hoved.columnconfigure(1, weight=1)
        hoved.rowconfigure(0, weight=1)

        # --- venstre: legg inn ord
        v = ttk.LabelFrame(hoved, text="Legg inn ord", padding=10)
        v.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ttk.Label(v, text="Ord:").grid(row=0, column=0, sticky="w")
        self.ord_var = tk.StringVar()
        self.ord_felt = ttk.Entry(v, textvariable=self.ord_var, width=32, font=("Segoe UI", 12))
        self.ord_felt.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.ord_var.trace_add("write", lambda *a: self.vis_forslag())
        self.ord_felt.bind("<Return>", lambda e: self.legg_til())
        self.ord_felt.bind("<Down>", lambda e: (self.forslag.focus_set(), self.forslag.selection_set(0)))

        ttk.Label(v, text="Forslag fra reglene:").grid(row=2, column=0, sticky="w")
        self.forslag = tk.Listbox(v, height=12, width=52, font=("Consolas", 10), activestyle="none",
                                  exportselection=False)
        self.forslag.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.forslag.bind("<<ListboxSelect>>", self.velg_forslag)
        self.forslag.bind("<Return>", lambda e: self.legg_til())
        self.forslag_data = []

        ttk.Label(v, text="Slag (f.eks. TABG, VEU-L/-L):").grid(row=4, column=0, sticky="w")
        self.slag_var = tk.StringVar()
        self.slag_felt = ttk.Entry(v, textvariable=self.slag_var, width=32, font=("Consolas", 12))
        self.slag_felt.grid(row=5, column=0, sticky="ew")
        self.slag_var.trace_add("write", lambda *a: self.sjekk_slag())
        self.slag_felt.bind("<Return>", lambda e: self.legg_til())

        self.slag_info = ttk.Label(v, text="", wraplength=300)
        self.slag_info.grid(row=6, column=0, sticky="w", pady=(4, 8))

        knapper = ttk.Frame(v)
        knapper.grid(row=7, column=0, sticky="ew")
        self.legg_knapp = ttk.Button(knapper, text="Legg til", command=self.legg_til)
        self.legg_knapp.pack(side="left")
        ttk.Button(knapper, text="Tøm", command=self.tom_skjema).pack(side="left", padx=6)
        ttk.Button(knapper, text="Legg til flere ord…", command=self.flere_ord).pack(side="left")

        ttk.Label(v, text="Tips: Du kan skrive V/N eller W/Z, og bindestreker\n"
                          "mellom tastene (S-T-H). Ordboken lagres med "
                          + ("V og N (Vipe)." if G.R.BRUK_NORSKE_TASTENAVN else "W og Z."),
                  foreground="#666").grid(row=8, column=0, sticky="w", pady=(16, 0))

        # --- høyre: ordboken
        h = ttk.LabelFrame(hoved, text="Ordboken", padding=10)
        h.grid(row=0, column=1, sticky="nsew")
        h.columnconfigure(0, weight=1)
        h.rowconfigure(1, weight=1)

        sok = ttk.Frame(h)
        sok.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(sok, text="Søk:").pack(side="left")
        self.sok_var = tk.StringVar()
        self.sok_var.trace_add("write", lambda *a: self.sok_senere())
        ttk.Entry(sok, textvariable=self.sok_var).pack(side="left", fill="x", expand=True, padx=6)
        self.vis_hoved = tk.BooleanVar(value=False)
        ttk.Checkbutton(sok, text="Vis også hovedordboken", variable=self.vis_hoved,
                        command=self.oppdater_liste).pack(side="left")

        self.tre = ttk.Treeview(h, columns=("ord", "slag", "kilde"), show="headings", selectmode="extended")
        for kol, tekst, bredde in (("ord", "Ord", 200), ("slag", "Slag", 220), ("kilde", "Ordbok", 90)):
            self.tre.heading(kol, text=tekst)
            self.tre.column(kol, width=bredde, anchor="w")
        self.tre.grid(row=1, column=0, sticky="nsew")
        rull = ttk.Scrollbar(h, orient="vertical", command=self.tre.yview)
        rull.grid(row=1, column=1, sticky="ns")
        self.tre.configure(yscrollcommand=rull.set)
        self.tre.bind("<Double-1>", self.rediger_valgt)
        self.tre.bind("<Delete>", lambda e: self.slett_valgt())

        nede = ttk.Frame(h)
        nede.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(nede, text="Rediger", command=self.rediger_valgt).pack(side="left")
        ttk.Button(nede, text="Slett", command=self.slett_valgt).pack(side="left", padx=6)
        self.antall = ttk.Label(nede, text="")
        self.antall.pack(side="right")

        self.status = ttk.Label(self.rot, text="", relief="sunken", anchor="w", padding=(8, 2))
        self.status.pack(fill="x", side="bottom")

    # ------------------------------------------------------------ hjelpere
    def alle(self):
        """Hovedordbok + egne ord (egne går foran)."""
        d = dict(self.hoved)
        d.update(self.ordbok)
        return d

    def get(self, slag, standard=None):
        """Oppslag i egne ord og så hovedordboken (uten å kopiere dem). Et slag Plover bruker til en
        bøyning med endelsestast (SOEURBLG = sykkel + -R = sykler) regnes også som brukt."""
        return (self.ordbok.get(slag) or self.hoved.get(slag) or self.plover_boyning(slag)
                or self.ordpar(slag) or standard)

    def ordpar(self, slag):
        """«og det» hvis slaget er et funksjonsord + T/TKE/STE/A (O/TKE). En oppføring der ville
        gjort at ordparet ikke kan skrives, så slaget regnes som brukt."""
        if not slag or "/" not in slag:
            return None

        class _Oppslag:
            get = staticmethod(lambda s: self.ordbok.get(s) or self.hoved.get(s))
        par = FK.skjuler_ordpar(slag, _Oppslag, FB.funksjonsord(), O.ORD)
        return f"{par[0]} {par[1]}" if par else None

    def plover_boyning(self, slag):
        """Ordet Plover skriver for et slag som ikke står i ordbøkene, når siste slag er et ord +
        en endelsestast (-R, -G, -S, -N) og Vipe har endelsen ({^er}). Ellers None."""
        if not slag or slag[-1] not in "RGSN" or not ORTOGRAFI_ORD:
            return None
        deler = slag.split("/")
        for tast in ("-R", "-G", "-S", "-N"):
            endelse = self.ordbok.get(tast) or self.hoved.get(tast)
            m = re.fullmatch(r"\{\^([a-zæøå]+)\}", endelse or "")
            if not m:
                continue
            rest = FB._minus(deler[-1], tast)
            if rest is None:
                continue
            grunn = "/".join(deler[:-1] + [rest])
            ord_ = self.ordbok.get(grunn) or self.hoved.get(grunn)
            if ord_ and FB.ORD_RE.fullmatch(ord_):
                return O.add_suffix(ord_, m.group(1))
        return None

    def slag_for(self, ord_):
        """Slagene et ord har i egne ord og ordbøkene (brukes for stammer i forkortelser)."""
        if getattr(self, "_omvendt_for", None) != (id(self.hoved), len(self.hoved), len(self.ordbok)):
            omvendt = {}
            for d in (self.ordbok, self.hoved):
                for slag, o in d.items():
                    omvendt.setdefault(o.lower(), []).append(slag)
            self._omvendt, self._omvendt_for = omvendt, (id(self.hoved), len(self.hoved), len(self.ordbok))
        return [s for s in self._omvendt.get(ord_.lower(), []) if "/" in s or len(s) > 1][:2]

    def eier(self, slag):
        if slag in self.ordbok:
            return self.ordbok[slag], "egne"
        if slag in self.hoved:
            return self.hoved[slag], "hoved"
        boyning = self.plover_boyning(slag)
        if boyning:
            return f"{boyning} (bøyning Plover lager)", "hoved"
        par = self.ordpar(slag)
        if par:
            return f"«{par}» (ordpar)", "hoved"
        return None, None

    def sett_status(self, tekst):
        self.status.config(text=tekst)

    def oppdater_tittel(self):
        navn = os.path.basename(self.sti)
        hoved = os.path.basename(self.hoved_sti) if self.hoved else "ingen"
        self.rot.title(f"{'*' if self.endret else ''}{navn} – Norsk Plover   (sjekker mot: {hoved})")

    def merk_endret(self):
        self.endret = True
        self.oppdater_tittel()

    # ------------------------------------------------------------ skjema
    def vis_forslag(self):
        ord_ = self.ord_var.get().strip()
        self.forslag.delete(0, "end")
        self.forslag_data = []
        if not ord_:
            self.slag_var.set("")
            return
        forslag = G.foreslaa(ord_, self, antall=5)
        if not forslag:
            self.forslag.insert("end", "(reglene kan ikke skrive dette ordet – skriv slaget selv)")
            self.forslag.itemconfig(0, foreground="#999")
            return
        forste_ledige = None
        for slag, merknad, opptatt in forslag:
            linje = f"{slag:<22}"
            if opptatt:
                linje += f"  opptatt: {opptatt}"
            elif merknad:
                linje += f"  {merknad}"
            self.forslag.insert("end", linje)
            if opptatt:
                self.forslag.itemconfig("end", foreground="#999")
            elif forste_ledige is None:
                forste_ledige = len(self.forslag_data)
            self.forslag_data.append(slag)
        # forkortelser: trykklette e-stavelser tatt bort (badeball -> PVAD/PVAL)
        for slag, fjernet, opptatt, deler, hvordan in G.forkortelser(ord_, self, slag_for=self.slag_for)[:5]:
            linje = f"{slag:<22}  forkortet (−{fjernet}): {hvordan}"
            if opptatt:
                linje += f", opptatt: {opptatt}"
            elif deler and all(deler):
                linje += f", hver for seg: {' + '.join(deler)}"
            self.forslag.insert("end", linje)
            if opptatt:
                self.forslag.itemconfig("end", foreground="#999")
            self.forslag_data.append(slag)
        if self.redigerer is None and forste_ledige is not None:
            self.forslag.selection_set(forste_ledige)
            self.slag_var.set(self.forslag_data[forste_ledige])

    def velg_forslag(self, _=None):
        valg = self.forslag.curselection()
        if valg and valg[0] < len(self.forslag_data):
            self.slag_var.set(self.forslag_data[valg[0]])

    def sjekk_slag(self):
        tekst = self.slag_var.get().strip()
        if not tekst:
            self.slag_info.config(text="", foreground="black")
            return None
        slag = G.normaliser_slag(tekst)
        if slag is None:
            self.slag_info.config(text="Ugyldig slag – sjekk tastene og rekkefølgen.", foreground="#b00020")
            return None
        eier, kilde = self.eier(slag)
        ord_ = self.ord_var.get().strip()
        if eier and eier != ord_ and slag != self.redigerer:
            hvor = "egne ord" if kilde == "egne" else "hovedordboken"
            self.slag_info.config(text=f"{slag}  –  opptatt av «{eier}» i {hvor}.", foreground="#b06000")
        else:
            self.slag_info.config(text=f"{slag}  –  ledig.", foreground="#1a7f37")
        return slag

    def legg_til(self):
        ord_ = self.ord_var.get().strip()
        slag = self.sjekk_slag()
        if not ord_:
            self.sett_status("Skriv inn et ord først.")
            return
        if slag is None:
            self.sett_status("Skriv inn et gyldig slag, eller velg et forslag.")
            return
        eier, kilde = self.eier(slag)
        if eier and eier != ord_ and slag != self.redigerer:
            if kilde == "egne":
                if not messagebox.askyesno("Slaget er opptatt",
                                           f"{slag} brukes allerede til «{eier}» i dine egne ord.\n\n"
                                           f"Vil du erstatte det med «{ord_}»?"):
                    return
            else:
                if not messagebox.askyesno("Slaget er opptatt",
                                           f"{slag} brukes til «{eier}» i hovedordboken.\n\n"
                                           f"Hvis du legger det inn, går «{ord_}» foran når egne ord "
                                           f"ligger øverst i Plover. Fortsette?"):
                    return
        if self.redigerer_fil and self.redigerer_fil[2] != slag:
            sti, d, gammelt = self.redigerer_fil
            navn = os.path.basename(sti)
            svar = messagebox.askyesnocancel(
                "Endre slaget",
                f"«{ord_}» er fra {navn}.\n\nJa: endre slaget i {navn} ({gammelt} → {slag}).\n"
                f"Nei: legg ordet til i {os.path.basename(self.sti)} i stedet.")
            if svar is None:
                return
            if svar:
                endring = self.ny_endring(f"{ord_}: {gammelt} → {slag} i {navn}")
                if d.get(gammelt) == ord_:
                    self.sett_slag(endring, d, gammelt, None, sti)
                self.sett_slag(endring, d, slag, ord_, sti)
                self.lagre_endring(endring)
                try:
                    skriv_ordbok(sti, d)
                except Exception as e:
                    messagebox.showerror("Kunne ikke lagre", str(e))
                    return
                self.bygg_hoved()
                self.sett_status(f"Endret i {navn}: {gammelt} → {slag} ({ord_}). Lagret.")
                self.tom_skjema()
                self.oppdater_liste()
                self.tilby_ledd(ord_, slag)
                return
        endring = self.ny_endring(f"{ord_}: {self.redigerer} → {slag}" if self.redigerer else f"la til {ord_}")
        if self.redigerer and self.redigerer != slag:
            self.sett_slag(endring, self.ordbok, self.redigerer, None)
        self.sett_slag(endring, self.ordbok, slag, ord_)
        self.lagre_endring(endring)
        self.merk_endret()
        if any(f[1] is self.ordbok for f in self.hoved_filer):
            self.bygg_hoved()  # ordboken som er åpnet, er også en av dem det sjekkes mot
        handling = "Endret" if self.redigerer else "La til"
        self.sett_status(f"{handling}: {slag} → {ord_}")
        self.tom_skjema()
        self.oppdater_liste(marker=slag)
        self.tilby_ledd(ord_, slag)

    def tom_skjema(self):
        self.redigerer = None
        self.redigerer_fil = None
        self.legg_knapp.config(text="Legg til")
        self.ord_var.set("")
        self.slag_var.set("")
        self.ord_felt.focus_set()

    # ------------------------------------------------------------ liste
    def oppdater_liste(self, marker=None):
        self.tre.delete(*self.tre.get_children())
        sok = self.sok_var.get().strip().lower()
        kilder = [("egne", self.ordbok)]
        if self.vis_hoved.get():
            kilder.append(("hoved", self.hoved))
        rader = []
        for navn, d in kilder:
            for slag, ord_ in d.items():
                if navn == "hoved" and slag in self.ordbok:
                    continue
                if not sok or sok in ord_.lower() or sok in slag.lower():
                    rader.append((ord_.lower(), ord_, slag, navn))
        rader.sort()
        for _, ord_, slag, navn in rader[:MAKS_RADER]:
            iid = f"{navn}\t{slag}"
            self.tre.insert("", "end", iid=iid, values=(ord_, slag, os.path.basename(self.sti) if navn == "egne" else self.fil_for(slag)))
        tekst = f"{len(self.ordbok)} ord i {os.path.basename(self.sti)}"
        if len(rader) > MAKS_RADER:
            tekst += f"  (viser {MAKS_RADER} av {len(rader)} treff – søk for å snevre inn)"
        self.antall.config(text=tekst)
        if marker and self.tre.exists(f"egne\t{marker}"):
            self.tre.selection_set(f"egne\t{marker}")
            self.tre.see(f"egne\t{marker}")

    def sok_senere(self):
        if getattr(self, "_sok_jobb", None):
            self.rot.after_cancel(self._sok_jobb)
        self._sok_jobb = self.rot.after(250, self.oppdater_liste)

    def valgte(self):
        return [tuple(iid.split("\t", 1)) for iid in self.tre.selection()]

    def rediger_valgt(self, _=None):
        valgt = self.valgte()
        if not valgt:
            return
        navn, slag = valgt[0]
        ord_ = (self.ordbok if navn == "egne" else self.hoved)[slag]
        self.redigerer = slag if navn == "egne" else None
        self.redigerer_fil = None
        if navn != "egne":
            eier = next((f for f in self.andre_filer() if f[1].get(slag) == ord_), None)
            if eier:
                self.redigerer_fil = (eier[0], eier[1], slag)
        self.legg_knapp.config(text="Lagre endring" if self.redigerer or self.redigerer_fil else "Legg til")
        self.ord_var.set(ord_)
        self.slag_var.set(slag)
        self.slag_felt.focus_set()
        if self.redigerer:
            self.sett_status(f"Redigerer {slag} → {ord_}")
        elif self.redigerer_fil:
            self.sett_status(f"Redigerer {slag} → {ord_} fra {os.path.basename(self.redigerer_fil[0])}")
        else:
            self.sett_status(f"«{ord_}» er fra hovedordboken – Legg til lager en egen oppføring.")

    def slett_valgt(self):
        egne = [slag for navn, slag in self.valgte() if navn == "egne"]
        if not egne:
            self.sett_status("Bare egne ord kan slettes her.")
            return
        tekst = f"{egne[0]} → {self.ordbok[egne[0]]}" if len(egne) == 1 else f"{len(egne)} oppføringer"
        if not messagebox.askyesno("Slett", f"Slette {tekst} fra dine egne ord?"):
            return
        endring = self.ny_endring(f"slettet {tekst}")
        for slag in egne:
            self.sett_slag(endring, self.ordbok, slag, None)
        self.lagre_endring(endring)
        self.merk_endret()
        self.sett_status(f"Slettet {tekst}.")
        self.oppdater_liste()

    # ------------------------------------------------------------ filer
    def spor_lagre(self):
        """True hvis det er trygt å fortsette (lagret eller forkastet)."""
        if not self.endret:
            return True
        svar = messagebox.askyesnocancel("Ulagrede endringer", "Vil du lagre endringene først?")
        if svar is None:
            return False
        return self.lagre() if svar else True

    def ny(self):
        if not self.spor_lagre():
            return
        sti = filedialog.asksaveasfilename(initialdir=MAPPE, defaultextension=".json",
                                           filetypes=[("Plover-ordbok", "*.json")], title="Ny ordbok")
        if sti:
            self.sti, self.ordbok, self.endret = sti, {}, False
            self.angre_liste.clear()
            self.lagre()
            self.oppdater_liste()

    def aapne(self):
        if not self.spor_lagre():
            return
        sti = filedialog.askopenfilename(initialdir=MAPPE, filetypes=[("Plover-ordbok", "*.json")])
        if sti:
            self.aapne_fil(sti)

    def aapne_fil(self, sti):
        """Åpner en JSON-ordbok for redigering. Er det samme fil som en av ordbøkene det sjekkes
        mot, deles innholdet, så en endring bare finnes ett sted."""
        felles = next((f for f in self.hoved_filer if os.path.normcase(os.path.abspath(f[0]))
                       == os.path.normcase(os.path.abspath(sti))), None)
        try:
            self.ordbok = felles[1] if felles else les_json(sti)
        except Exception as e:
            messagebox.showerror("Kunne ikke åpne", str(e))
            return False
        self.sti, self.endret = sti, False
        self.angre_liste.clear()
        self.bygg_hoved()
        self.oppdater_tittel()
        self.oppdater_liste()
        self.vis_forslag()
        self.sett_status(f"Åpnet {sti} ({len(self.ordbok)} ord)")
        return True

    def gaa_gjennom(self):
        if not self.spor_lagre():
            return
        sti = filedialog.askopenfilename(initialdir=MAPPE, filetypes=[("Plover-ordbok", "*.json")],
                                         title="Ordbok du vil gå gjennom")
        if sti and self.aapne_fil(sti):
            messagebox.showinfo(
                "Gå gjennom ordboken",
                f"{os.path.basename(sti)} er åpnet med {len(self.ordbok)} ord.\n\n"
                "• Søk etter ord eller slag i feltet over listen.\n"
                "• Dobbeltklikk et ord, endre slaget til venstre og trykk «Lagre endring».\n"
                "• Får ordet et annet slag enn reglene foreslår, spør appen om slaget skal brukes "
                "i alle ord som inneholder ordet.\n"
                "• Trykk Ctrl+S for å lagre. Første gang lages en sikkerhetskopi (.bak).")

    def fil_for(self, slag):
        navn = next((os.path.basename(f[0]) for f in self.andre_filer() if slag in f[1]), None)
        if navn is None and slag in getattr(self, "reservert", {}):
            return "bøyning (Plover)"
        return navn or "hoved"

    # ------------------------------------------------------------ angre
    def ny_endring(self, tekst):
        return {"tekst": tekst, "poster": [], "filer": {}, "ledd": {}}

    def sett_slag(self, endring, d, slag, ord_, sti=None):
        """Setter (eller sletter, når ord_ er None) et slag og husker hva det var, så det kan angres."""
        endring["poster"].append((d, slag, d.get(slag, MANGLER)))
        if ord_ is None:
            d.pop(slag, None)
        else:
            d[slag] = ord_
        if sti:
            endring["filer"][sti] = d

    def lagre_endring(self, endring):
        if endring["poster"] or endring["ledd"]:
            self.angre_liste.append(endring)
            del self.angre_liste[:-50]

    def angre(self):
        if not self.angre_liste:
            self.sett_status("Det er ingenting å angre.")
            return
        endring = self.angre_liste[-1]
        antall = len({(id(d), s) for d, s, _ in endring["poster"]})
        if antall > 20 and not messagebox.askyesno(
                "Angre", f"Angre «{endring['tekst']}»?\n\n{antall} slag blir som før."):
            return
        self.angre_liste.pop()
        for d, slag, gammel in reversed(endring["poster"]):
            if gammel is MANGLER:
                d.pop(slag, None)
            else:
                d[slag] = gammel
        for sti, d in endring["filer"].items():
            try:
                skriv_ordbok(sti, d)
            except Exception as e:
                messagebox.showerror("Kunne ikke lagre", f"{sti}: {e}")
        for ledd, gammel in endring["ledd"].items():
            if gammel is None:
                G.LEDD_SLAG.pop(ledd, None)
            else:
                G.LEDD_SLAG[ledd] = gammel
        if endring["ledd"]:
            G.lagre_ledd()
        if any(d is self.ordbok for d, _, _ in endring["poster"]):
            self.merk_endret()
        self.bygg_hoved()
        self.oppdater_liste()
        self.vis_forslag()
        filer = f" ({len(endring['filer'])} ordbøker lagret på nytt)" if endring["filer"] else ""
        self.sett_status(f"Angret: {endring['tekst']}{filer}. "
                         f"{len(self.angre_liste)} endringer til kan angres.")

    def andre_filer(self):
        """Ordbøkene det sjekkes mot, uten den som er åpnet for redigering."""
        return [f for f in self.hoved_filer if f[1] is not self.ordbok]

    def bygg_hoved(self):
        """Slår sammen ordbøkene det sjekkes mot (den første går foran) og oppdaterer det
        generatoren vet om ordene (kjente ord og slag for delen foran et ledd)."""
        # bøyninger Plover lager selv (fjern_boyninger.py lager <ordbok>_boyninger.json ved siden av
        # ordboken): slagene er i bruk selv om de ikke står i ordboken (SOEURBLG = sykler)
        self.reservert = {}
        for sti, _ in self.hoved_filer:
            bsti = os.path.splitext(sti)[0] + "_boyninger.json"
            if os.path.exists(bsti):
                try:
                    self.reservert.update(les_json(bsti))
                except Exception:
                    pass
        self.hoved = dict(self.reservert)
        for _, d in reversed(self.hoved_filer):
            self.hoved.update(d)
        self.hoved_sti = " + ".join(os.path.basename(f[0]) for f in self.hoved_filer) or "ingen"
        G.KJENTE_ORD.clear()
        G.ORD_SLAG.clear()
        for d in [self.ordbok] + [f[1] for f in self.hoved_filer]:
            for slag, o in d.items():
                lav = o.lower()
                G.KJENTE_ORD.add(lav)
                G.ORD_SLAG.setdefault(lav, slag)
        G.kandidater.cache_clear()

    def velg_hoved(self):
        stier = filedialog.askopenfilenames(initialdir=MAPPE, filetypes=[("Plover-ordbok", "*.json")],
                                            title="Ordbøker å sjekke konflikter mot (velg en eller flere)")
        if stier:
            self.hoved_filer = [[sti, les_json(sti)] for sti in stier]
            try:
                with open(INNSTILLINGER, "w", encoding="utf-8") as f:
                    json.dump({"ordboker": list(stier)}, f, ensure_ascii=False, indent=1)
            except OSError:
                pass
            self.bygg_hoved()
            self.oppdater_tittel()
            self.oppdater_liste()
            self.vis_forslag()

    def lagre(self):
        try:
            kopi = self.sti + ".bak"
            if (os.path.exists(self.sti) and not os.path.exists(kopi)
                    and os.path.basename(self.sti) != "egne_ord.json"):
                with open(self.sti, encoding="utf-8") as f, open(kopi, "w", encoding="utf-8") as k:
                    k.write(f.read())
            with open(self.sti, "w", encoding="utf-8") as f:
                json.dump(dict(sorted(self.ordbok.items())), f, ensure_ascii=False, indent=0)
        except Exception as e:
            messagebox.showerror("Kunne ikke lagre", str(e))
            return False
        self.endret = False
        self.oppdater_tittel()
        self.sett_status(f"Lagret {len(self.ordbok)} ord i {self.sti}")
        return True

    def lagre_som(self):
        sti = filedialog.asksaveasfilename(initialdir=MAPPE, defaultextension=".json",
                                           filetypes=[("Plover-ordbok", "*.json")])
        if sti:
            self.sti = sti
            self.lagre()

    def importer(self):
        sti = filedialog.askopenfilename(initialdir=MAPPE, title="Ordliste å importere",
                                         filetypes=[("Tekstfil", "*.txt"), ("Alle filer", "*.*")])
        if not sti:
            return
        try:
            ordliste = G.les_ordliste(sti)
        except Exception as e:
            messagebox.showerror("Kunne ikke lese ordlisten", str(e))
            return
        if not messagebox.askyesno("Importer ordliste",
                                   f"{len(ordliste)} ord i lista. Ord som allerede finnes i en av "
                                   f"ordbøkene hoppes over, og nye ord får første ledige slag.\n\n"
                                   f"De nye ordene legges i {os.path.basename(self.sti)}. Fortsette?"):
            return
        self.sett_status("Importerer … (store lister kan ta et par minutter)")
        self.rot.config(cursor="watch")
        alle = self.alle()
        status = {"nr": 0, "av": len(ordliste), "ferdig": False}

        def vis_fremdrift():
            if not status["ferdig"]:
                prosent = 100 * status["nr"] // max(status["av"], 1)
                self.sett_status(f"Importerer … {status['nr']} av {status['av']} ord ({prosent} %)")
                self.rot.after(300, vis_fremdrift)

        def tell(nr, av):
            status["nr"] = nr

        def jobb():
            try:
                ny, rapport = G.lag_ordbok(ordliste, eksisterende=alle, fremdrift=tell)
                resultat.append((ny, rapport, None))
            except Exception:
                resultat.append((None, None, traceback.format_exc()))

        resultat = []

        def vent():
            if resultat:
                ferdig(*resultat[0])
            else:
                self.rot.after(200, vent)

        def ferdig(ny, rapport, feil):
            status["ferdig"] = True
            self.rot.config(cursor="")
            if feil:
                messagebox.showerror("Import feilet", feil)
                self.sett_status("Import feilet.")
                return
            nye = {s: o for s, o in ny.items() if s not in alle}
            endring = self.ny_endring(f"importerte {len(nye)} ord")
            for s_, o in nye.items():
                self.sett_slag(endring, self.ordbok, s_, o)
            self.lagre_endring(endring)
            self.merk_endret()
            self.oppdater_liste()
            self.sett_status(f"Importerte {len(nye)} ord.")
            messagebox.showinfo("Import ferdig",
                                f"La til {len(nye)} ord.\n\n"
                                f"Fikk annet slag pga. konflikt: {len(rapport['stjerne'])}\n"
                                f"Uten ledig slag: {len(rapport['ingen_plass'])}\n"
                                f"Konflikter som må løses manuelt (f.eks. lm): {len(rapport.get('manuell', []))}\n"
                                f"Ord som må skrives manuelt (mp, gn, dj …): {len(rapport.get('manuelt_skrives', []))}\n"
                                f"Kunne ikke skrives med reglene: {len(rapport['kan_ikke_skrives'])}\n\n"
                                f"Husk å lagre (Ctrl+S).")

        vis_fremdrift()
        threading.Thread(target=jobb, daemon=True).start()
        vent()

    def flere_ord(self):
        FlereOrd(self)

    def plover_logg(self):
        mapper = PL.standard_mapper()
        stier = filedialog.askopenfilenames(
            initialdir=mapper[0] if mapper else MAPPE, title="Velg Ploverʼs slaglogg (strokes.log)",
            filetypes=[("Plover-logg", "strokes.log*"), ("Loggfiler", "*.log*"), ("Alle filer", "*.*")])
        if not stier:
            if not mapper:
                messagebox.showinfo(
                    "Plover-loggen",
                    "Plover lagrer slagene i strokes.log når logging er slått på: åpne Plover, "
                    "Konfigurer → Logging, og kryss av for «Log strokes» og «Log translations».\n\n"
                    "På Windows ligger filen vanligvis i %LOCALAPPDATA%\\plover\\plover.")
            return
        self.sett_status("Leser Plover-loggen …")
        self.rot.config(cursor="watch")
        try:
            LoggVindu(self, list(stier))
        finally:
            self.rot.config(cursor="")

    # ------------------------------------------------------------ ledd i sammensatte ord
    def tilby_ledd(self, ord_, slag):
        """Når du har gitt et ord et eget slag: tilby å bruke det i ord som inneholder ordet."""
        lav = ord_.lower()
        if len(lav) < 3 or not lav.isalpha():
            return
        vanlig = G._vanlige_kandidater(lav)[1]
        if vanlig and "/".join(G.slag_tekst(k) for k in vanlig[0][0]) == slag:
            return  # samme som reglene gir: ingenting nytt å spre
        antall = sum(1 for d in [self.ordbok] + [f[1] for f in self.andre_filer()]
                     for o in d.values() if lav in o.lower() and o.lower() != lav)
        if antall and messagebox.askyesno(
                "Bruke slaget i sammensatte ord?",
                f"{antall} ord i ordbøkene inneholder «{ord_}».\n\n"
                f"Vil du se hvordan de blir hvis «{ord_}» skrives {slag} også i dem "
                f"(f.eks. i sammensatte ord og bøyninger)?"):
            LeddVindu(self, lav, slag)

    def ledd_fra_skjema(self):
        ord_ = self.ord_var.get().strip()
        slag = G.normaliser_slag(self.slag_var.get())
        if not ord_ or not slag:
            messagebox.showinfo("Bruk i sammensatte ord", "Skriv et ord og et gyldig slag først.")
            return
        LeddVindu(self, ord_.lower(), slag)

    def avslutt(self):
        if self.spor_lagre():
            self.rot.destroy()


class LeddVindu:
    """Viser og bruker endringene når et ord (sykkel) skal skrives med sitt eget slag (SOEUBLG)
    også i alle ord som inneholder det (motorsykkel, sykkelen, sykkelstativ ...).
    Ord der stammen endrer seg (sykler, syklist) tas med via stammeformer (sykl)."""

    PA, AV = "☑", "☐"

    def __init__(self, app, ledd_ord, slag):
        self.app, self.ledd_ord, self.slag = app, ledd_ord, slag
        self.hadde = {}  # ledd -> slaget det hadde før vinduet ble åpnet (None = ingen)
        self.sett_ledd(ledd_ord)
        self.vindu = tk.Toplevel(app.rot)
        self.vindu.title(f"«{ledd_ord}» = {slag} i sammensatte ord")
        self.vindu.geometry("980x600")
        self.vindu.transient(app.rot)
        self.vindu.protocol("WM_DELETE_WINDOW", self.avbryt)

        ramme = ttk.Frame(self.vindu, padding=10)
        ramme.pack(fill="both", expand=True)
        ramme.columnconfigure(0, weight=1)
        ramme.rowconfigure(2, weight=1)

        stamme = ttk.Frame(ramme)
        stamme.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(stamme, text="Andre former av ordet (stamme, skill med komma):").pack(side="left")
        self.stamme_var = tk.StringVar(value=", ".join(G.stammeformer(ledd_ord)))
        felt = ttk.Entry(stamme, textvariable=self.stamme_var, width=24)
        felt.pack(side="left", padx=6)
        felt.bind("<Return>", lambda e: self.finn())
        ttk.Button(stamme, text="Finn på nytt", command=self.finn).pack(side="left")
        ttk.Label(stamme, text=f"f.eks. sykl for sykler og syklist", foreground="#666").pack(side="left", padx=8)

        self.info = ttk.Label(ramme, text="Finner ord …")
        self.info.grid(row=1, column=0, sticky="w", pady=(0, 6))
        self.tre = ttk.Treeview(ramme, columns=("med", "ord", "ordbok", "gammelt", "nytt", "antall"),
                                show="headings", selectmode="extended")
        for kol, tekst, bredde in (("med", "Endre", 50), ("ord", "Ord", 190), ("ordbok", "Ordbok", 140),
                                   ("gammelt", "Nå", 220), ("nytt", "Nytt", 220), ("antall", "Slag", 70)):
            self.tre.heading(kol, text=tekst)
            self.tre.column(kol, width=bredde, anchor="w")
        self.tre.grid(row=2, column=0, sticky="nsew")
        rull = ttk.Scrollbar(ramme, orient="vertical", command=self.tre.yview)
        rull.grid(row=2, column=1, sticky="ns")
        self.tre.configure(yscrollcommand=rull.set)
        self.tre.bind("<space>", lambda e: self.veksle())
        self.tre.bind("<Button-1>", self.klikk)

        valg = ttk.Frame(ramme)
        valg.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(valg, text="Kryss av / fjern kryss", command=self.veksle).pack(side="left")
        ttk.Button(valg, text="Velg alle", command=lambda: self.velg(lambda e: True)).pack(side="left", padx=(6, 0))
        ttk.Button(valg, text="Velg ingen", command=lambda: self.velg(lambda e: False)).pack(side="left", padx=6)
        ttk.Button(valg, text="Velg dem som blir kortere",
                   command=lambda: self.velg(lambda e: e["forskjell"] < 0)).pack(side="left")
        ttk.Button(valg, text="Avbryt", command=self.avbryt).pack(side="right")
        self.bruk_knapp = ttk.Button(valg, text="Endre de avkryssede", command=self.bruk)
        self.bruk_knapp.pack(side="right", padx=6)
        self.alle_knapp = ttk.Button(valg, text="Endre alle", command=self.endre_alle)
        self.alle_knapp.pack(side="right")
        ttk.Label(ramme, text="Bare ordene du krysser av, blir endret – resten blir som de er. Klikk i "
                              "boksen eller trykk mellomrom. Slag-kolonnen viser om ordet får færre (−) "
                              "eller flere (+) slag. Ordbøkene får en sikkerhetskopi (.bak), og du kan "
                              "angre med Ctrl+Z.",
                  foreground="#666", wraplength=940).grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.finn()

    def sett_ledd(self, ledd):
        if ledd not in self.hadde:
            self.hadde[ledd] = G.LEDD_SLAG.get(ledd)
        G.LEDD_SLAG[ledd] = self.slag
        G.kandidater.cache_clear()

    def stammer(self):
        ut = []
        for s in re.split(r"[,\s]+", self.stamme_var.get().strip().lower()):
            if len(s) >= 3 and s.isalpha() and s != self.ledd_ord and s not in ut:
                ut.append(s)
        return ut

    def finn(self):
        # stammeformer som er fjernet fra feltet, får tilbake det de hadde
        for ledd in list(self.hadde):
            if ledd != self.ledd_ord and ledd not in self.stammer():
                if self.hadde[ledd] is None:
                    G.LEDD_SLAG.pop(ledd, None)
                else:
                    G.LEDD_SLAG[ledd] = self.hadde[ledd]
                del self.hadde[ledd]
        for s in self.stammer():
            self.sett_ledd(s)
        G.kandidater.cache_clear()
        gamle_valg = {(e["ord"], e["navn"]) for e in getattr(self, "endringer", {}).values() if e["ok"]}
        self.egne_navn = os.path.basename(self.app.sti)
        lister = [(self.egne_navn, self.app.ordbok)] + [(os.path.basename(sti), d)
                                                         for sti, d in self.app.andre_filer()]
        brukt = set(self.app.ordbok) | set(self.app.hoved)
        self.tre.delete(*self.tre.get_children())
        self.endringer = {}
        sett = set()
        for ledd in [self.ledd_ord] + self.stammer():
            for ord_, navn, gammelt, nytt in G.ledd_endringer(ledd, lister, brukt):
                if (ord_, navn) in sett:
                    continue
                sett.add((ord_, navn))
                brukt.add(nytt)
                iid = str(len(self.endringer))
                self.endringer[iid] = {"ord": ord_, "navn": navn, "gammelt": gammelt, "nytt": nytt,
                                       "ok": (ord_, navn) in gamle_valg,
                                       "forskjell": nytt.count("/") - gammelt.count("/")}
        for iid, e in sorted(self.endringer.items(), key=lambda x: x[1]["ord"].lower()):
            self.tre.insert("", "end", iid=iid)
            self.vis(iid)
        self.oppdater_info()

    def vis(self, iid):
        e = self.endringer[iid]
        f = e["forskjell"]
        self.tre.item(iid, values=(self.PA if e["ok"] else self.AV, e["ord"], e["navn"], e["gammelt"],
                                   e["nytt"], f"{f:+d}" if f else "0"))

    def oppdater_info(self):
        med = sum(1 for e in self.endringer.values() if e["ok"])
        former = ", ".join([self.ledd_ord] + self.stammer())
        self.info.config(text=f"{len(self.endringer)} ord kan skrives med {self.slag} for «{former}». "
                              f"{med} er krysset av. Ingen av de nye slagene er i bruk fra før.")
        self.bruk_knapp.config(text=f"Endre de avkryssede ({med})")
        self.alle_knapp.config(text=f"Endre alle ({len(self.endringer)})")

    def klikk(self, hendelse):
        if self.tre.identify_column(hendelse.x) != "#1":
            return None
        iid = self.tre.identify_row(hendelse.y)
        if iid in self.endringer:
            self.endringer[iid]["ok"] = not self.endringer[iid]["ok"]
            self.vis(iid)
            self.oppdater_info()
        return "break"

    def velg(self, hvilke):
        for iid, e in self.endringer.items():
            e["ok"] = bool(hvilke(e))
            self.vis(iid)
        self.oppdater_info()

    def veksle(self):
        for iid in self.tre.selection():
            self.endringer[iid]["ok"] = not self.endringer[iid]["ok"]
            self.vis(iid)
        self.oppdater_info()

    def endre_alle(self):
        """Tar med alle ordene, også dem fra Vipe, og bruker endringene."""
        if not self.endringer:
            return
        vipe = sum(1 for e in self.endringer.values() if e["navn"].lower().startswith("vipe"))
        tekst = f"Endre alle {len(self.endringer)} ord til å bruke {self.slag} for «{self.ledd_ord}»?"
        if vipe:
            tekst += f"\n\n{vipe} av dem er fra Vipe, og Vipe-ordboken blir også endret."
        if not messagebox.askyesno("Endre alle", tekst, parent=self.vindu):
            return
        self.velg(lambda e: True)
        self.bruk()

    def bruk(self):
        valgt = [e for e in self.endringer.values() if e["ok"]]
        if not valgt and not messagebox.askyesno(
                "Ingen ord er krysset av",
                "Ingen ord er krysset av, så ingen ord blir endret.\n\n"
                f"Vil du likevel lagre regelen («{self.ledd_ord}» = {self.slag}), så den brukes for nye ord?",
                parent=self.vindu):
            return
        filer = {os.path.basename(sti): (sti, d) for sti, d in self.app.andre_filer()}
        endring = self.app.ny_endring(f"«{self.ledd_ord}» = {self.slag} i {len(valgt)} ord")
        endring["ledd"][self.ledd_ord] = self.hadde.get(self.ledd_ord)
        endret_filer = set()
        for e in valgt:
            if e["navn"] == self.egne_navn:
                d, sti = self.app.ordbok, None
            else:
                sti, d = filer[e["navn"]]
                endret_filer.add(sti)
            if d.get(e["gammelt"]) == e["ord"]:
                self.app.sett_slag(endring, d, e["gammelt"], None, sti)
            self.app.sett_slag(endring, d, e["nytt"], e["ord"], sti)
        for sti, d in self.app.andre_filer():
            if sti in endret_filer:
                skriv_ordbok(sti, d)
        if any(e["navn"] == self.egne_navn for e in valgt):
            self.app.merk_endret()
        # stammeformene (sykl) gjelder bare nå: lagret som regel ville de også truffet andre ord
        # (syklus) når ordboken lages på nytt. Selve ordet (sykkel) huskes som regel.
        for ledd, gammel in self.hadde.items():
            if ledd != self.ledd_ord:
                if gammel is None:
                    G.LEDD_SLAG.pop(ledd, None)
                else:
                    G.LEDD_SLAG[ledd] = gammel
        G.kandidater.cache_clear()
        self.app.lagre_endring(endring)
        G.lagre_ledd()  # regelen huskes, også når ordboken lages på nytt
        self.app.bygg_hoved()
        self.app.oppdater_tittel()
        self.app.oppdater_liste()
        self.app.sett_status(f"«{self.ledd_ord}» = {self.slag}: endret {len(valgt)} ord "
                             f"({len(endret_filer)} ordbøker lagret, regelen lagret i ledd_slag.json). "
                             f"Ctrl+Z angrer.")
        self.vindu.destroy()

    def avbryt(self):
        for ledd, gammel in self.hadde.items():
            if gammel is None:
                G.LEDD_SLAG.pop(ledd, None)
            else:
                G.LEDD_SLAG[ledd] = gammel
        G.kandidater.cache_clear()
        self.vindu.destroy()


class LoggVindu:
    """Ord fra Plover-loggen som du bokstaverer eller skriver med mange slag, med forslag til
    kortere slag."""

    MAKS = 400  # så mange ord får forslag (de som sparer flest slag først)

    def __init__(self, app, stier):
        self.app = app
        self.stier = stier
        self.vindu = tk.Toplevel(app.rot)
        self.vindu.title("Tungvinte ord fra Plover-loggen")
        self.vindu.geometry("1000x620")
        self.vindu.transient(app.rot)

        ramme = ttk.Frame(self.vindu, padding=10)
        ramme.pack(fill="both", expand=True)
        ramme.columnconfigure(0, weight=1)
        ramme.rowconfigure(2, weight=1)

        topp = ttk.Frame(ramme)
        topp.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(topp, text="Vis ord brukt minst").pack(side="left")
        self.min_var = tk.StringVar(value="2")
        ttk.Spinbox(topp, from_=1, to=100, width=4, textvariable=self.min_var,
                    command=self.fyll).pack(side="left", padx=4)
        ttk.Label(topp, text="ganger, skrevet med minst").pack(side="left")
        self.slag_var = tk.StringVar(value="3")
        ttk.Spinbox(topp, from_=2, to=10, width=4, textvariable=self.slag_var,
                    command=self.les).pack(side="left", padx=4)
        ttk.Label(topp, text="slag (eller bokstavert).").pack(side="left")
        ttk.Button(topp, text="Oppdater", command=self.les).pack(side="left", padx=8)

        self.info = ttk.Label(ramme, text="")
        self.info.grid(row=1, column=0, sticky="w", pady=(0, 6))
        self.tre = ttk.Treeview(ramme, columns=("ord", "ganger", "slik", "naa", "forslag", "spart"),
                                show="headings", selectmode="extended")
        for kol, tekst, bredde in (("ord", "Ord", 170), ("ganger", "Ganger", 60),
                                   ("slik", "Slik skrev du det", 230), ("naa", "Slag nå", 190),
                                   ("forslag", "Forslag", 190), ("spart", "Sparer", 80)):
            self.tre.heading(kol, text=tekst)
            self.tre.column(kol, width=bredde, anchor="w")
        self.tre.grid(row=2, column=0, sticky="nsew")
        rull = ttk.Scrollbar(ramme, orient="vertical", command=self.tre.yview)
        rull.grid(row=2, column=1, sticky="ns")
        self.tre.configure(yscrollcommand=rull.set)
        self.tre.bind("<Double-1>", lambda e: self.rediger())

        nede = ttk.Frame(ramme)
        nede.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(nede, text="Rediger i hovedvinduet", command=self.rediger).pack(side="left")
        self.bruk_knapp = ttk.Button(nede, text="Legg til forslagene for valgte ord", command=self.bruk)
        self.bruk_knapp.pack(side="left", padx=6)
        ttk.Button(nede, text="Lukk", command=self.vindu.destroy).pack(side="right")
        ttk.Label(ramme, text="Sortert etter hvor mange slag du kan spare totalt. Dobbeltklikk et ord for å "
                              "se alle forslagene og velge selv. Forslagene legges til som et ekstra slag i "
                              f"{os.path.basename(app.sti)} – det gamle slaget virker fortsatt.",
                  foreground="#666", wraplength=960).grid(row=4, column=0, sticky="w", pady=(6, 0))
        self.les()

    @staticmethod
    def tall(var, standard):
        try:
            return max(1, int(var.get()))
        except (ValueError, TypeError):
            return standard

    def les(self):
        try:
            self.funn = PL.tungvinte_ord(PL.les_filer(self.stier), min_slag=self.tall(self.slag_var, 3))
        except Exception as e:
            messagebox.showerror("Kunne ikke lese loggen", str(e), parent=self.vindu)
            self.funn = {}
        self.forslag_cache = {}
        self.fyll()

    def naa(self, ord_):
        """Slagene ordet har i ordbøkene nå, korteste først."""
        self.app.slag_for(ord_)  # bygger oppslaget
        alle = set(self.app._omvendt.get(ord_, []))
        return sorted(alle, key=lambda s: (s.count("/"), s))

    def beste_forslag(self, ord_, grense):
        """Ledig slag med færre enn grense slag (det korteste), eller ''."""
        if ord_ in self.forslag_cache:
            return self.forslag_cache[ord_]
        kand = []
        try:
            for slag, _, opptatt in G.foreslaa(ord_, self.app, antall=5):
                if not opptatt:
                    kand.append(slag)
            for slag, _, opptatt, _, _ in G.forkortelser(ord_, self.app, slag_for=self.app.slag_for)[:5]:
                if not opptatt:
                    kand.append(slag)
        except Exception:
            pass
        kand = [k for k in kand if k.count("/") + 1 < grense]
        beste = min(kand, key=lambda k: k.count("/")) if kand else ""
        self.forslag_cache[ord_] = beste
        return beste

    def fyll(self):
        min_ganger = self.tall(self.min_var, 2)
        rader = []
        for ord_, f in self.funn.items():
            if f["ganger"] < min_ganger:
                continue
            naa = self.naa(ord_)
            if f["bokstavert"]:
                brukt = len(ord_)
                slik = f"bokstavert {f['bokstavert']}×"
                if f["slag"]:
                    slik += ", " + f["slag"].most_common(1)[0][0]
            else:
                slik = f["slag"].most_common(1)[0][0]
                brukt = slik.count("/") + 1
            if f["rettet"]:
                slik += f" (rettet {f['rettet']}×)"
            rader.append([ord_, f, slik, naa, brukt])
        rader.sort(key=lambda r: -(r[1]["ganger"] * (r[4] - 1)))
        self.tre.delete(*self.tre.get_children())
        self.rader = {}
        for nr, (ord_, f, slik, naa, brukt) in enumerate(rader):
            kortest = naa[0].count("/") + 1 if naa else None
            if kortest is not None and kortest < brukt:
                # ordet har allerede et kortere slag enn det du brukte: det er det du bør lære
                forslag, vis = "", f"finnes: {naa[0]}"
                spart = (brukt - kortest) * f["ganger"]
            else:
                grense = min(brukt, kortest) if kortest else brukt
                forslag = self.beste_forslag(ord_, grense) if nr < self.MAKS else ""
                vis = forslag or "–"
                spart = (brukt - forslag.count("/") - 1) * f["ganger"] if forslag else 0
            iid = str(nr)
            self.rader[iid] = {"ord": ord_, "forslag": forslag}
            self.tre.insert("", "end", iid=iid, values=(
                ord_, f["ganger"], slik, ", ".join(naa[:2]) or "(mangler)", vis,
                f"{spart} slag" if spart else ""))
        bokst = sum(1 for _, f, *_ in rader if f["bokstavert"])
        self.info.config(text=f"{len(rader)} ord fra {len(self.stier)} loggfil(er): {bokst} bokstavert, "
                              f"{len(rader) - bokst} med mange slag. «finnes» betyr at ordet allerede har "
                              f"et kortere slag du kan lære deg.")

    def rediger(self):
        valgt = self.tre.selection()
        if not valgt:
            return
        self.app.tom_skjema()
        self.app.ord_var.set(self.rader[valgt[0]]["ord"])
        self.app.rot.lift()
        self.app.slag_felt.focus_set()

    def bruk(self):
        valgt = [self.rader[i] for i in self.tre.selection() if self.rader[i]["forslag"]]
        if not valgt:
            messagebox.showinfo("Legg til", "Velg ord som har et forslag.", parent=self.vindu)
            return
        endring = self.app.ny_endring(f"la til {len(valgt)} forslag fra Plover-loggen")
        for r in valgt:
            if r["forslag"] not in self.app.ordbok and not self.app.hoved.get(r["forslag"]):
                self.app.sett_slag(endring, self.app.ordbok, r["forslag"], r["ord"])
        self.app.lagre_endring(endring)
        self.app.merk_endret()
        if any(f[1] is self.app.ordbok for f in self.app.hoved_filer):
            self.app.bygg_hoved()
        self.app.oppdater_liste()
        n = len(endring["poster"])
        self.app.sett_status(f"La til {n} forkortelser fra Plover-loggen. Husk å lagre (Ctrl+S). Ctrl+Z angrer.")
        self.forslag_cache.clear()
        self.fyll()


class FlereOrd:
    """Vindu for å lime inn mange ord, se forslagene i en tabell, rette og legge dem til samlet."""

    def __init__(self, app):
        self.app = app
        self.vindu = tk.Toplevel(app.rot)
        self.vindu.title("Legg til flere ord")
        self.vindu.geometry("860x600")
        self.vindu.transient(app.rot)
        self.rader = {}  # iid -> {"ord", "slag", "status", "ok"}

        topp = ttk.Frame(self.vindu, padding=10)
        topp.pack(fill="both", expand=True)
        topp.columnconfigure(0, weight=1)
        topp.rowconfigure(3, weight=1)

        ttk.Label(topp, text="Lim inn ord (ett per linje, eller skilt med mellomrom, komma eller "
                             "semikolon). De først i listen vinner hvis to ord vil ha samme slag.").grid(
            row=0, column=0, sticky="w")
        self.tekst = tk.Text(topp, height=6, font=("Segoe UI", 11), wrap="word")
        self.tekst.grid(row=1, column=0, sticky="ew", pady=(4, 6))
        self.tekst.focus_set()

        knapper = ttk.Frame(topp)
        knapper.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(knapper, text="Vis forslag", command=self.vis_forslag).pack(side="left")
        self.info = ttk.Label(knapper, text="")
        self.info.pack(side="left", padx=10)

        ramme = ttk.Frame(topp)
        ramme.grid(row=3, column=0, sticky="nsew")
        ramme.columnconfigure(0, weight=1)
        ramme.rowconfigure(0, weight=1)
        self.tre = ttk.Treeview(ramme, columns=("med", "ord", "slag", "status"), show="headings",
                                selectmode="extended")
        for kol, tekst, bredde in (("med", "Med", 45), ("ord", "Ord", 170), ("slag", "Slag", 200),
                                   ("status", "Status", 380)):
            self.tre.heading(kol, text=tekst)
            self.tre.column(kol, width=bredde, anchor="w", stretch=(kol == "status"))
        self.tre.grid(row=0, column=0, sticky="nsew")
        rull = ttk.Scrollbar(ramme, orient="vertical", command=self.tre.yview)
        rull.grid(row=0, column=1, sticky="ns")
        self.tre.configure(yscrollcommand=rull.set)
        self.tre.bind("<Double-1>", lambda e: self.endre_slag())
        self.tre.bind("<space>", lambda e: self.veksle())
        self.tre.bind("<Delete>", lambda e: self.fjern())

        nede = ttk.Frame(topp)
        nede.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(nede, text="Endre slag…", command=self.endre_slag).pack(side="left")
        ttk.Button(nede, text="Forkort valgte", command=self.forkort).pack(side="left", padx=(6, 0))
        ttk.Button(nede, text="Ta med / hopp over", command=self.veksle).pack(side="left", padx=6)
        ttk.Button(nede, text="Fjern fra listen", command=self.fjern).pack(side="left")
        ttk.Button(nede, text="Lukk", command=self.vindu.destroy).pack(side="right")
        self.legg_knapp = ttk.Button(nede, text="Legg til", command=self.legg_til)
        self.legg_knapp.pack(side="right", padx=6)
        ttk.Label(topp, text="Dobbeltklikk for å endre et slag. Mellomrom slår av/på om ordet tas med. "
                             "«Forkort valgte» bruker endelser (potetene → PO/TET/NE) eller tar bort e-stavelser "
                             "(badeball → PVAD/PVAL).",
                  foreground="#666").grid(row=5, column=0, sticky="w", pady=(6, 0))

    # ------------------------------------------------------------ forslag
    @staticmethod
    def les_ord(tekst):
        ut, sett = [], set()
        for w in re.split(r"[\s,;]+", tekst):
            w = w.strip(".:!?()[]{}\"'«»")
            if w and w.lower() not in sett:
                sett.add(w.lower())
                ut.append(w)
        return ut

    def vis_forslag(self):
        ord_ = self.les_ord(self.tekst.get("1.0", "end"))
        self.tre.delete(*self.tre.get_children())
        self.rader = {}
        if not ord_:
            self.info.config(text="Ingen ord å vise.")
            return
        alle = self.app.alle()
        kjente = {}
        for slag, o in alle.items():
            kjente.setdefault(o.lower(), slag)
        ny, rapport = G.lag_ordbok(ord_, eksisterende=alle)
        nye = {o: s for s, o in ny.items() if s not in alle}
        grunn = {}
        for o, slag, beste, eier in rapport["stjerne"]:
            grunn[o] = f"ny – fikk {slag} fordi {beste} brukes av «{eier}»"
        for o, slag, eier in rapport["manuell"]:
            grunn[o] = f"konflikt må løses manuelt: {slag} brukes av «{eier}»"
        for o, komb in rapport["manuelt_skrives"]:
            grunn[o] = f"må skrives manuelt ({komb}) – dobbeltklikk og skriv slaget"
        for o, hvorfor in rapport["kan_ikke_skrives"]:
            grunn[o] = f"kan ikke skrives: {hvorfor} – dobbeltklikk og skriv slaget"
        for o, slag in rapport["ingen_plass"]:
            grunn[o] = f"ingen ledig skrivemåte ({slag} er opptatt) – dobbeltklikk og skriv slaget"
        for nr, o in enumerate(ord_):
            iid = str(nr)
            if o in nye:
                rad = {"ord": o, "slag": nye[o], "status": grunn.get(o, "ny"), "ok": True}
            elif o.lower() in kjente:
                rad = {"ord": o, "slag": kjente[o.lower()], "status": "finnes allerede", "ok": False,
                       "finnes": True}
            else:
                rad = {"ord": o, "slag": "", "status": grunn.get(o, "ingen forslag"), "ok": False}
            self.rader[iid] = rad
            self.tre.insert("", "end", iid=iid)
            self.vis_rad(iid)
        self.oppdater_info()

    def vis_rad(self, iid):
        r = self.rader[iid]
        merke = "✓" if r["ok"] else "–"
        self.tre.item(iid, values=(merke, r["ord"], r["slag"], r["status"]))

    def oppdater_info(self):
        med = sum(1 for r in self.rader.values() if r["ok"])
        uten = sum(1 for r in self.rader.values() if not r["ok"] and not r.get("finnes"))
        finnes = sum(1 for r in self.rader.values() if r.get("finnes"))
        tekst = f"{med} tas med"
        if uten:
            tekst += f", {uten} mangler slag eller er slått av"
        if finnes:
            tekst += f", {finnes} finnes allerede"
        self.info.config(text=tekst)
        self.legg_knapp.config(text=f"Legg til {med} ord" if med else "Legg til")

    # ------------------------------------------------------------ redigering
    def valgte(self):
        return list(self.tre.selection())

    def opptatt_av(self, slag, iid):
        """Hvem som bruker slaget: ordbøkene eller en annen rad som tas med."""
        eier, _ = self.app.eier(slag)
        if eier and eier.lower() != self.rader[iid]["ord"].lower():
            return eier
        for annen, r in self.rader.items():
            if annen != iid and r["ok"] and r["slag"] == slag:
                return r["ord"]
        return None

    def endre_slag(self):
        valgt = self.valgte()
        if not valgt:
            return
        iid = valgt[0]
        r = self.rader[iid]
        svar = simpledialog.askstring("Endre slag", f"Slag for «{r['ord']}» (f.eks. VEU-L/-L):",
                                      initialvalue=r["slag"], parent=self.vindu)
        if svar is None:
            return
        slag = G.normaliser_slag(svar)
        if slag is None:
            messagebox.showerror("Ugyldig slag", f"«{svar}» er ikke et gyldig slag.", parent=self.vindu)
            return
        eier = self.opptatt_av(slag, iid)
        if eier and not messagebox.askyesno(
                "Slaget er opptatt", f"{slag} brukes allerede av «{eier}». Bruke det likevel?",
                parent=self.vindu):
            return
        r.update(slag=slag, ok=True, finnes=False,
                 status="eget slag" + (f" (overstyrer «{eier}»)" if eier else ""))
        self.vis_rad(iid)
        self.oppdater_info()

    def forkort(self):
        """Gir valgte ord det korteste ledige forkortede slaget (færrest stavelser fjernet først)."""
        valgt = self.valgte()
        if not valgt:
            self.info.config(text="Velg ett eller flere ord i tabellen først.")
            return
        uten = []
        for iid in valgt:
            r = self.rader[iid]
            andre = {a["slag"]: a["ord"] for i, a in self.rader.items() if i != iid and a["ok"] and a["slag"]}

            class Oppslag:  # ordbøkene + de andre radene som tas med
                @staticmethod
                def get(slag, standard=None):
                    return self.app.get(slag) or andre.get(slag, standard)

            ledige = [f for f in G.forkortelser(r["ord"], Oppslag, slag_for=self.app.slag_for) if not f[2]]
            if not ledige:
                uten.append(r["ord"])
                continue
            slag, fjernet, _, deler, hvordan = ledige[0]
            tekst = f"forkortet (−{fjernet} stavelse{'r' if fjernet > 1 else ''}): {hvordan}"
            if deler and all(deler):
                tekst += f", hver for seg: {' + '.join(deler)}"
            r.update(slag=slag, ok=True, finnes=False, status=tekst)
            self.vis_rad(iid)
        self.oppdater_info()
        if uten:
            self.info.config(text=f"Fant ingen ledig forkortelse for: {', '.join(uten)}")

    def veksle(self):
        for iid in self.valgte():
            r = self.rader[iid]
            if r["slag"]:
                r["ok"] = not r["ok"]
                self.vis_rad(iid)
        self.oppdater_info()

    def fjern(self):
        for iid in self.valgte():
            self.rader.pop(iid, None)
            self.tre.delete(iid)
        self.oppdater_info()

    def legg_til(self):
        valgt = [r for r in self.rader.values() if r["ok"] and r["slag"]]
        if not valgt:
            messagebox.showinfo("Legg til", "Ingen ord er valgt.", parent=self.vindu)
            return
        endring = self.app.ny_endring(f"la til {len(valgt)} ord")
        for r in valgt:
            self.app.sett_slag(endring, self.app.ordbok, r["slag"], r["ord"])
        self.app.lagre_endring(endring)
        self.app.merk_endret()
        self.app.oppdater_liste()
        self.app.vis_forslag()
        self.app.sett_status(f"La til {len(valgt)} ord. Husk å lagre (Ctrl+S).")
        for iid, r in list(self.rader.items()):
            if r["ok"]:
                r.update(ok=False, finnes=True, status="lagt til")
                self.vis_rad(iid)
        self.oppdater_info()


def main():
    rot = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    try:
        App(rot)
    except Exception:
        messagebox.showerror("Feil ved oppstart", traceback.format_exc())
        raise
    rot.mainloop()


if __name__ == "__main__":
    main()
