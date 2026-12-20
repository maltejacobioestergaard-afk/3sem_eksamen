"""
lav_kortdata.py - laver data/virksomheder_aarhus.csv, som kortet (bisview.py) læser.

1. Læs Opbygning af data/Samling af CSV/Samlet.csv (CVR + regnskab) og behold aktive virksomheder i Aarhus Kommune
2. Giv kolonnerne de navne, kortet bruger
3. Hent koordinater fra Opbygning af data/Koordinator/koordinater_aarhus.csv (koblet på CVR-nummeret)
4. Gem data/virksomheder_aarhus.csv

Kør:  python lav_kortdata.py
"""
import pandas as pd

KOLONNER = {"Cvr": "cvr", "Navn": "navn", "adresse": "adresse", "Postnummer": "postnr",
            "Branche": "branche", "Assets": "aktiver", "Equity": "egenkapital",
            "ProfitLoss": "resultat", "GrossProfitLoss": "bruttofortjeneste",
            "Revenue": "omsaetning", "AverageNumberOfEmployees": "ansatte"}

# 1. Kun aktive virksomheder i Aarhus Kommune
df = pd.read_csv("Opbygning af data/Samling af CSV/Samlet.csv", dtype={"Cvr": str, "Postnummer": str})
df = df[(df["kommuneNavn"].str.upper() == "AARHUS") & (df["StatusKategori"] == "Aktiv")]
print(len(df), "aktive virksomheder i Aarhus")

# 2. Kolonnenavne som kortet forventer
df["regnskabsaar"] = pd.to_datetime(df["SlutDato"], errors="coerce").dt.year
df = df.rename(columns=KOLONNER)[[*KOLONNER.values(), "regnskabsaar"]]

# 3. Koordinater fra OpenStreetMap (Opbygning af data/Koordinator), koblet på CVR (én række pr. CVR)
koord = pd.read_csv("Opbygning af data/Koordinator/koordinater_aarhus.csv", dtype={"cvr": str},
                    usecols=["cvr", "lat", "lon", "praecision"])
df = df.merge(koord.drop_duplicates("cvr"), on="cvr", how="left")

# 4. Gem
df.to_csv("data/virksomheder_aarhus.csv", index=False, encoding="utf-8-sig")
print("Gemt data/virksomheder_aarhus.csv:", len(df), "virksomheder,",
      df["resultat"].notna().sum(), "med regnskab,", df["lat"].notna().sum(), "med koordinater")
print(df["praecision"].value_counts(dropna=False))
