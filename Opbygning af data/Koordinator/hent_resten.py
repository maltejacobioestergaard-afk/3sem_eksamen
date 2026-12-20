# Trin 2 (hurtig): finder de adresser, som hent_koordinater.py ikke fandt, med ÉT kald til Overpass,
# ligesom trin 1. Matcher løsere end trin 1:
#   1) gade + husnr + postnr, med stavemåder rettet (fx "Skt." = "Sankt", "3 A" = "3A")
#   2) gade + husnr, når OSM mangler postnummer
#   3) gade + husnr uden bogstav (fx "12B" -> "12")
#   4) nærmeste husnummer på samme gade (koordinaten er så tilnærmet, typisk under 100 m)
# Kolonnen "praecision" viser hvilket trin der fandt adressen.
# Kør selv inde fra radar_api:  python hent_resten_hurtigt.py   (tager under et minut)
import re
from pathlib import Path
import requests
import pandas as pd
 
MAPPE = Path(__file__).resolve().parent
KOORDINATER = MAPPE / "koordinater_aarhus.csv"
OMRAADE = "56.00,9.95,56.33,10.45"
URL = "https://overpass-api.de/api/interpreter"
HEADERS = {"User-Agent": "radar-eksamensprojekt/1.0"}
 
# Uden krav om postnummer, så vi også får adresser hvor OSM mangler det
FORESPOERGSEL = f"""
[out:json][timeout:180];
nwr["addr:street"]["addr:housenumber"]({OMRAADE});
out center;
"""
 
FORKORTELSER = {"skt": "sankt", "st": "sankt", "chr": "christian", "fr": "frederik",
                "dr": "doktor", "kr": "kristian", "pr": "prins", "aa": "å"}
 
 
def ret_gade(gade):
    """Fx 'Skt. Pauls Gade' -> 'sanktpaulsgade' (små bogstaver, uden mellemrum og punktummer)"""
    ord_liste = re.split(r"[\s.\-]+", str(gade).lower())
    ord_liste = [FORKORTELSER.get(o, o) for o in ord_liste if o != ""]
    return "".join(ord_liste).replace("aa", "å")
 
 
def ret_husnr(husnr):
    """Fx '3 A' -> '3a'"""
    return str(husnr).lower().replace(" ", "")
 
 
def del_adresse(adresse):
    """Fx 'Harald Jensens Plads 3A, 3. tv' -> ('harald jensens plads', '3a'). Giver (None, None) hvis intet nummer."""
    foerste = str(adresse).split(",")[0].strip()
    m = re.match(r"^(.*?)\s+(\d+\s*[A-Za-z]?)$", foerste)
    if m is None:
        return None, None
    return ret_gade(m.group(1)), ret_husnr(m.group(2))
 
 
def kun_tal(husnr):
    """Fx '12b' -> 12. Giver None hvis der ikke er et tal."""
    m = re.match(r"^(\d+)", husnr)
    if m is None:
        return None
    return int(m.group(1))
 
 
def osm_til_tabel(data):
    raekker = []
    for el in data["elements"]:
        tags = el["tags"]
        if "lat" in el:
            lat, lon = el["lat"], el["lon"]
        else:
            lat, lon = el["center"]["lat"], el["center"]["lon"]
        husnr = ret_husnr(tags["addr:housenumber"])
        raekker.append({"gade": ret_gade(tags["addr:street"]), "husnr": husnr, "nr": kun_tal(husnr),
                        "postnr": str(tags.get("addr:postcode", "")).strip(), "lat": lat, "lon": lon})
    return pd.DataFrame(raekker)
 
 
def lav_opslag(osm):
    """Laver ordbøger til de fire trin."""
    med_post = {}
    uden_post = {}
    uden_bogstav = {}
    gader = {}
    for r in osm.itertuples():
        med_post.setdefault((r.gade, r.husnr, r.postnr), (r.lat, r.lon))
        uden_post.setdefault((r.gade, r.husnr), []).append((r.lat, r.lon))
        if r.nr is not None:
            uden_bogstav.setdefault((r.gade, str(r.nr)), (r.lat, r.lon))
            gader.setdefault(r.gade, []).append((r.nr, r.postnr, r.lat, r.lon))
    return med_post, uden_post, uden_bogstav, gader
 
 
def find(adresse, postnr, opslag):
    """Giver (lat, lon, praecision) eller (None, None, None)."""
    med_post, uden_post, uden_bogstav, gader = opslag
    gade, husnr = del_adresse(adresse)
    if gade is None:
        return None, None, None
    postnr = str(postnr)
    if (gade, husnr, postnr) in med_post:
        lat, lon = med_post[(gade, husnr, postnr)]
        return lat, lon, "adresse"
    if (gade, husnr) in uden_post:
        lat, lon = uden_post[(gade, husnr)][0]
        return lat, lon, "adresse"
    nr = kun_tal(husnr)
    if nr is None:
        return None, None, None
    if (gade, str(nr)) in uden_bogstav:
        lat, lon = uden_bogstav[(gade, str(nr))]
        return lat, lon, "adresse uden bogstav"
    if gade in gader:
        kandidater = gader[gade]
        # Foretræk samme postnummer, så samme gadenavn i to byer ikke blandes sammen
        samme_post = [k for k in kandidater if k[1] == postnr]
        if len(samme_post) > 0:
            kandidater = samme_post
        naermeste = min(kandidater, key=lambda k: abs(k[0] - nr))
        return naermeste[2], naermeste[3], "gade (nærmeste husnr)"
    return None, None, None
 
 
def udfyld(df, opslag):
    """Udfylder lat/lon hvor de mangler. Rører ikke koordinater der allerede findes."""
    df = df.copy()
    if "praecision" not in df.columns:
        df["praecision"] = None
        df.loc[df["lat"].notna(), "praecision"] = "adresse"
    for i in df.index[df["lat"].isna()]:
        lat, lon, praecision = find(df.at[i, "adresse"], df.at[i, "postnr"], opslag)
        if lat is not None:
            df.at[i, "lat"] = lat
            df.at[i, "lon"] = lon
            df.at[i, "praecision"] = praecision
    return df
 
 
if __name__ == "__main__":
    df = pd.read_csv(KOORDINATER, dtype={"cvr": str})
    foer = df["lat"].notna().sum()
    print(f"Før: {foer} af {len(df)} har koordinater ({foer / len(df):.0%})")
    print("Henter adresser fra OpenStreetMap (ét kald, ca. 30 sek.) ...")
    r = requests.post(URL, data={"data": FORESPOERGSEL}, headers=HEADERS, timeout=200)
    if r.status_code != 200 or not r.text.startswith("{"):
        print("Overpass svarede ikke som forventet (status", r.status_code, "). Prøv igen om lidt.")
        print(r.text[:300])
        raise SystemExit(1)
    osm = osm_til_tabel(r.json())
    print("Adresser fra OSM:", len(osm))
    df = udfyld(df, lav_opslag(osm))
    df.to_csv(KOORDINATER, index=False)
    efter = df["lat"].notna().sum()
    print(f"Efter: {efter} af {len(df)} har koordinater ({efter / len(df):.0%}), {efter - foer} nye")
    print(df["praecision"].value_counts().to_string())
 