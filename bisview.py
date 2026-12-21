"""
bisview.py  -  BisView, næste version (bygget efter designforslagene fra brugertesten)

Én skærm: søgefelt øverst, filtre i en række, svaret som én sætning,
kort til venstre og liste til højre. Klik i listen markerer på kortet og omvendt.
Tallene i [ ] i kommentarerne henviser til designforslagene og deres principper:
  [1] Vælg område, kortet zoomer med      Nielsen 1 (systemstatus), 3 (brugerkontrol), gestalt: lukkethed
  [2] Svaret som én sætning               Nielsen 1, Nielsen 2 (virkelighedens sprog), visuelt hierarki
  [3] Stort søgefelt øverst               Nielsen 6 (genkendelse frem for hukommelse), visuelt hierarki
  [4] Brancher i hverdagsord              Nielsen 2, Nielsen 8 (minimalistisk design), gestalt: lighed og nærhed
  [5] Klynger og farver (løst tidligere)  gestalt: nærhed, Molich: kontrast, Nielsen 8
  [6] Kort og liste side om side          gestalt: forbundethed, Nielsen 7 (fleksibilitet og effektivitet)
  [7] Flere filtre foldet sammen + chips  Nielsen 8, Nielsen 3 (nødudgang), gestalt: lukkethed
  [8] Tilgivende søgning + velkomst       Nielsen 5 (forebyg fejl), 9 (hjælp ved fejl), 10 (hjælp)
Molich regel 5 (koordinér): samme ord overalt, fx "Overskud"/"Underskud" i forklaring, filtre og liste.

Start:  streamlit run bisview.py
Data:   hentes fra vores API (server.py, start med `uvicorn server:app`), ét postnr ad gangen.
        Kører API'et ikke, læses data/virksomheder_aarhus.csv (lavet af lav_kortdata.py).
"""
import difflib
import json
import os
import re
from pathlib import Path

import folium
import pandas as pd
import requests
import streamlit as st
from folium.plugins import FastMarkerCluster
from branca.element import MacroElement
from folium.utilities import JsCode
from jinja2 import Template
from streamlit_folium import st_folium
from dotenv import load_dotenv

load_dotenv()
HEADERS = {"x-api-key": os.environ.get("BISVIEW_API_KEY")}

MAPPE = Path(__file__).resolve().parent
DATAFIL = MAPPE / "data" / "virksomheder_aarhus.csv"
API_URL = "http://127.0.0.1:8000"   # vores eget API (server.py)
STIL = [MAPPE / "stil" / "tokens.css", MAPPE / "stil" / "bisview.css"]  # designsystemet

POSTNUMRE = {
    "8000": "Aarhus C", "8200": "Aarhus N", "8210": "Aarhus V", "8220": "Brabrand",
    "8230": "Åbyhøj", "8240": "Risskov", "8250": "Egå", "8260": "Viby J",
    "8270": "Højbjerg", "8310": "Tranbjerg J", "8320": "Mårslet", "8330": "Beder",
    "8340": "Malling", "8355": "Solbjerg", "8361": "Hasselager", "8380": "Trige",
    "8381": "Tilst", "8462": "Harlev J", "8471": "Sabro", "8520": "Lystrup",
    "8530": "Hjortshøj", "8541": "Skødstrup",
}

# [4] Hovedgrupper i hverdagsord. En branche kommer i den FØRSTE gruppe,
# hvor et af ordene står i det officielle branchenavn. Resten bliver "Andet".
HOVEDGRUPPER = {
    "Mad og drikke": ["restaurant", "café", "cafe", "udskænkning", "catering",
                      "madbod", "kantine", "servering"],
    "Hoteller, rejser og transport": ["hotel", "overnatning", "camping", "rejse", "transport",
                                      "taxi", "fragt", "flytning", "post", "kurér", "lager"],
    "Rådgivning og IT": ["rådgiv", "konsulent", "computer", "programmering", "software", "it-",
                         "databehandling", "revision", "bogføring", "advokat", "arkitekt",
                         "ingeniør", "reklame", "markedsføring", "design", "forskning"],
    "Sundhed og omsorg": ["læge", "sundhed", "hospital", "fysioterap", "psykolog",
                          "kiropraktor", "pleje", "dagtilbud", "døgn", "social"],
    "Holding, finans og forsikring": ["holding", "finans", "investering", "kapital", "bank",
                                      "forsikring", "pension", "fond", "leasing", "kredit"],
    "Ejendomme": ["ejendom", "udlejning af boliger", "boligselskab", "beboelse"],
    "Handel og butikker": ["handel", "butik", "salg af", "motorkøretøj"],
    "Byggeri og håndværk": ["bygge", "bygning", "opførelse", "anlæg", "murer", "tømrer",
                            "snedker", "maler", "vvs", "blikkenslager", "el-install", "tag"],
    "Industri, energi og landbrug": ["fremstilling", "produktion", "forarbejdning", "energi",
                                     "forsyning", "affald", "landbrug", "gartneri", "dyr"],
    "Undervisning og kultur": ["undervisning", "skole", "uddannelse", "kunst", "kultur",
                               "museum", "musik", "teater", "film", "forlag", "udgivelse"],
    "Personlig service": ["frisør", "skønhed", "rengøring", "vaskeri", "vagt", "sikkerhed"],
    "Sport, fritid og foreninger": ["sport", "fitness", "idræt", "fritid", "forlystelse",
                                    "forening", "organisation"],
}

# [4] Hverdagsord for de mest brugte brancher (officielt navn -> hverdagsord)
HVERDAGSORD = {
    "Servering af mad i restauranter og caféer": "Restauranter og caféer",
    "Udskænkning af alkoholiske drikkevarer": "Barer og værtshuse",
    "Ikke-finansielle holdingselskaber": "Holdingselskaber",
    "Virksomhedsrådgivning og anden rådgivning om driftsledelse": "Virksomhedsrådgivning",
    "Computerprogrammering": "IT og programmering",
    "Bogføring og revision; skatterådgivning": "Revisorer",
    "Frisørsaloner": "Frisører",
}

# Statusfarver fra designsystemet (fill-green, fill-red). Blå (fill-blue) = valgt/klikbar
GRØN, RØD, BLÅ, GRÅ = "#03a10e", "#e30000", "#0071e3", "#86868b"
ALLE_OMRÅDER, ALLE_GRUPPER, ALLE_BRANCHER = "Hele Aarhus Kommune", "Alle brancher", "Alle i gruppen"
SORTERING = {"Højeste resultat": ("resultat", False), "Laveste resultat": ("resultat", True),
             "Flest ansatte": ("ansatte", False), "Navn (A-Å)": ("navn", True)}
STANDARD = {"område": ALLE_OMRÅDER, "gruppe": ALLE_GRUPPER, "branche": ALLE_BRANCHER, "søg": "",
            "ansatte": "Alle", "resultatvalg": "Alle", "form": "Alle", "sortering": "Højeste resultat",
            "vis_uden": False}


# ----------------------------------------------------------------------------
# Hjælpefunktioner
# ----------------------------------------------------------------------------
def renset(tekst):
    """[8] Tilgivende søgning: små bogstaver, og punktum/apostrof/bindestreg tæller ikke.
    "Sct. Clemens Torv" og "sct clemens torv" bliver ens."""
    tekst = re.sub(r"['’´`]", "", str(tekst).lower())  # Pind's -> pinds
    tekst = re.sub(r"[.,\-/]", " ", tekst)  # Sct. Clemens -> sct clemens
    return " ".join(tekst.split())


def hovedgruppe(branche):
    navn = str(branche).lower()
    for gruppe, ord_ in HOVEDGRUPPER.items():
        if any(o in navn for o in ord_):
            return gruppe
    return "Andet"


def tal(x):
    """12345 -> '12.345'"""
    return "{:,.0f}".format(x).replace(",", ".")


def kr(x):
    """[2] Tal skrives helt ud og kort: 67855000 -> '67,9 mio. kr.'"""
    if pd.isna(x):
        return "intet regnskab"
    for grænse, enhed in [(1e9, "mia."), (1e6, "mio.")]:
        if abs(x) >= grænse:
            return ("%.1f %s kr." % (x / grænse, enhed)).replace(".", ",", 1)
    return tal(x) + " kr."


def område_navn(postnr):
    return "%s (%s)" % (POSTNUMRE.get(postnr, postnr), postnr) if postnr != ALLE_OMRÅDER else postnr


def branche_navn(b):
    """[4] Hverdagsordet først, det officielle navn i parentes (så det passer med data og CSV)."""
    return "%s (%s)" % (HVERDAGSORD[b], b) if b in HVERDAGSORD else b


def lille(tekst):
    """'Rådgivning og IT' -> 'rådgivning og IT' (kun første bogstav)"""
    return tekst[:1].lower() + tekst[1:]


def hent_fra_api():
    """Henter alle virksomheder fra vores API, ét postnr ad gangen.
    Returnerer None, hvis API'et ikke kører."""
    try:
        svar = requests.get(API_URL + "/statistics", headers=HEADERS, timeout=30)
    except requests.ConnectionError:
        return None
    if svar.status_code != 200:
        print("API'et afviste kaldet (", svar.status_code, ") - bruger CSV i stedet")
        return None
    dele = []
    for raekke in svar.json():
        svar = requests.get(API_URL + "/companies", headers=HEADERS, timeout=30,
                            params={"zipcode": raekke["postnr"], "maxSize": 100000})
        dele.append(pd.DataFrame(svar.json()["companies"]))
    return pd.concat(dele, ignore_index=True)


@st.cache_data(show_spinner="Indlæser virksomheder ...")
def indlæs(sti):
    df = hent_fra_api()
    if df is None:
        print("API'et kører ikke - læser", sti)
        df = pd.read_csv(sti, encoding="utf-8-sig", dtype={"cvr": str, "postnr": str})
    else:
        print("Data hentet fra API'et:", len(df), "virksomheder")
    for kol in ["resultat", "ansatte", "egenkapital", "bruttofortjeneste", "aktiver", "regnskabsaar",
                "lat", "lon"]:
        df[kol] = pd.to_numeric(df.get(kol), errors="coerce")
    df["postnr"] = df["postnr"].fillna("").str.replace(r"\.0$", "", regex=True)
    df["navn"] = df["navn"].fillna("(uden navn)")
    df["adresse"] = df["adresse"].fillna("")
    df["branche"] = df["branche"].fillna("Uoplyst")
    df["gruppe"] = df["branche"].map(hovedgruppe)
    df["gade"] = df["adresse"].str.replace(r"\s*\d.*$", "", regex=True)  # "Søndergade 12" -> "Søndergade"
    # Selskabsform ud fra slutningen af navnet, fx "KØD AARHUS ApS" -> "ApS"
    df["form"] = df["navn"].str.extract(r"\b(ApS|A/S|IVS|I/S|P/S|K/S|AMBA|SMBA)\s*$")[0].fillna("Anden")
    df["popup"] = [popup_data(r) for r in df.itertuples()]  # teksterne til kortets popup
    df["søgetekst"] = (df["navn"] + " | " + df["adresse"] + " | " + df["cvr"]).map(renset)
    return df


def mente_du(søg, df):
    """[8] Find den gade eller det navn, der ligner søgningen mest (stavefejl)."""
    kandidater = {renset(x): x for x in pd.concat([df["gade"], df["navn"]]).unique()}
    bedste = difflib.get_close_matches(renset(søg), list(kandidater), n=1, cutoff=0.75)
    return kandidater[bedste[0]] if bedste else None


def popup_data(r):
    """Teksterne til én virksomheds popup. HTML'en bygges først i browseren, når man
    klikker (LAV_HTML), så kortet er hurtigt og siden ikke genindlæses (som i kort.py)."""
    def kr_helt(x):
        return "" if pd.isna(x) else tal(x) + " kr."
    rækker = [["Ansatte", "ingen oplysning" if pd.isna(r.ansatte) else tal(r.ansatte)]]
    if pd.notna(r.resultat):
        soliditet = r.egenkapital / r.aktiver * 100 if r.aktiver > 0 else None
        rækker += [["Regnskabsår", "" if pd.isna(r.regnskabsaar) else str(int(r.regnskabsaar))],
                   ["Resultat", kr_helt(r.resultat)], ["Bruttofortjeneste", kr_helt(r.bruttofortjeneste)],
                   ["Egenkapital", kr_helt(r.egenkapital)], ["Aktiver", kr_helt(r.aktiver)],
                   ["Soliditetsgrad", "" if soliditet is None else ("%.1f %%" % soliditet).replace(".", ",")]]
    else:
        rækker.append(["Regnskab", "intet regnskab"])
    return [r.navn, "%s, %s" % (r.adresse, r.postnr), r.cvr, "%s · %s" % (r.branche, r.form),
            [x for x in rækker if x[1]]]  # tomme felter udelades


# JavaScript: laver popuppens HTML ud fra popup_data (d). Bruges af alle prikker.
LAV_HTML = """
function lavHtml(d) {
    function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
    var h = '<div style="font:13px/1.45 -apple-system,Helvetica,Arial,sans-serif;color:#1d1d1f;min-width:230px">'
        + '<b style="font-size:16px">' + esc(d[0]) + '</b><br>' + esc(d[1]) + '<br>CVR: <a target="_blank" '
        + 'href="https://datacvr.virk.dk/enhed/virksomhed/' + esc(d[2]) + '">' + esc(d[2]) + '</a><br>'
        + esc(d[3]) + '<table style="margin-top:6px">';
    d[4].forEach(function (x) {
        h += '<tr><td style="color:#6e6e73;padding-right:14px">' + esc(x[0]) + '</td>'
           + '<td style="text-align:right">' + esc(x[1]) + '</td></tr>';
    });
    return h + '</table></div>';
}
"""

# JavaScript: hver virksomhed er en farvet prik med navn som tooltip og popup med nøgletal
PRIK_JS = "function (r) {" + LAV_HTML + """
    var m = L.circleMarker([r[0], r[1]], {radius: 7, color: '#fff', weight: 1, fillColor: r[2], fillOpacity: 0.9});
    m.lavHtml = function () { return lavHtml(r[3]); };
    return m.bindTooltip(r[3][0]).bindPopup(m.lavHtml, {maxWidth: 340});
}"""

# JavaScript: klyngerne er ringe, der viser fordelingen af farver (som i kort.py)
KLYNGE_JS = """
function (klynge) {
    var antal = {}, prikker = klynge.getAllChildMarkers(), n = prikker.length, start = 0, dele = [];
    prikker.forEach(function (p) { antal[p.options.fillColor] = (antal[p.options.fillColor] || 0) + 1; });
    Object.keys(antal).sort().forEach(function (f) {
        var slut = start + antal[f] / n * 360;
        dele.push(f + ' ' + start + 'deg ' + slut + 'deg');
        start = slut;
    });
    var s = n < 10 ? 30 : (n < 100 ? 38 : 46), i = s - 14;
    return L.divIcon({className: '', iconSize: L.point(s, s), html: '<div style="width:' + s + 'px;height:'
        + s + 'px;border-radius:50%;background:conic-gradient(' + dele.join(',') + ');display:flex;'
        + 'align-items:center;justify-content:center;box-shadow:0 0 0 2px #fff,0 1px 4px rgba(0,0,0,.4)">'
        + '<span style="background:#fff;border-radius:50%;width:' + i + 'px;height:' + i + 'px;line-height:'
        + i + 'px;font:600 11px sans-serif;color:#1d1d1f;text-align:center">' + n + '</span></div>'});
}"""

# JavaScript: klik på en klynge zoomer ind. Ligger alle på samme adresse (fx c/o hos en
# revisor), vises de i stedet som en liste med nøgletal (som i kort.py).
KLIK_JS = """
KLYNGE.on('clusterclick', function (e) {
    var b = e.layer.getBounds();
    if (!b.getNorthEast().equals(b.getSouthWest())) { e.layer.zoomToBounds({padding: [30, 30]}); return; }
    var prikker = e.layer.getAllChildMarkers();
    L.popup({maxWidth: 340}).setLatLng(e.layer.getLatLng()).setContent(
        '<div style="max-height:300px;overflow-y:auto"><b>' + prikker.length + ' virksomheder på denne adresse</b><hr>'
        + prikker.map(function (p) { return p.lavHtml(); }).join('<hr>') + '</div>').openOn(KORT);
});
"""

# JavaScript: den valgte virksomhed (klik i listen) får en blå ring, og popuppen åbner
VALGT_JS = LAV_HTML + """
setTimeout(function () {
    L.marker(POS, {zIndexOffset: 1000, icon: L.divIcon({className: '', iconSize: [22, 22],
        html: '<div style="width:22px;height:22px;border-radius:50%;border:4px solid #0071e3;'
            + 'background:rgba(0,113,227,.35);box-sizing:border-box"></div>'})})
     .addTo(KORT).bindPopup(lavHtml(DATA), {maxWidth: 340}).openPopup();
}, 400);
"""


class Script(MacroElement):
    """Lægger et stykke JavaScript ind på kortet."""
    _template = Template("{% macro script(this, kwargs) %}{{ this.js }}{% endmacro %}")

    def __init__(self, js):
        super().__init__()
        self.js = js


def lav_kort(vis, valgt):
    """[1] Kortet zoomer til det valgte område. [6] Den valgte virksomhed er blå."""
    har_valgt = valgt is not None and pd.notna(valgt.lat)
    # Ved en valgt virksomhed centreres kortet lidt nord for den, så der er plads til popuppen
    midte, zoom = ([valgt.lat + 0.001, valgt.lon], 17) if har_valgt else ([56.1567, 10.2039], 12)
    kort = folium.Map(location=midte, zoom_start=zoom, control_scale=True)
    pos = vis.dropna(subset=["lat", "lon"])
    data = [[r.lat, r.lon, GRØN if r.resultat >= 0 else (RØD if r.resultat < 0 else GRÅ), r.popup]
            for r in pos.itertuples()]
    if data:
        klynge = FastMarkerCluster(
            data, callback=PRIK_JS, icon_create_function=KLYNGE_JS,
            # Fra zoom 15 (ca. 200 m på målestokken) samles kun virksomheder på samme adresse
            options={"showCoverageOnHover": False, "zoomToBoundsOnClick": False, "spiderfyOnMaxZoom": False,
                     "maxClusterRadius": JsCode("function (zoom) { return zoom >= 15 ? 1 : 50; }")},
        ).add_to(kort)
        kort.add_child(Script(KLIK_JS.replace("KLYNGE", klynge.get_name()).replace("KORT", kort.get_name())))
    if har_valgt:
        kort.add_child(Script(VALGT_JS.replace("POS", json.dumps([valgt.lat, valgt.lon]))
                              .replace("DATA", json.dumps(valgt.popup)).replace("KORT", kort.get_name())))
    elif len(pos):
        # Zoom til de viste virksomheder (1 %/99 % fjerner enkelte punkter langt væk)
        lat, lon = pos["lat"].quantile([0.01, 0.99]), pos["lon"].quantile([0.01, 0.99])
        kort.fit_bounds([[lat.iloc[0], lon.iloc[0]], [lat.iloc[1], lon.iloc[1]]], max_zoom=17)
    return kort


def nulstil(nøgle=None):
    """[7] Nødudgang: fjern ét filter (en chip) eller alle filtre."""
    for k in ([nøgle] if nøgle else STANDARD):
        st.session_state[k] = STANDARD[k]
    if nøgle in (None, "gruppe"):
        st.session_state["branche"] = ALLE_BRANCHER
    st.session_state["valgt"] = None


def prøv_eksempel():
    """[8] Eksemplet i velkomsten: restauranter i Aarhus C."""
    nulstil()
    st.session_state.update(velkomst_lukket=True, område="8000", gruppe="Mad og drikke",
                            branche="Servering af mad i restauranter og caféer")


# ----------------------------------------------------------------------------
# Siden
# ----------------------------------------------------------------------------
st.set_page_config(page_title="BisView", layout="wide")
# Designsystemet "Apple-inspireret": tokens (farver, skrift, mål) + regler for Streamlit
st.markdown("<style>%s</style>" % "".join(f.read_text(encoding="utf-8") for f in STIL if f.exists()),
            unsafe_allow_html=True)
for k, v in STANDARD.items():
    st.session_state.setdefault(k, v)
st.session_state.setdefault("valgt", None)

if not DATAFIL.exists():
    st.error("Kan ikke finde %s. Kør `python lav_kortdata.py` først." % DATAFIL)
    st.stop()
df = indlæs(str(DATAFIL))

# [3] Stort søgefelt øverst i midten, hvor man leder
top = st.columns([1, 5, 1], vertical_alignment="center")
top[0].container(key="brand").markdown("BisView")
top[1].text_input("Søg", key="søg", placeholder="Søg virksomhed, gade eller CVR",
                  label_visibility="collapsed")
with top[2].popover("Hjælp"):  # Nielsen 10: hjælp og dokumentation
    st.markdown("**BisView** viser, hvordan erhvervslivet går i et område.\n\n"
                "1. Vælg område og branche.\n2. Læs svaret i den fede linje.\n"
                "3. Klik på en prik eller en række for at se virksomheden.\n\n"
                "Grøn prik: overskud. Rød prik: underskud (årets resultat i seneste regnskab). "
                "Klynge: tallet er antal virksomheder, og ringen viser fordelingen af farver. Klik for at zoome ind.")

# [8] Én linje forklarer formålet, med et eksempel man kan klikke på
if not st.session_state.get("velkomst_lukket"):
    v = st.columns([5, 2, 0.4], vertical_alignment="center")
    v[0].caption("BisView viser, hvordan erhvervslivet går i et område. Prøv fx:")
    v[1].button("Restauranter i Aarhus C", on_click=prøv_eksempel, type="tertiary")
    if v[2].button("✕", type="tertiary", help="Luk"):
        st.session_state["velkomst_lukket"] = True
        st.rerun()

# [1][4][7] Område, branche og søgning er altid synlige. Resten under "Flere filtre".
f = st.columns([2, 2, 3, 1.3, 1.2], vertical_alignment="bottom")
postnumre = sorted(p for p in df["postnr"].unique() if p in POSTNUMRE)
f[0].selectbox("Område", [ALLE_OMRÅDER] + postnumre, key="område", format_func=område_navn,
               on_change=lambda: st.session_state.update(valgt=None))
i_område = df if st.session_state["område"] == ALLE_OMRÅDER else df[df["postnr"] == st.session_state["område"]]

# Branchegrupper sorteret efter hvor mange virksomheder der er i området (mest brugte øverst)
grupper = i_område["gruppe"].value_counts()
f[1].selectbox("Branche", [ALLE_GRUPPER] + list(grupper.index), key="gruppe",
               format_func=lambda g: g if g == ALLE_GRUPPER else "%s (%s)" % (g, tal(grupper[g])),
               on_change=lambda: st.session_state.update(branche=ALLE_BRANCHER))
if st.session_state["gruppe"] != ALLE_GRUPPER:
    brancher = i_område.loc[i_område["gruppe"] == st.session_state["gruppe"], "branche"].value_counts()
    valg = [ALLE_BRANCHER] + list(brancher.index)
    if st.session_state["branche"] not in valg:
        st.session_state["branche"] = ALLE_BRANCHER
    # Antal først og hverdagsord, så navnet ikke bliver afkortet. Det officielle navn står i "?"
    f[2].selectbox("Underbranche (skriv for at søge)", valg, key="branche",
                   format_func=lambda b: b if b == ALLE_BRANCHER else "%s · %s" % (HVERDAGSORD.get(b, b), tal(brancher[b])),
                   help="Officielt branchenavn: " + st.session_state["branche"])

with f[3].popover("Flere filtre", width="stretch"):
    st.segmented_control("Antal ansatte", ["Alle", "1-9", "10-49", "50+"], key="ansatte")
    st.segmented_control("Resultat i seneste regnskab", ["Alle", "Overskud", "Underskud"], key="resultatvalg")
    st.selectbox("Selskabsform", ["Alle"] + sorted(df["form"].unique()), key="form")
    st.selectbox("Sortér listen efter", list(SORTERING), key="sortering")
    st.checkbox("Vis virksomheder uden regnskab", key="vis_uden")
    st.button("Nulstil alle filtre", on_click=nulstil)

# ---------------------------- Anvend filtre ---------------------------------
s = st.session_state
vis = i_område
if s["gruppe"] != ALLE_GRUPPER:
    vis = vis[vis["gruppe"] == s["gruppe"]]
if s["gruppe"] != ALLE_GRUPPER and s["branche"] != ALLE_BRANCHER:
    vis = vis[vis["branche"] == s["branche"]]
if s["søg"]:  # søgeteksten skal stå i navn, adresse eller CVR
    vis = vis[vis["søgetekst"].str.contains(renset(s["søg"]), regex=False)]
if s["ansatte"] == "1-9":
    vis = vis[vis["ansatte"].between(1, 9)]
elif s["ansatte"] == "10-49":
    vis = vis[vis["ansatte"].between(10, 49)]
elif s["ansatte"] == "50+":
    vis = vis[vis["ansatte"] >= 50]
if s["resultatvalg"] == "Overskud":
    vis = vis[vis["resultat"] >= 0]
elif s["resultatvalg"] == "Underskud":
    vis = vis[vis["resultat"] < 0]
if s["form"] != "Alle":
    vis = vis[vis["form"] == s["form"]]
kolonne, stigende = SORTERING[s["sortering"]]
vis = vis.sort_values(kolonne, ascending=stigende, na_position="last")

# [7] Valgte filtre som chips, der fjernes med ét klik
chips = {"område": "Område: " + område_navn(s["område"]), "gruppe": "Branche: " + s["gruppe"],
         "branche": "Underbranche: " + HVERDAGSORD.get(s["branche"], s["branche"]),
         "søg": 'Søgning: "%s"' % s["søg"], "ansatte": "Ansatte: " + str(s["ansatte"]),
         "resultatvalg": "Resultat: " + str(s["resultatvalg"]), "form": "Form: " + s["form"],
         "vis_uden": "Med virksomheder uden regnskab"}
aktive = [k for k in chips if s[k] not in (STANDARD[k], None)]
række = st.container(horizontal=True, vertical_alignment="center")
for k in aktive:
    række.button(chips[k] + "  ✕", key="chip_" + k, on_click=nulstil, args=(k,), help="Fjern filteret")
f[4].download_button("Hent som CSV", vis.drop(columns=["søgetekst", "gade", "popup"]).to_csv(index=False).encode("utf-8-sig"),
                      file_name="bisview_udvalg.csv", type="tertiary")

# [8] Søgning uden resultat: sig hvad der gik galt, og foreslå en løsning
if s["søg"] and len(vis) == 0:
    forslag = mente_du(s["søg"], i_område)
    if forslag:
        st.warning('Ingen virksomheder på "%s".' % s["søg"])
        st.button("Mente du %s?" % forslag, type="primary",
                  on_click=lambda: st.session_state.update(søg=forslag))
    else:
        st.warning('Ingen virksomheder på "%s". Prøv et kortere ord eller fjern et filter.' % s["søg"])

# [2] Svaret som én sætning, der følger filtrene
if s["branche"] != ALLE_BRANCHER and s["gruppe"] != ALLE_GRUPPER:
    hvad = lille(HVERDAGSORD.get(s["branche"], "virksomheder i branchen \"%s\"" % s["branche"]))
elif s["gruppe"] != ALLE_GRUPPER:
    hvad = "virksomheder inden for %s" % lille(s["gruppe"])
else:
    hvad = "aktive virksomheder"
hvor = "i Aarhus Kommune" if s["område"] == ALLE_OMRÅDER else "i " + POSTNUMRE.get(s["område"], s["område"])
if s["søg"]:
    hvor += ' med "%s"' % s["søg"]
med_regnskab = vis["resultat"].notna()
svar = st.container(key="svar")
svar.markdown("#### %s %s %s. %s gav overskud i seneste regnskab." % (
    tal(len(vis)), hvad, hvor, tal((vis["resultat"] >= 0).sum())))
uden = int((~med_regnskab).sum())
svar.markdown("%s har et offentligt regnskab. %s har intet regnskab og er %s. "
           "Tilsammen gav de et resultat på %s" % (
               tal(med_regnskab.sum()), tal(uden), "vist med gråt" if s["vis_uden"] else "skjult (se Flere filtre)",
               kr(vis["resultat"].sum())))
if not s["vis_uden"]:
    vis = vis[med_regnskab]

# ---------------------------- Valgt virksomhed [6] -----------------------
# Et klik i listen gemmer virksomhedens CVR i session_state["valgt"]. Det læses her, FØR
# kortet tegnes, så kortet viser det nye valg. (Klik på kortet åbner popuppen direkte i
# browseren, så siden ikke genindlæses.)
rækker = (s.get("liste") or {}).get("selection", {}).get("rows", [])
if rækker and rækker != s.get("sidste_række") and rækker[0] < len(s.get("viste_cvr", [])):
    s["valgt"] = s["viste_cvr"][rækker[0]]
s["sidste_række"] = rækker
valgt = vis[vis["cvr"] == s["valgt"]]
valgt = valgt.iloc[0] if len(valgt) else None

# ---------------------------- Kort og liste side om side [6] --------------
venstre, højre = st.columns([3, 2])
with venstre:
    # [5] Forklaringen står over kortet, med ord
    st.markdown("<span style='color:%s'>●</span> Overskud &nbsp; <span style='color:%s'>●</span> Underskud"
                " &nbsp; ◎ Klynge: tal = antal, ring = fordeling &nbsp; <span style='color:%s'>◉</span> Valgt"
                % (GRØN, RØD, BLÅ), unsafe_allow_html=True)
    st_folium(lav_kort(vis, valgt), height=450, use_container_width=True, key="kort",
              returned_objects=[])

with højre:
    h1, h2 = st.columns([3, 2], vertical_alignment="center")
    h1.markdown("**%s**" % s["sortering"])
    vis_alle = h2.toggle("Vis alle %s" % tal(len(vis))) if len(vis) > 200 else True
    liste = vis if vis_alle else vis.head(200)
    s["viste_cvr"] = list(liste["cvr"])
    tabel = pd.DataFrame({
        " ": ["◉" if c == s["valgt"] else "" for c in liste["cvr"]],
        "Navn": liste["navn"],
        "Resultat": liste["resultat"].map(kr),
        "Ansatte": liste["ansatte"].map(lambda x: "" if pd.isna(x) else tal(x)),
    })
    st.dataframe(tabel, key="liste", on_select="rerun", selection_mode="single-row", hide_index=True,
                 height=420,
                 column_config={" ": st.column_config.TextColumn(width=20)})
    st.caption("Klik på en prik for at se nøgletal. Klik på en række, så vises virksomheden "
               "med blåt på kortet.")
