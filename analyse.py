"""Fastrenteandelen følger ikke længere renteforskellen

Ét script, der gør det automatisk: henter de nyeste tal fra Danmarks Statistiks API
(tabel DNRNURI), tjekker dem, regner og laver tre figurer og en kort note som PDF.
Alt gemmes i mappen output/:
- note.pdf: noten, hvor alle tal i teksten kommer direkte fra data
- figur1_laanetyper.png, figur2_renter.png og figur3_sammenhaeng.png
- kvartalstal.csv med tallene bag figurerne

Kræver kun pandas og matplotlib (følger med Anaconda) og en internetforbindelse.
Kør:  python analyse.py
"""

import re
import textwrap
from pathlib import Path

try:
    import matplotlib.pyplot as plt
    import pandas as pd
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.lines import Line2D
    from matplotlib.patches import Rectangle
except ModuleNotFoundError as fejl:
    raise SystemExit(f"Scriptet mangler pakken '{fejl.name}'. Installér med:  pip install pandas matplotlib")

# Mappen ved siden af scriptet, uanset hvor terminalen står, når scriptet køres.
# I en notebook findes __file__ ikke, og så bruges den mappe, man står i.
try:
    OUTPUT = Path(__file__).parent / "output"
except NameError:
    OUTPUT = Path.cwd() / "output"
KILDE = "Kilde: Danmarks Statistik (tabel DNRNURI) og egne beregninger"
BLAA, ORANGE, GROEN = "#257de0", "#f47230", "#00b894"

TITEL = "Fastrenteandelen følger ikke længere renteforskellen"
FORFATTER = "Mikkel Broberg Wichmann"
GITHUB = "https://github.com/MikkelWichmann/fastrenteandel"
MAANEDER = ["januar", "februar", "marts", "april", "maj", "juni", "juli",
            "august", "september", "oktober", "november", "december"]

plt.rcParams.update({
    "font.family": "DejaVu Sans",  # følger med matplotlib, så noten ser ens ud på alle computere
    "pdf.fonttype": 42,            # skriften lægges ind i PDF'en som TrueType, så teksten står skarpt
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#e6e6e6",
    "lines.linewidth": 2,
    "font.size": 10,
})


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------

# Danmarks Statistiks API. Koderne står på statistikbanken.dk/DNRNURI
URL = (
    "https://api.statbank.dk/v1/data/DNRNURI/CSV"
    "?lang=en"                  # engelsk giver punktum som decimaltegn
    "&valuePresentation=Code"   # korte koder i stedet for lange tekster
    "&DATA=AL50FORO,AL51EFFR"   # nye lån (mio. kr.) og effektiv rente inkl. bidrag (pct.)
    "&INDSEK=1400"              # husholdninger
    "&VALUTA=Z01"               # alle valutaer
    "&RENTFIX=ALLE,M1A,S10A"    # alle lån, rente fast i højst 1 år, rente fast i over 10 år
    "&Tid=*"                    # alle måneder
)


def hent_data() -> pd.DataFrame:
    """Hent tallene direkte fra API'et. Der gemmes ingen datafil."""
    # Svaret er semikolonsepareret, og ".." betyder, at tallet mangler
    try:
        raa = pd.read_csv(URL, sep=";", na_values="..", encoding="utf-8-sig")
    except OSError as fejl:  # fx ingen internetforbindelse
        raise SystemExit(f"Kunne ikke hente data fra Danmarks Statistik: {fejl}")
    print(f"Hentede {len(raa)} rækker. Seneste måned med tal: {raa.dropna()['TID'].max()}")
    return raa


def lav_maanedstal(raa: pd.DataFrame) -> pd.DataFrame:
    """Lav én kolonne pr. serie med månedstal."""
    raa = raa.dropna(subset=["INDHOLD"])                      # fjern de tomme ("..") rækker
    raa = raa.assign(dato=pd.to_datetime(raa["TID"], format="%YM%m"))  # "2026M10" bliver til 2026-10-01
    bred = raa.pivot_table(index="dato", columns=["DATA", "RENTFIX"], values="INDHOLD")

    md = pd.DataFrame({
        "udlaan_alle": bred[("AL50FORO", "ALLE")],     # mio. kr.
        "udlaan_variabel": bred[("AL50FORO", "M1A")],  # renten er fast i højst 1 år
        "udlaan_fast": bred[("AL50FORO", "S10A")],     # renten er fast i over 10 år
        "rente_variabel": bred[("AL51EFFR", "M1A")],   # pct. inkl. bidrag
        "rente_fast": bred[("AL51EFFR", "S10A")],
    })

    # API'et sender også renten for alle lån, som går tilbage til 2003. De fem serier,
    # vi bruger, starter først i oktober 2013, så vi starter i den første måned, hvor
    # alle fem har tal. Huller senere i perioden bliver fanget af tjek_data.
    foerste_maaned = md.dropna().index.min()
    return md.loc[foerste_maaned:]


def tjek_data(md: pd.DataFrame) -> None:
    """Simple kontroller, så fejl i data ikke sniger sig ind i figurerne."""
    assert md.notna().all().all(), "Der mangler tal"

    alle_maaneder = pd.date_range(md.index.min(), md.index.max(), freq="MS")
    assert len(alle_maaneder) == len(md), "Der mangler måneder"

    rest = md["udlaan_alle"] - md["udlaan_variabel"] - md["udlaan_fast"]
    assert (rest >= 0).all(), "Delene er større end totalen"

    for kolonne in ["rente_variabel", "rente_fast"]:
        assert md[kolonne].between(-1, 15).all(), f"Mærkelige værdier i {kolonne}"


# ---------------------------------------------------------------------------
# Beregninger
# ---------------------------------------------------------------------------

def lav_kvartalstal(md: pd.DataFrame) -> pd.DataFrame:
    """Kvartalstal: summen af nye lån og gennemsnittet af renterne.

    Mange lån udbetales lige før en termin (1/1, 1/4, 1/7 og 1/10), så
    månedstallene svinger meget. Kvartaler glatter det ud.
    """
    # "QS" samler månederne i kvartaler, dateret til kvartalets første dag
    kv = md[["udlaan_alle", "udlaan_variabel", "udlaan_fast"]].resample("QS").sum()
    kv[["rente_variabel", "rente_fast"]] = md[["rente_variabel", "rente_fast"]].resample("QS").mean()
    kv = kv[md["udlaan_alle"].resample("QS").count() == 3]  # kun hele kvartaler

    # Lån med rente fast i 1-10 år (fx F3 og F5) er resten
    kv["udlaan_mellem"] = kv["udlaan_alle"] - kv["udlaan_variabel"] - kv["udlaan_fast"]
    for laan in ["variabel", "mellem", "fast"]:
        kv[f"andel_{laan}"] = 100 * kv[f"udlaan_{laan}"] / kv["udlaan_alle"]

    # Renteforskellen: fast minus variabel rente (pct.-point). Den er ikke kun en pris for
    # sikkerhed, for den lange rente indeholder også markedets forventning til den korte rente.
    kv["renteforskel"] = kv["rente_fast"] - kv["rente_variabel"]
    return kv


def regression(kv: pd.DataFrame, fra: str, til=None, lags: int = 4) -> dict:
    """OLS af andelen med fast rente på renteforskellen: andel_fast = a + b * renteforskel.

    til=None betyder til og med seneste kvartal. Intervallet er hældningen ± 2 standardfejl,
    hvilket omtrent svarer til et 95 %-interval. Kvartalstallene hænger sammen over tid, så
    der beregnes også en Newey-West-standardfejl med `lags` kvartalers forsinkelse.
    """
    udsnit = kv.loc[fra:til]
    x, y = udsnit["renteforskel"], udsnit["andel_fast"]
    xc = x - x.mean()                                        # x målt fra gennemsnittet
    sxx = (xc**2).sum()

    b = (xc * (y - y.mean())).sum() / sxx
    a = y.mean() - b * x.mean()
    rest = y - (a + b * x)                                   # residualerne
    std_fejl = ((rest**2).sum() / (len(x) - 2) / sxx) ** 0.5
    r2 = 1 - (rest**2).sum() / ((y - y.mean()) ** 2).sum()

    # Newey-West: som den almindelige formel, men residualer, der ligger tæt i tid, må gerne
    # hænge sammen. Bidraget fra lag l vægtes med 1 - l / (lags + 1).
    u = (xc * rest).to_numpy()
    s = (u**2).sum()
    for lag in range(1, lags + 1):
        s += 2 * (1 - lag / (lags + 1)) * (u[lag:] * u[:-lag]).sum()
    std_fejl_nw = (s / sxx**2) ** 0.5

    return {
        "periode": f"{udsnit.index[0].year}-{udsnit.index[-1].year}",
        "fra": fra,
        "til": til,
        "kvartaler": len(udsnit),
        "konstant": a,
        "haeldning": b,
        "std_fejl": std_fejl,
        "std_fejl_nw": std_fejl_nw,
        "interval": (b - 2 * std_fejl, b + 2 * std_fejl),
        "r2": r2,
        "gns_renteforskel": x.mean(),
    }


def test_brud(foer: dict, efter: dict, noegle: str = "std_fejl") -> tuple:
    """Hvor mange standardfejl er hældningen ændret? De to perioder er uafhængige stikprøver,
    så standardfejlen på forskellen er kvadratroden af summen af de kvadrerede standardfejl."""
    forskel = efter["haeldning"] - foer["haeldning"]
    std_fejl = (foer[noegle] ** 2 + efter[noegle] ** 2) ** 0.5
    return forskel, std_fejl, forskel / std_fejl


def dk(tal: float, decimaler: int = 1) -> str:
    """Skriv et tal med dansk decimalkomma, fx 0,68."""
    return f"{tal:.{decimaler}f}".replace(".", ",")


def r2_tekst(r2: float, mellemrum: bool = True) -> str:
    """R² med to decimaler. Er det så tæt på nul, at det ville stå som 0,00, skrives under 0,01."""
    if r2 < 0.005:
        return "under 0,01" if mellemrum else "<0,01"
    return dk(r2, 2)


# ---------------------------------------------------------------------------
# Figurer
# ---------------------------------------------------------------------------

def gem_figur(fig: plt.Figure, navn: str) -> None:
    fig.text(0.01, -0.02, KILDE, fontsize=8, color="#666666")
    fig.savefig(OUTPUT / navn, dpi=200, bbox_inches="tight")
    plt.close(fig)


def figur_laanetyper(kv: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.stackplot(
        kv.index, kv["andel_variabel"], kv["andel_mellem"], kv["andel_fast"],
        colors=[ORANGE, GROEN, BLAA], edgecolor="white", linewidth=1,
        labels=["Højst 1 år (fx F1, F-kort)", "1-10 år (fx F3, F5)", "Over 10 år (fast rente)"],
    )
    ax.set_ylim(0, 100)
    ax.set_xlim(kv.index[0], kv.index[-1])
    ax.grid(False)
    ax.set_ylabel("Andel af nye lån til husholdninger (%)")
    ax.set_title("Hvor længe er renten fast på husholdningernes nye lån?", loc="left", fontweight="bold", pad=28)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, borderaxespad=0.3)
    gem_figur(fig, "figur1_laanetyper.png")


def figur_renter(kv: pd.DataFrame) -> None:
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    ax1.plot(kv.index, kv["rente_fast"], color=BLAA, label="Fast rente i over 10 år")
    ax1.plot(kv.index, kv["rente_variabel"], color=ORANGE, label="Rente fast i højst 1 år")
    ax1.set_ylabel("Effektiv rente inkl. bidrag (%)")
    ax1.set_title("Fast og variabel rente på husholdningernes nye lån", loc="left", fontweight="bold")
    ax1.legend(frameon=False)

    ax2.plot(kv.index, kv["renteforskel"], color="#333333")
    ax2.axhline(0, color="#999999", linewidth=1)
    ax2.set_ylabel("Renteforskel\n(pct.-point)")
    gem_figur(fig, "figur2_renter.png")


def figur_sammenhaeng(kv: pd.DataFrame, resultater: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(7, 5))
    for res, farve in zip(resultater, [BLAA, ORANGE]):
        udsnit = kv.loc[res["fra"]:res["til"]]
        r2 = r2_tekst(res["r2"], mellemrum=False)
        ax.scatter(udsnit["renteforskel"], udsnit["andel_fast"], color=farve, s=30,
                   label=f"{res['periode']}: hældning {dk(res['haeldning'])}, "
                         f"R² {r2 if r2.startswith('<') else '= ' + r2}")
        x = udsnit["renteforskel"].sort_values()
        ax.plot(x, res["konstant"] + res["haeldning"] * x, color=farve)

    # Markér det seneste kvartal med en ring
    seneste = kv.index[-1]
    ax.scatter(kv["renteforskel"].iloc[-1], kv["andel_fast"].iloc[-1], s=110, facecolors="none",
               edgecolors="#333333", label=f"Seneste kvartal ({seneste.quarter}. kvt. {seneste.year})")

    ax.set_xlabel("Renteforskel: fast minus variabel rente (pct.-point)")
    ax.set_ylabel("Andel af nye lån med fast rente (%)")
    ax.set_title("Følger fastrenteandelen renteforskellen?", loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="upper right")
    gem_figur(fig, "figur3_sammenhaeng.png")


# ---------------------------------------------------------------------------
# Noten (PDF)
#
# Noten er en liste af blokke: ("overskrift", tekst), ("tekst", tekst),
# ("figur", (filnavn, bredde)) osv. skriv_pdf sætter blokkene på A4-sider
# oppefra og ned og starter en ny side, når der ikke er plads til næste blok.
# Alle mål er i mm, målt fra sidens øverste venstre hjørne.
# ---------------------------------------------------------------------------

SIDE_B, SIDE_H = 210, 297                    # A4 i mm
VENSTRE, TOP, BUND = 18, 16, 22              # margener i mm
BREDDE = SIDE_B - 2 * VENSTRE                # 174 mm til tekst og figurer
MOERKEBLAA, LYSEBLAA = "#0b2a4a", "#eef3f8"
PT = 25.4 / 72                               # ét typografisk punkt i mm
LINJEAFSTAND = 1.4                           # med DejaVu Sans fylder en linje 1,4 gange skriftstørrelsen

# Skriftstørrelse (pt), tegn pr. linje og luft efter blokken (mm) for hver slags tekst
STIL = {
    "titel": {"size": 16.5, "weight": "bold", "color": MOERKEBLAA, "tegn": 52, "efter": 1.5},
    "undertitel": {"size": 9, "weight": "normal", "color": "#555555", "tegn": 95, "efter": 6},
    "overskrift": {"size": 12, "weight": "bold", "color": MOERKEBLAA, "tegn": 64, "efter": 1.5},
    "tekst": {"size": 9.5, "weight": "normal", "color": "#1a1a1a", "tegn": 90, "efter": 2.5},
    "punkt": {"size": 9.5, "weight": "normal", "color": "#1a1a1a", "tegn": 82, "efter": 1.5},
}
TABEL_KOLONNER = [(0, "left"), (50, "right"), (72, "right"), (112, "right"), (128, "right"), (150, "right")]
TABEL_RAEKKE = 5.5                           # mm pr. tabelrække


def linjer(tekst: str, slags: str) -> list[str]:
    # Hårde mellemrum, så fx "32 %", "1 år" og "R² = 0,68" aldrig deles over to linjer
    tekst = tekst.replace(" = ", "\u00a0=\u00a0").replace("R² under ", "R²\u00a0under\u00a0")
    tekst = re.sub(r"(\d) (?=%|år\b)", "\\1\u00a0", tekst)
    return textwrap.wrap(tekst, STIL[slags]["tegn"], break_on_hyphens=False)


def tekst_hoejde(tekst: str, slags: str) -> float:
    stil = STIL[slags]
    return len(linjer(tekst, slags)) * stil["size"] * LINJEAFSTAND * PT + stil["efter"]


def figur_hoejde(navn: str, bredde: float) -> float:
    hoejde_px, bredde_px = plt.imread(OUTPUT / navn).shape[:2]
    return bredde * hoejde_px / bredde_px


def blok_hoejde(slags: str, indhold) -> float:
    """Hvor mange mm blokken fylder på siden."""
    if slags == "figur":
        return figur_hoejde(*indhold) + 4
    if slags == "tabel":
        return len(indhold) * TABEL_RAEKKE + 5
    if slags == "boks":
        overskrift, punkter = indhold
        return 8 + tekst_hoejde(overskrift, "overskrift") + sum(tekst_hoejde(p, "punkt") for p in punkter) + 6
    luft_foer = 4 if slags == "overskrift" else 0
    return luft_foer + tekst_hoejde(indhold, slags)


def skriv(side: plt.Figure, x: float, y: float, tekst: str, slags: str) -> float:
    """Skriv tekst med øverste kant y mm fra toppen. Giver y under teksten tilbage."""
    stil = STIL[slags]
    side.text(x / SIDE_B, 1 - y / SIDE_H, "\n".join(linjer(tekst, slags)), va="top",
              fontsize=stil["size"], fontweight=stil["weight"], color=stil["color"],
              linespacing=LINJEAFSTAND)
    return y + tekst_hoejde(tekst, slags)


def tegn_blok(side: plt.Figure, slags: str, indhold, y: float) -> float:
    """Tegn én blok med øverste kant y mm fra toppen. Giver y under blokken tilbage."""
    if slags == "figur":
        navn, bredde = indhold
        hoejde = figur_hoejde(navn, bredde)
        x = VENSTRE + (BREDDE - bredde) / 2                  # centrer figuren
        ax = side.add_axes([x / SIDE_B, 1 - (y + hoejde) / SIDE_H, bredde / SIDE_B, hoejde / SIDE_H])
        ax.imshow(plt.imread(OUTPUT / navn))
        ax.axis("off")
        return y + hoejde + 4

    if slags == "tabel":
        for nr, raekke in enumerate(indhold):
            for (x, retning), celle in zip(TABEL_KOLONNER, raekke):
                side.text((VENSTRE + x) / SIDE_B, 1 - (y + 4) / SIDE_H, celle, ha=retning, fontsize=8.5,
                          fontweight="bold" if nr == 0 else "normal")
            y += TABEL_RAEKKE
            side.add_artist(Line2D([VENSTRE / SIDE_B, (VENSTRE + TABEL_KOLONNER[-1][0]) / SIDE_B], [1 - y / SIDE_H] * 2,
                                   transform=side.transFigure, color="#cfd8e3", linewidth=0.6))
        return y + 5

    if slags == "boks":                                      # "Kort fortalt" på lys baggrund
        overskrift, punkter = indhold
        hoejde = blok_hoejde(slags, indhold) - 6
        side.add_artist(Rectangle((VENSTRE / SIDE_B, 1 - (y + hoejde) / SIDE_H), BREDDE / SIDE_B,
                                  hoejde / SIDE_H, transform=side.transFigure, color=LYSEBLAA, zorder=0))
        y = skriv(side, VENSTRE + 4, y + 4, overskrift, "overskrift")
        for punkt in punkter:
            skriv(side, VENSTRE + 5, y, "•", "punkt")
            y = skriv(side, VENSTRE + 9, y, punkt, "punkt")
        return y + 4 + 6

    if slags == "overskrift" and y > TOP:
        y += 4                                               # luft over overskrifter
    return skriv(side, VENSTRE, y, indhold, slags)


def afslut_side(pdf: PdfPages, side: plt.Figure, nr: int) -> None:
    """Sidefod med navn og sidetal, og gem siden i PDF'en."""
    for x, tekst, retning in [(VENSTRE, f"{FORFATTER} · {TITEL}", "left"),
                              (SIDE_B - VENSTRE, f"Side {nr}", "right")]:
        side.text(x / SIDE_B, 10 / SIDE_H, tekst, ha=retning, fontsize=7, color="#777777")
    pdf.savefig(side, dpi=200)
    plt.close(side)


def skriv_pdf(blokke: list[tuple], sti: Path) -> None:
    """Sæt blokkene på A4-sider oppefra og ned og gem dem som én PDF."""
    with PdfPages(sti, metadata={"Title": TITEL, "Author": FORFATTER}) as pdf:
        side, y, nr = None, 0.0, 0
        for i, (slags, indhold) in enumerate(blokke):
            plads = blok_hoejde(slags, indhold)
            if slags == "overskrift" and i + 1 < len(blokke):
                plads += blok_hoejde(*blokke[i + 1])         # en overskrift må ikke stå alene nederst
            if side is None or y + plads > SIDE_H - BUND:
                if side is not None:
                    afslut_side(pdf, side, nr)
                side, y, nr = plt.figure(figsize=(SIDE_B / 25.4, SIDE_H / 25.4)), TOP, nr + 1
            y = tegn_blok(side, slags, indhold, y)
        afslut_side(pdf, side, nr)


def lav_note(md: pd.DataFrame, kv: pd.DataFrame, resultater: list[dict]) -> None:
    """Skriv noten som PDF. Alle tal i teksten kommer fra analysen, så noten følger med data.

    Fortolkningen er skrevet i hånden, så den skal læses igennem, når der kommer nye tal.
    """
    foer, efter = resultater                     # 2013-2021 og fra 2022
    aar_foer = kv.loc["2013":"2021"]
    to_aar = kv.tail(8)                          # de seneste otte kvartaler
    top = kv["andel_fast"].idxmax()
    andel_nu, forskel_nu = kv["andel_fast"].iloc[-1], kv["renteforskel"].iloc[-1]
    andel_ventet = foer["konstant"] + foer["haeldning"] * forskel_nu  # hvad 2013-2021-linjen siger
    mere_mindre = "mindre" if andel_nu < andel_ventet else "mere"
    # En stejlere linje giver en højere forventet andel, når renteforskellen er under gennemsnittet
    hoejt_lavt = "højt" if forskel_nu < foer["gns_renteforskel"] else "lavt"
    kvartal = f"{kv.index[-1].quarter}. kvartal {kv.index[-1].year}"
    foerste = f"{MAANEDER[md.index[0].month - 1]} {md.index[0].year}"
    seneste = f"{MAANEDER[md.index[-1].month - 1]} {md.index[-1].year}"

    # Toppen i renteforskellen under rentestigningerne og niveauet i 2024
    top_forskel = kv.loc["2022":"2023", "renteforskel"].idxmax()
    forskel_2024 = kv.loc["2024", "renteforskel"].mean()

    # Er hældningen ændret? Forskellen målt i standardfejl, almindelige og Newey-West
    aendring, std_aendring, z = test_brud(foer, efter)
    _, _, z_nw = test_brud(foer, efter, "std_fejl_nw")
    r2_efter = r2_tekst(efter["r2"])

    tabel = [["Periode", "Hældning", "Std.fejl", "Interval", "R²", "Kvartaler"]]
    for r in resultater:
        tabel.append([r["periode"], dk(r["haeldning"]), dk(r["std_fejl"]),
                      f"{dk(r['interval'][0])} til {dk(r['interval'][1])}", r2_tekst(r["r2"], mellemrum=False),
                      str(r["kvartaler"])])

    blokke = [
        ("titel", TITEL),
        ("undertitel", f"{FORFATTER} · Data til og med {seneste}"),
        ("boks", ("Kort fortalt", [
            f"Nye fastforrentede lån finansieres med konverterbare obligationer. Andelen af fastforrentede lån er "
            f"faldet fra {dk(aar_foer['andel_fast'].mean(), 0)} % af de nye lån i 2013-2021 til "
            f"{dk(to_aar['andel_fast'].mean(), 0)} % de seneste to år.",
            f"Før 2022 fulgte andelen renteforskellen tæt. Når fast rente var 1 procentpoint dyrere end "
            f"variabel rente, var andelen ca. {dk(-foer['haeldning'], 0)} procentpoint lavere "
            f"(R² = {dk(foer['r2'], 2)}).",
            f"Fra 2022 er sammenhængen væk. Hældningen er {dk(efter['haeldning'])} mod "
            f"{dk(foer['haeldning'])} før, og forskellen svarer til ca. {dk(abs(z), 0)} standardfejl.",
            f"Med sammenhængen fra før 2022 skulle {dk(andel_ventet, 0)} % have haft fast rente i "
            f"{kvartal}. Det faktiske tal var {dk(andel_nu, 0)} %.",
            "Dagens renteforskel er derfor ikke nok til prognoser for udstedelsen. Forventede renter "
            "og omlægninger er oplagte forklaringer, men de kan ikke skilles ad her.",
        ])),

        ("overskrift", f"Fast rente er gået fra {dk(aar_foer['andel_fast'].mean(), 0)} % til "
                       f"{dk(to_aar['andel_fast'].mean(), 0)} % af de nye lån"),
        ("tekst", f"I 2013-2021 havde i gennemsnit {dk(aar_foer['andel_fast'].mean(), 0)} % af "
                  f"husholdningernes nye realkreditlån fast rente i over 10 år. I de seneste to år var "
                  f"andelen {dk(to_aar['andel_fast'].mean(), 0)} %. Den toppede med "
                  f"{dk(kv['andel_fast'].max(), 0)} % i {top.quarter}. kvartal {top.year}."),
        ("tekst", f"Både lån med højst 1 års rentebinding (fx F1 og F-kort) og lån med 1-10 års binding "
                  f"(fx F3 og F5) har taget andele fra fast rente: fra {dk(aar_foer['andel_variabel'].mean(), 0)} % og "
                  f"{dk(aar_foer['andel_mellem'].mean(), 0)} % i 2013-2021 til "
                  f"{dk(to_aar['andel_variabel'].mean(), 0)} % og {dk(to_aar['andel_mellem'].mean(), 0)} % "
                  f"i de seneste to år."),
        ("figur", ("figur1_laanetyper.png", 125)),

        ("overskrift", f"Renteforskellen faldt fra {dk(kv.loc[top_forskel, 'renteforskel'])} procentpoint "
                       f"i {top_forskel.year} til {dk(forskel_2024)} i 2024"),
        ("tekst", f"Renteforskellen er her den effektive rente inkl. bidrag på lån med fast rente minus "
                  f"renten på lån med højst 1 års rentebinding. I 2013-2021 lå den mellem "
                  f"{dk(aar_foer['renteforskel'].min())} og {dk(aar_foer['renteforskel'].max())} procentpoint. "
                  f"I {top_forskel.quarter}. kvartal {top_forskel.year} toppede den med "
                  f"{dk(kv.loc[top_forskel, 'renteforskel'])} procentpoint. I 2024 var den nede på "
                  f"{dk(forskel_2024)} procentpoint, fordi de korte renter var steget mere end de lange. "
                  f"I {kvartal} var den {dk(forskel_nu, 2)} procentpoint."),
        ("figur", ("figur2_renter.png", 125)),

        ("overskrift", "Fra 2022 kan sammenhængen ikke genfindes"),
        ("tekst", f"Fra 2013 til 2021 forklarer renteforskellen {dk(100 * foer['r2'], 0)} % af udsvingene "
                  f"i fastrenteandelen. Fra 2022 er R² "
                  f"{'' if r2_efter.startswith('under') else 'kun '}{r2_efter}. Med {efter['kvartaler']} "
                  f"kvartaler beviser det ikke, at der ingen sammenhæng er. Men hældningen er gået fra "
                  f"{dk(foer['haeldning'])} til {dk(efter['haeldning'])}. Forskellen på {dk(aendring)} er ca. "
                  f"{dk(abs(z), 0)} gange større end usikkerheden på den, og allerede ved 2 gange regnes en "
                  f"ændring normalt for statistisk signifikant"),
        ("tabel", tabel),
        ("figur", ("figur3_sammenhaeng.png", 115)),

        ("overskrift", "Hvad kan forklare bruddet?"),
        ("tekst", "Renteforskellen er ikke kun en pris for sikkerhed. Den lange rente afspejler også, hvad "
                  "markedet venter, at den korte rente bliver. Når renteforhøjelser er ventet, bliver "
                  "forskellen stor, uden at fast rente nødvendigvis er dyr. Når rentefald er ventet, bliver "
                  "den lille, uden at fast rente er billig. Dagens forskel er derfor et dårligt mål for "
                  "prisen på fast rente, netop når renterne skifter retning."),
        ("tekst", "Det passer med de seneste år. I 2022 ventede markedet flere renteforhøjelser, og omkring "
                  "halvdelen valgte fast rente, selvom renteforskellen var over 3 procentpoint. I 2024 var "
                  "det omvendt: Rentefald var ventet, og fast rente tabte andel, selvom den næsten ikke "
                  "var dyrere end variabel rente."),
        ("tekst", "Et andet bud er omlægninger, som tallene også tæller med. Fastrenteandelen toppede i "
                  "2019, da mange lagde deres fastforrentede lån om til lavere rente, og i 2022 indfriede "
                  "mange gamle lån til kurser langt under 100. Når den lange rente falder, bliver "
                  "renteforskellen mindre, og samtidig lægger mange om fra fast til fast rente. En del af "
                  "sammenhængen før 2022 kan derfor skyldes konverteringer, og ikke et egentligt lånevalg."),
        ("tekst", "De to forklaringer kan ikke skilles ad med disse data, for Danmarks Statistiks tal "
                  "skiller ikke omlægninger fra nye lån. 2022 passer på begge: Der var både ventede "
                  "renteforhøjelser og mange opkonverteringer. Data, der skiller omlægninger fra egentlige "
                  "nye lån, fx fra realkreditinstitutterne selv, ville kunne afgøre det."),

        ("overskrift", f"Fast rente er {mere_mindre} populær, end renteforskellen tilsiger"),
        ("tekst", f"I {kvartal} var renteforskellen {dk(forskel_nu, 2)} procentpoint. Med sammenhængen fra "
                  f"2013-2021 svarer det til en fastrenteandel på {dk(andel_ventet, 0)} %, men den faktiske "
                  f"andel var {dk(andel_nu, 0)} %. Tallet på {dk(andel_ventet, 0)} % skal læses med forbehold: "
                  f"Hvis konverteringsbølgerne står bag en del af sammenhængen før 2022, er tallet sat for "
                  f"{hoejt_lavt}."),
        ("tekst", "Fastforrentede lån finansieres med konverterbare obligationer, så fastrenteandelen har "
                  "stor betydning for udstedelsen af konverterbare. Til prognoser for udstedelsen er dagens "
                  "renteforskel ikke nok. En prognose bør i stedet sammenligne, hvad hver lånetype ventes "
                  "at koste over lånets løbetid, inklusive kursskæring, og tælle omlægninger for sig."),

        ("overskrift", "Data og metode"),
        ("tekst", f"Data er husholdningernes nye realkreditlån fra Danmarks Statistik (tabel DNRNURI), "
                  f"månedligt fra {foerste} til {seneste}. Månederne er lagt sammen til kvartaler: lånene som "
                  f"summer og renterne som gennemsnit. Kun hele kvartaler indgår, så det seneste kvartal er "
                  f"{kvartal}. Nye lån omfatter omlægninger, og tabellen kan ikke skille dem fra egentlige nye "
                  f"lån. Fast rente er rentebinding over 10 år, og variabel rente er højst 1 år."),
         ("tekst", f"Sammenhængen er estimeret med OLS for hver periode, og viser en sammenhæng, ikke en kausal effekt. "
                  f"Intervallet er hældningen ± 2 standardfejl, hvilket omtrent svarer til et "
                  f"95 %-interval. Kvartalstallene hænger sammen over tid, og så kan de almindelige "
                  f"standardfejl være for små. Derfor er de også beregnet med Newey-West standardfejl, som tager højde "
                  f"for det. Så bliver standardfejlen {dk(foer['std_fejl_nw'])} for 2013-2021 og "
                  f"{dk(efter['std_fejl_nw'])} fra 2022, og ændringen i hældningen er ca. "
                  f"{dk(abs(z_nw), 0)} gange større end usikkerheden på den. Konklusionen holder dermed. "),
        ("tekst", f"Noten er lavet med ét Python-script, der henter data direkte fra Danmarks Statistiks API. "
                    f"Koden, som står til baggrund for denne note, kan findes på: {GITHUB}."),
                  
    ]
    skriv_pdf(blokke, OUTPUT / "note.pdf")


# ---------------------------------------------------------------------------
# Kør det hele
# ---------------------------------------------------------------------------

def main() -> None:
    OUTPUT.mkdir(exist_ok=True)

    raa = hent_data()
    md = lav_maanedstal(raa)
    tjek_data(md)
    kv = lav_kvartalstal(md)
    kv.round(3).to_csv(OUTPUT / "kvartalstal.csv")

    # Sammenhængen før og efter rentestigningerne i 2022
    resultater = [regression(kv, "2013", "2021"), regression(kv, "2022")]

    figur_laanetyper(kv)
    figur_renter(kv)
    figur_sammenhaeng(kv, resultater)
    lav_note(md, kv, resultater)
    print(f"Færdig. Noten (note.pdf) og figurerne ligger i {OUTPUT}")


if __name__ == "__main__":
    main()
