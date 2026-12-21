# Henter koordinater til alle adresser i Aarhus Kommune fra OpenStreetMap (Overpass API).
# Gratis, intet login, ét kald. Kør selv inde fra mappen Koordinator:  python hent_koordinater.py
# Resultat: koordinater_aarhus.csv med cvr, navn, branche, postnr, adresse, lat, lon
import requests
import pandas as pd

# Område (syd, vest, nord, øst) der dækker Aarhus Kommune, så OSM ikke skal søge i hele verden
OMRAADE = "56.00,9.95,56.33,10.45"
DATA = "../Samling af CSV/Samlet.csv"
URL = "https://overpass-api.de/api/interpreter"
# Overpass kræver, at man siger hvem man er (standard-navnet fra requests bliver afvist)
HEADERS = {"User-Agent": "radar-eksamensprojekt/1.0"}

# Alle bygninger/punkter i området med gade, husnummer og postnummer
FORESPOERGSEL = f"""
[out:json][timeout:180];
nwr["addr:street"]["addr:housenumber"]["addr:postcode"]({OMRAADE});
out center;
"""


def lav_noegle(gade, husnr, postnr):
    """Fx 'Søndergade' + '1' + 8000 -> 'søndergade 1 8000' (postnr, da gadenavne går igen)"""
    return f"{gade} {husnr} {postnr}".lower()


def adresse_til_noegle(adresse, postnr):
    """Fx 'Harald Jensens Plads 3, 3. tv' + 8000 -> 'harald jensens plads 3 8000' (etage fjernes)"""
    return f"{adresse.split(',')[0].strip()} {postnr}".lower()


def osm_til_tabel(data):
    """Laver Overpass-svaret om til en tabel med noegle, lat, lon."""
    raekker = []
    for el in data["elements"]:
        tags = el["tags"]
        if "lat" in el:
            lat = el["lat"]
            lon = el["lon"]
        else:
            lat = el["center"]["lat"]
            lon = el["center"]["lon"]
        noegle = lav_noegle(tags["addr:street"], tags["addr:housenumber"], tags["addr:postcode"])
        raekker.append({"noegle": noegle,
                        "lat": lat, "lon": lon})
    tabel = pd.DataFrame(raekker)
    return tabel.drop_duplicates(subset="noegle")


def saml(virksomheder, osm):
    """Sætter lat/lon på virksomhederne ud fra adressen."""
    virksomheder = virksomheder.copy()
    noegler = []
    for i in range(len(virksomheder)):
        noegler.append(adresse_til_noegle(virksomheder["adresse"].iloc[i], virksomheder["postnr"].iloc[i]))
    virksomheder["noegle"] = noegler
    resultat = virksomheder.merge(osm, on="noegle", how="left")
    return resultat.drop(columns="noegle")


if __name__ == "__main__":
    print("Henter adresser fra OpenStreetMap ...")
    r = requests.post(URL, data={"data": FORESPOERGSEL}, headers=HEADERS, timeout=200)
    print("Status:", r.status_code)
    if not r.text.startswith("{"):
        print("Svaret er ikke JSON. Start af svaret:")
        print(r.text[:500])
        exit()
    svar = r.json()
    if "elements" not in svar or len(svar["elements"]) == 0:
        print("OSM sendte ingen adresser. Svaret var:")
        print(svar)
        exit()
    osm = osm_til_tabel(svar)
    print("Adresser fra OSM:", len(osm))

    df = pd.read_csv(DATA, usecols=["Cvr", "Navn", "Branche", "adresse", "Postnummer", "StatusKategori"],
                     dtype={"Cvr": str}, low_memory=False)
    # Kun Aarhus Kommune har adresser i Samlet.csv
    df = df[df["StatusKategori"] == "Aktiv"]
    df = df.dropna(subset=["adresse", "Postnummer"])
    df["Postnummer"] = df["Postnummer"].astype(int)
    df = df.rename(columns={"Cvr": "cvr", "Navn": "navn", "Branche": "branche", "Postnummer": "postnr"})
    df = df[["cvr", "navn", "branche", "postnr", "adresse"]]

    resultat = saml(df, osm)
    fundet = resultat["lat"].notna().sum()
    print(f"Virksomheder: {len(resultat)}, med koordinater: {fundet} ({fundet / len(resultat):.0%})")
    resultat.to_csv("koordinater_aarhus.csv", index=False)
    print("Gemt: koordinater_aarhus.csv")
