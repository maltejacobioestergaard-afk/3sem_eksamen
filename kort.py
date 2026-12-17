"""
app.py  -  Interaktivt kort over aktive virksomheder i Aarhus C (8000)

Læser data/virksomheder_8000.csv (lavet af hent_data.py) og viser:
  * et kort med alle virksomheder, samlet i klynger (mange deler c/o-adresse)
  * filtre og sortering i sidepanelet
  * en valgfri farveregel, fx "ansatte < 20 = grøn, ellers rød"
    (virksomheder uden tal for det valgte felt bliver grå)
  * en sorterbar tabel under kortet

Start:            streamlit run app.py
Med testdata:     streamlit run app.py -- --test   (kør lav_testdata.py først)
"""
import html
import sys
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from folium.plugins import FastMarkerCluster
from streamlit_folium import st_folium

# ----------------------------------------------------------------------------
# Indstillinger
# ----------------------------------------------------------------------------
MAPPE = Path(__file__).resolve().parent
DATAFIL = MAPPE / "data" / "virksomheder_aarhus.csv"
TESTFIL = MAPPE / "data" / "virksomheder_test.csv"

AARHUS_C = (56.1567, 10.2039)  # centrum (ca. Store Torv)

GRØN = "#2e9e44"
RØD = "#d7301f"
GRÅ = "#9e9e9e"
BLÅ = "#3b6fb6"

# Talfelter man kan farve/sortere efter: kolonnenavn -> visningsnavn
TALFELTER = {
    "ansatte": "Ansatte",
    "resultat": "Årets resultat (kr.)",
    "bruttofortjeneste": "Bruttofortjeneste (kr.)",
    "egenkapital": "Egenkapital (kr.)",
    "aktiver": "Aktiver i alt (kr.)",
    "soliditet": "Soliditetsgrad (%)",
    "resultat_aendring": "Ændring i resultat (kr.)",
    "regnskabsaar": "Regnskabsår",
    "afstand_km": "Afstand til centrum (km)",
}

# Faste farveregler: navn -> (felt, betingelse, tærskel)
FORUDINDSTILLINGER = {
    "Overskud / underskud": ("resultat", ">=", 0.0),
    "Under 20 ansatte": ("ansatte", "<", 20.0),
    "Positiv egenkapital": ("egenkapital", ">", 0.0),
    "Soliditetsgrad over 30 %": ("soliditet", ">", 30.0),
    "Resultat steget fra sidste år": ("resultat_aendring", ">", 0.0),
}
BETINGELSER = ["<", "<=", ">", ">=", "=", "!=", "mellem"]
BETINGELSE_TEKST = {"<": "under", "<=": "højst", ">": "over", ">=": "mindst",
                    "=": "lig med", "!=": "forskellig fra", "mellem": "mellem"}

# Kolonner appen forventer. Mangler nogle, oprettes de tomme.
TEKSTKOLONNER = ["cvr", "navn", "adresse", "postnr", "by", "branchekode", "branche",
                 "ansatte_interval", "selskabsform", "registreringsdato", "co"]
TALKOLONNER = ["lat", "lon", "ansatte", "regnskabsaar", "resultat", "bruttofortjeneste",
               "egenkapital", "aktiver", "resultat_forrige", "afstand_km"]


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
def vælg_datafil():
    """Returnerer (sti, besked). --test i kommandolinjen giver testdata."""
    if "--test" in sys.argv:
        return TESTFIL, "Viser FALSKE testdata (--test)."
    if DATAFIL.exists():
        return DATAFIL, None
    if TESTFIL.exists():
        return TESTFIL, ("Fandt ikke %s, så der vises FALSKE testdata. "
                         "Kør hent_data.py for at hente rigtige data." % DATAFIL.name)
    return None, None


@st.cache_data(show_spinner="Indlæser virksomheder ...")
def indlæs(sti, ændret):  # 'ændret' gør at cachen nulstilles når filen ændres
    df = pd.read_csv(sti, encoding="utf-8-sig",
                     dtype={"cvr": str, "postnr": str, "branchekode": str})
    for kol in TEKSTKOLONNER:
        if kol not in df.columns:
            df[kol] = None
    for kol in TALKOLONNER:
        if kol not in df.columns:
            df[kol] = None
        df[kol] = pd.to_numeric(df[kol], errors="coerce")

    # Afledte nøgletal
    df["soliditet"] = (df["egenkapital"] / df["aktiver"] * 100).where(df["aktiver"] > 0)
    df["resultat_aendring"] = df["resultat"] - df["resultat_forrige"]

    df["navn"] = df["navn"].fillna("(uden navn)")
    df["branche"] = df["branche"].fillna("Ukendt branche")
    df["selskabsform"] = df["selskabsform"].fillna("Ukendt")
    df["_popup"] = [popup_data(r) for r in df.itertuples(index=False)]
    return df


# ----------------------------------------------------------------------------
# Hjælpefunktioner
# ----------------------------------------------------------------------------
def kr(x):
    """1234567 -> '1.234.567 kr.'  (tom streng hvis tallet mangler)"""
    if pd.isna(x):
        return ""
    return "{:,.0f} kr.".format(x).replace(",", ".")


def tal(x, decimaler=0):
    if pd.isna(x):
        return ""
    s = "{:,.{d}f}".format(x, d=decimaler)
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def vis_felt(felt, x):
    if pd.isna(x):
        return "ingen oplysning"
    if felt in ("resultat", "bruttofortjeneste", "egenkapital", "aktiver", "resultat_aendring"):
        return kr(x)
    if felt == "soliditet":
        return tal(x, 1) + " %"
    if felt == "afstand_km":
        return tal(x, 2) + " km"
    if felt == "regnskabsaar":
        return str(int(x))
    return tal(x)


def opfylder(serie, betingelse, t1, t2=None):
    """Boolsk serie: opfylder værdien betingelsen? (NaN håndteres separat)"""
    if betingelse == "<":
        return serie < t1
    if betingelse == "<=":
        return serie <= t1
    if betingelse == ">":
        return serie > t1
    if betingelse == ">=":
        return serie >= t1
    if betingelse == "=":
        return serie == t1
    if betingelse == "!=":
        return serie != t1
    lav, høj = min(t1, t2), max(t1, t2)
    return (serie >= lav) & (serie <= høj)


def popup_data(r):
    """Teksterne til én virksomheds popup. HTML'en bygges først i browseren,
    når man klikker (se PRIK_JS) - det holder kortet hurtigt med mange prikker."""
    def tekst(x):
        return "" if pd.isna(x) else str(x)

    ansatte = tal(r.ansatte)
    if tekst(r.ansatte_interval):
        ansatte += " (interval %s)" % r.ansatte_interval
    rækker = [["Ansatte", ansatte or "ingen oplysning"]]
    if pd.notna(r.regnskabsaar):
        rækker += [
            ["Regnskabsår", str(int(r.regnskabsaar))],
            ["Resultat", kr(r.resultat)],
            ["Bruttofortjeneste", kr(r.bruttofortjeneste)],
            ["Egenkapital", kr(r.egenkapital)],
            ["Aktiver", kr(r.aktiver)],
            ["Soliditetsgrad", (tal(r.soliditet, 1) + " %") if pd.notna(r.soliditet) else ""],
        ]
    else:
        rækker.append(["Regnskab", "intet regnskab fundet"])
    adresse = "%s, %s %s" % (tekst(r.adresse), tekst(r.postnr), tekst(r.by))
    return [tekst(r.navn), tekst(r.co), adresse, tekst(r.cvr),
            "%s · %s" % (r.branche, r.selskabsform), rækker]


# Felter der allerede står i popuppen. Farves der efter et andet felt, tilføjes det.
FELTER_I_POPUP = ("ansatte", "resultat", "bruttofortjeneste", "egenkapital",
                  "aktiver", "soliditet", "regnskabsaar")

# JavaScript: hver prik tegnes som en farvet cirkel ud fra data-rækken
# [lat, lon, farve, popup_data, ekstra_række]
PRIK_JS = """
function (row) {
    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
            return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
        });
    }
    var d = row[3];
    var m = L.circleMarker(new L.LatLng(row[0], row[1]), {
        radius: 7, color: '#ffffff', weight: 1, fillColor: row[2], fillOpacity: 0.9
    });
    m.bindTooltip(esc(d[0]));
    m.bindPopup(function () {
        var h = '<div style="font-family:sans-serif;font-size:12px;min-width:230px">'
            + '<b style="font-size:14px">' + esc(d[0]) + '</b><br>';
        if (d[1]) { h += '<i>' + esc(d[1]) + '</i><br>'; }
        h += esc(d[2]) + '<br>CVR: <a target="_blank" href="https://datacvr.virk.dk/enhed/virksomhed/'
            + encodeURIComponent(d[3]) + '">' + esc(d[3]) + '</a><br>' + esc(d[4])
            + '<table style="margin-top:6px">';
        var rk = d[5].slice();
        if (row[4]) { rk.push(row[4]); }
        rk.forEach(function (x) {
            h += '<tr><td style="color:#666;padding-right:8px">' + esc(x[0])
               + '</td><td style="text-align:right">' + esc(x[1]) + '</td></tr>';
        });
        return h + '</table></div>';
    }, {maxWidth: 320});
    return m;
}
"""

# JavaScript: klyngerne vises som små lagkagediagrammer med farvernes andele
KLYNGE_JS = """
function (cluster) {
    var prikker = cluster.getAllChildMarkers();
    var antal = {};
    prikker.forEach(function (p) {
        var f = p.options.fillColor || '#999999';
        antal[f] = (antal[f] || 0) + 1;
    });
    var n = prikker.length, start = 0, dele = [];
    Object.keys(antal).sort().forEach(function (f) {
        var slut = start + antal[f] / n * 360;
        dele.push(f + ' ' + start + 'deg ' + slut + 'deg');
        start = slut;
    });
    var s = n < 10 ? 30 : (n < 100 ? 38 : 46), i = s - 14;
    var html = '<div style="width:' + s + 'px;height:' + s + 'px;border-radius:50%;'
        + 'background:conic-gradient(' + dele.join(',') + ');display:flex;'
        + 'align-items:center;justify-content:center;box-shadow:0 0 0 2px #fff,0 1px 4px rgba(0,0,0,.4)">'
        + '<span style="background:#fff;border-radius:50%;width:' + i + 'px;height:' + i + 'px;'
        + 'line-height:' + i + 'px;font:600 11px sans-serif;color:#333;text-align:center">'
        + n + '</span></div>';
    return L.divIcon({html: html, className: '', iconSize: L.point(s, s)});
}
"""


def lav_kort(vis, farvefelt):
    kort = folium.Map(location=AARHUS_C, zoom_start=14, tiles="OpenStreetMap",
                      control_scale=True)
    med_pos = vis.dropna(subset=["lat", "lon"])
    if farvefelt and farvefelt not in FELTER_I_POPUP:
        ekstra = [[TALFELTER[farvefelt], vis_felt(farvefelt, x)] for x in med_pos[farvefelt]]
    else:
        ekstra = [None] * len(med_pos)
    data = [list(x) for x in zip(med_pos["lat"], med_pos["lon"], med_pos["farve"],
                                 med_pos["_popup"], ekstra)]
    if data:
        FastMarkerCluster(
            data,
            callback=PRIK_JS,
            icon_create_function=KLYNGE_JS,
            options={"maxClusterRadius": 40, "spiderfyOnMaxZoom": True,
                     "showCoverageOnHover": False, "chunkedLoading": True},
        ).add_to(kort)
    return kort


# ----------------------------------------------------------------------------
# Siden
# ----------------------------------------------------------------------------
st.set_page_config(page_title="Virksomheder i Aarhus C", page_icon="🗺️", layout="wide")
st.title("Virksomheder i Aarhus C (8000)")

sti, besked = vælg_datafil()
if sti is None or not sti.exists():
    st.error("Kan ikke finde datafilen **%s**.\n\nKør `python hent_data.py` (rigtige data) "
             "eller `python lav_testdata.py` (falske testdata) i samme mappe som app.py."
             % DATAFIL.relative_to(MAPPE))
    st.stop()
if besked:
    st.warning(besked)

df = indlæs(str(sti), sti.stat().st_mtime)

# ---------------------------- Sidepanel: filtre -----------------------------
sb = st.sidebar
sb.header("Filtre")

søg = sb.text_input("Søg på navn, CVR eller adresse", placeholder="fx 'revision' eller 'Søndergade'")

brancher = sorted(df["branche"].unique())
valgte_brancher = sb.multiselect("Branche", brancher, placeholder="Alle brancher")

former = sorted(df["selskabsform"].unique())
valgte_former = sb.multiselect("Selskabsform", former, placeholder="Alle selskabsformer")

ANSATTE_TRIN = [0, 1, 5, 10, 20, 50, 100, 250, 500, 1000, "maks"]
ans_fra, ans_til = sb.select_slider("Antal ansatte", options=ANSATTE_TRIN, value=(0, "maks"))
ans_uden = sb.checkbox("Medtag virksomheder uden antal ansatte", value=True)

sb.markdown("**Årets resultat (kr.)**")
k1, k2 = sb.columns(2)
res_fra = k1.number_input("Fra", value=None, step=100_000.0, format="%.0f", placeholder="ingen")
res_til = k2.number_input("Til", value=None, step=100_000.0, format="%.0f", placeholder="ingen")
res_uden = sb.checkbox("Medtag virksomheder uden regnskab", value=True)

vis_uden_pos = sb.checkbox("Vis virksomheder uden koordinater i tabellen", value=True)

# ---------------------------- Sidepanel: farver -----------------------------
sb.header("Farver på kortet")
regelvalg = sb.selectbox("Farveregel", list(FORUDINDSTILLINGER) + ["Egen regel", "Ingen (alle ens)"])

farvefelt, betingelse, t1, t2 = None, None, None, None
farve_ja, farve_nej = GRØN, RØD
if regelvalg in FORUDINDSTILLINGER:
    farvefelt, betingelse, t1 = FORUDINDSTILLINGER[regelvalg]
elif regelvalg == "Egen regel":
    farvefelt = sb.selectbox("Felt", list(TALFELTER), format_func=lambda k: TALFELTER[k])
    betingelse = sb.selectbox("Betingelse", BETINGELSER,
                              format_func=lambda b: "%s  (%s)" % (b, BETINGELSE_TEKST[b]))
    if betingelse == "mellem":
        c1, c2 = sb.columns(2)
        t1 = c1.number_input("Fra", value=0.0, format="%g")
        t2 = c2.number_input("Til", value=20.0, format="%g")
    else:
        t1 = sb.number_input("Tærskel", value=20.0, format="%g")
    c1, c2 = sb.columns(2)
    farve_ja = c1.color_picker("Opfylder", GRØN)
    farve_nej = c2.color_picker("Opfylder ikke", RØD)

vis_grå = sb.checkbox("Vis virksomheder uden data som grå prikker", value=True,
                      disabled=farvefelt is None)

# ---------------------------- Sidepanel: sortering --------------------------
sb.header("Sortering")
SORTERING = {"navn": "Navn", **TALFELTER}
sorter_efter = sb.selectbox("Sortér efter", list(SORTERING), index=list(SORTERING).index("resultat"),
                            format_func=lambda k: SORTERING[k])
faldende = sb.radio("Rækkefølge", ["Største først", "Mindste først"], horizontal=True) == "Største først"
top_n = sb.number_input("Vis kun de første N (0 = alle)", min_value=0, value=0, step=10)

# ---------------------------- Anvend filtre ---------------------------------
vis = df
if søg:
    s = søg.strip().lower()
    vis = vis[vis["navn"].str.lower().str.contains(s, regex=False)
              | vis["cvr"].fillna("").str.contains(s, regex=False)
              | vis["adresse"].fillna("").str.lower().str.contains(s, regex=False)
              | vis["co"].fillna("").astype(str).str.lower().str.contains(s, regex=False)]
if valgte_brancher:
    vis = vis[vis["branche"].isin(valgte_brancher)]
if valgte_former:
    vis = vis[vis["selskabsform"].isin(valgte_former)]

i_interval = vis["ansatte"] >= ans_fra
if ans_til != "maks":
    i_interval &= vis["ansatte"] <= ans_til
vis = vis[i_interval | (vis["ansatte"].isna() & ans_uden)]

i_interval = pd.Series(True, index=vis.index)
if res_fra is not None:
    i_interval &= vis["resultat"] >= res_fra
if res_til is not None:
    i_interval &= vis["resultat"] <= res_til
vis = vis[(i_interval & vis["resultat"].notna()) | (vis["resultat"].isna() & res_uden)]

# Farvelæg
vis = vis.copy()
if farvefelt is None:
    vis["farve"] = BLÅ
    vis["farvegruppe"] = "Alle"
else:
    mangler = vis[farvefelt].isna()
    ok = opfylder(vis[farvefelt], betingelse, t1, t2)
    vis["farve"] = farve_nej
    vis.loc[ok, "farve"] = farve_ja
    vis.loc[mangler, "farve"] = GRÅ
    vis["farvegruppe"] = "Opfylder ikke"
    vis.loc[ok, "farvegruppe"] = "Opfylder"
    vis.loc[mangler, "farvegruppe"] = "Mangler data"
    if not vis_grå:
        vis = vis[~mangler]

# Sortér (tomme værdier altid sidst) og evt. top N
if sorter_efter == "navn":  # navne sorteres A-Å ved "Mindste først"
    vis = vis.sort_values("navn", ascending=not faldende, key=lambda s: s.str.lower())
else:
    vis = vis.sort_values(sorter_efter, ascending=not faldende, na_position="last")
if top_n:
    vis = vis.head(int(top_n))

# ---------------------------- Overblik og forklaring ------------------------
uden_pos = int(vis[["lat", "lon"]].isna().any(axis=1).sum())
k = st.columns(4)
k[0].metric("Virksomheder vist", tal(len(vis)), help="Ud af %s i alt" % tal(len(df)))
k[1].metric("Med regnskab", tal(vis["resultat"].notna().sum()))
k[2].metric("Samlet resultat", kr(vis["resultat"].sum()) if vis["resultat"].notna().any() else "-")
k[3].metric("Ansatte i alt (ca.)", tal(vis["ansatte"].sum()))


def prik(farve):
    return ("<span style='display:inline-block;width:12px;height:12px;border-radius:50%%;"
            "background:%s;margin:0 4px -1px 12px'></span>" % farve)


if farvefelt is None:
    forklaring = prik(BLÅ) + "Alle virksomheder"
else:
    navn = TALFELTER[farvefelt]
    if betingelse == "mellem":
        regel = "%s mellem %s og %s" % (navn, vis_felt(farvefelt, min(t1, t2)), vis_felt(farvefelt, max(t1, t2)))
    else:
        regel = "%s %s %s" % (navn, BETINGELSE_TEKST[betingelse], vis_felt(farvefelt, t1))
    n = vis["farvegruppe"].value_counts()
    forklaring = (prik(farve_ja) + "%s (%s)" % (html.escape(regel), tal(n.get("Opfylder", 0)))
                  + prik(farve_nej) + "Ellers (%s)" % tal(n.get("Opfylder ikke", 0)))
    if vis_grå:
        forklaring += prik(GRÅ) + "Ingen oplysning (%s)" % tal(n.get("Mangler data", 0))
st.markdown(forklaring, unsafe_allow_html=True)
if uden_pos:
    st.caption("%s af de viste virksomheder har ingen koordinater og er kun med i tabellen." % tal(uden_pos))
st.caption("Tal i klyngerne = antal virksomheder; ringens farver viser fordelingen. "
           "Zoom ind eller klik på en klynge for at folde den ud. Klik på en prik for nøgletal.")

# ---------------------------- Kort ------------------------------------------
st_folium(lav_kort(vis, farvefelt), height=620, use_container_width=True,
          returned_objects=[], key="kort")

# ---------------------------- Tabel -----------------------------------------
st.subheader("Virksomheder")
tabel = vis.copy()
if not vis_uden_pos:
    tabel = tabel.dropna(subset=["lat", "lon"])
kolonner = ["navn", "cvr", "adresse", "branche", "selskabsform", "ansatte", "ansatte_interval",
            "regnskabsaar", "resultat", "bruttofortjeneste", "egenkapital", "aktiver",
            "soliditet", "farvegruppe"]
if farvefelt and farvefelt not in kolonner:
    kolonner.insert(-1, farvefelt)
tabel = tabel[kolonner]

talformat = "localized"  # tusindtalsskilletegn efter browserens sprog
st.dataframe(
    tabel,
    hide_index=True,
    width="stretch",
    height=450,
    column_config={
        "navn": st.column_config.TextColumn("Navn", width="large"),
        "cvr": st.column_config.TextColumn("CVR"),
        "adresse": "Adresse",
        "branche": "Branche",
        "selskabsform": "Form",
        "ansatte": st.column_config.NumberColumn("Ansatte", format="%d"),
        "ansatte_interval": "Interval",
        "regnskabsaar": st.column_config.NumberColumn("Regnskabsår", format="%d"),
        "resultat": st.column_config.NumberColumn("Resultat (kr.)", format=talformat),
        "bruttofortjeneste": st.column_config.NumberColumn("Bruttofortj. (kr.)", format=talformat),
        "egenkapital": st.column_config.NumberColumn("Egenkapital (kr.)", format=talformat),
        "aktiver": st.column_config.NumberColumn("Aktiver (kr.)", format=talformat),
        "soliditet": st.column_config.NumberColumn("Soliditet (%)", format="%.1f"),
        "resultat_aendring": st.column_config.NumberColumn("Ændring i resultat (kr.)", format=talformat),
        "afstand_km": st.column_config.NumberColumn("Afstand (km)", format="%.2f"),
        "farvegruppe": "Farve",
    },
)
st.caption("Klik på en kolonneoverskrift for at sortere tabellen.")
st.download_button("Hent de viste virksomheder som CSV",
                   tabel.to_csv(index=False).encode("utf-8-sig"),
                   file_name="virksomheder_udvalg.csv", mime="text/csv")
