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
from tkinter import filedialog, messagebox, ttk

MAPPE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, MAPPE)
import generator as G  # noqa: E402

MAKS_RADER = 3000


def les_json(sti):
    if not sti or not os.path.exists(sti):
        return {}
    with open(sti, encoding="utf-8") as f:
        return json.load(f)


class App:
    def __init__(self, rot):
        self.rot = rot
        self.sti = os.path.join(MAPPE, "egne_ord.json")
        self.hoved_sti = os.path.join(MAPPE, "norsk.json")
        self.ordbok = les_json(self.sti)
        self.hoved = les_json(self.hoved_sti)
        vipe = os.path.join(MAPPE, "vipe_main.json")
        if os.path.exists(vipe):
            self.hoved = {**les_json(vipe), **self.hoved}
            self.hoved_sti += " + vipe_main.json"
        self.endret = False
        self.redigerer = None  # slaget som redigeres, eller None
        # uttalefil fra lag_uttale.py (NB Uttale): skriv ord etter uttale hvis den finnes
        self.uttale_sti = os.path.join(MAPPE, "uttale_nb.tsv")
        self.uttale_antall = G.last_uttale(self.uttale_sti) if os.path.exists(self.uttale_sti) else 0

        rot.geometry("980x620")
        rot.minsize(800, 480)
        rot.protocol("WM_DELETE_WINDOW", self.avslutt)
        self.lag_meny()
        self.lag_vindu()
        rot.bind("<Control-s>", lambda e: self.lagre())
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
        fil.add_command(label="Lagre", accelerator="Ctrl+S", command=self.lagre)
        fil.add_command(label="Lagre som…", command=self.lagre_som)
        fil.add_separator()
        fil.add_command(label="Velg ordbøker å sjekke mot (f.eks. Vipe)…", command=self.velg_hoved)
        fil.add_command(label="Importer ordliste…", command=self.importer)
        fil.add_separator()
        fil.add_command(label="Avslutt", command=self.avslutt)
        meny.add_cascade(label="Fil", menu=fil)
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
        self.forslag = tk.Listbox(v, height=8, font=("Consolas", 11), activestyle="none", exportselection=False)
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
        self.sok_var.trace_add("write", lambda *a: self.oppdater_liste())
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
        """Oppslag i egne ord og så hovedordboken (uten å kopiere dem)."""
        return self.ordbok.get(slag) or self.hoved.get(slag, standard)

    def eier(self, slag):
        if slag in self.ordbok:
            return self.ordbok[slag], "egne"
        if slag in self.hoved:
            return self.hoved[slag], "hoved"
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
        forslag = G.foreslaa(ord_, self)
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
        if self.redigerer and self.redigerer != slag:
            self.ordbok.pop(self.redigerer, None)
        self.ordbok[slag] = ord_
        self.merk_endret()
        handling = "Endret" if self.redigerer else "La til"
        self.sett_status(f"{handling}: {slag} → {ord_}")
        self.tom_skjema()
        self.oppdater_liste(marker=slag)

    def tom_skjema(self):
        self.redigerer = None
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
            self.tre.insert("", "end", iid=iid, values=(ord_, slag, "egne" if navn == "egne" else "hoved"))
        tekst = f"{len(self.ordbok)} egne ord"
        if len(rader) > MAKS_RADER:
            tekst += f"  (viser {MAKS_RADER} av {len(rader)} treff – søk for å snevre inn)"
        self.antall.config(text=tekst)
        if marker and self.tre.exists(f"egne\t{marker}"):
            self.tre.selection_set(f"egne\t{marker}")
            self.tre.see(f"egne\t{marker}")

    def valgte(self):
        return [tuple(iid.split("\t", 1)) for iid in self.tre.selection()]

    def rediger_valgt(self, _=None):
        valgt = self.valgte()
        if not valgt:
            return
        navn, slag = valgt[0]
        ord_ = (self.ordbok if navn == "egne" else self.hoved)[slag]
        self.redigerer = slag if navn == "egne" else None
        self.legg_knapp.config(text="Lagre endring" if self.redigerer else "Legg til")
        self.ord_var.set(ord_)
        self.slag_var.set(slag)
        self.slag_felt.focus_set()
        self.sett_status(f"Redigerer {slag} → {ord_}" if self.redigerer
                         else f"«{ord_}» er fra hovedordboken – Legg til lager en egen oppføring.")

    def slett_valgt(self):
        egne = [slag for navn, slag in self.valgte() if navn == "egne"]
        if not egne:
            self.sett_status("Bare egne ord kan slettes her.")
            return
        tekst = f"{egne[0]} → {self.ordbok[egne[0]]}" if len(egne) == 1 else f"{len(egne)} oppføringer"
        if not messagebox.askyesno("Slett", f"Slette {tekst} fra dine egne ord?"):
            return
        for slag in egne:
            self.ordbok.pop(slag, None)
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
            self.lagre()
            self.oppdater_liste()

    def aapne(self):
        if not self.spor_lagre():
            return
        sti = filedialog.askopenfilename(initialdir=MAPPE, filetypes=[("Plover-ordbok", "*.json")])
        if sti:
            try:
                self.ordbok = les_json(sti)
            except Exception as e:
                messagebox.showerror("Kunne ikke åpne", str(e))
                return
            self.sti, self.endret = sti, False
            self.oppdater_tittel()
            self.oppdater_liste()
            self.vis_forslag()
            self.sett_status(f"Åpnet {sti}")

    def velg_hoved(self):
        stier = filedialog.askopenfilenames(initialdir=MAPPE, filetypes=[("Plover-ordbok", "*.json")],
                                            title="Ordbøker å sjekke konflikter mot (velg en eller flere)")
        if stier:
            self.hoved = {}
            for sti in reversed(stier):  # den første valgte går foran
                self.hoved.update(les_json(sti))
            self.hoved_sti = " + ".join(os.path.basename(s) for s in stier)
            self.oppdater_tittel()
            self.oppdater_liste()
            self.vis_forslag()

    def lagre(self):
        try:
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
            self.ordbok.update(nye)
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

    def avslutt(self):
        if self.spor_lagre():
            self.rot.destroy()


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
