"""
server.py - API som OTARI kan sælge til kunder. Bygger på data/virksomheder_aarhus.csv.

Kunden sender sin API-nøgle i headeren X-API-Key.
  gratis: navn, adresse og branche, højst 10 resultater pr. kald
  betalt: alle felter inkl. regnskab, plus /statistics. Betaler pr. kald.
  intern: OTARIs eget kort (app.py) - som betalt, men koster ikke noget.

Kør:   uvicorn server:app --reload
Prøv:  http://127.0.0.1:8000/docs
"""
import json
import os

import pandas as pd
from fastapi import FastAPI, Header, HTTPException

DATAFIL = os.getenv("DATAFIL", "data/virksomheder_aarhus.csv")
df = pd.read_csv(DATAFIL, dtype={"cvr": str, "postnr": str}, encoding="utf-8-sig")

app = FastAPI(title="OTARI virksomheds-API")

# Kunderne og deres abonnement. I virkeligheden ville de ligge i en database.
KUNDER = {
    "gratis-123": {"navn": "Demo Gratis", "abonnement": "gratis"},
    "betalt-456": {"navn": "Demo Betalt", "abonnement": "betalt"},
    "kort-intern": {"navn": "OTARIs eget kort", "abonnement": "intern"},  # gratis, ingen grænse
}   
GRATIS_FELTER = ["cvr", "navn", "adresse", "postnr", "branche"]
PRIS_PR_KALD = 0.50   # kr. for betalte kunder
forbrug = {}          # antal kald pr. API-nøgle


def tjek_kunde(noegle, kun_betalt=False):
    """Tjekker nøglen, tæller kaldet og returnerer kundens abonnement."""
    if noegle not in KUNDER:
        raise HTTPException(401, "Ugyldig eller manglende API-nøgle")
    abonnement = KUNDER[noegle]["abonnement"]
    if kun_betalt and abonnement == "gratis":
        raise HTTPException(403, "Kræver betalt abonnement")
    forbrug[noegle] = forbrug.get(noegle, 0) + 1
    return abonnement


def til_json(tabel):
    """Laver en tabel om til en liste af dicts. Tomme felter bliver til null."""
    return json.loads(tabel.to_json(orient="records"))


@app.get("/companies")
def companies(zipcode: str = None, industry: str = None, min_employees: float = None,
              has_financials: bool = None, sort: str = None, descending: bool = True,
              maxSize: int = 50, offset: int = 0, x_api_key: str = Header(None)):
    abonnement = tjek_kunde(x_api_key)
    vis = df
    if zipcode:
        vis = vis[vis["postnr"] == zipcode]
    if industry:
        vis = vis[vis["branche"].str.contains(industry, case=False, na=False)]
    if min_employees is not None:
        vis = vis[vis["ansatte"] >= min_employees]
    if has_financials is not None:
        vis = vis[vis["resultat"].notna() == has_financials]
    if sort:
        if sort not in df.columns:
            raise HTTPException(400, "Kan ikke sortere efter " + sort)
        vis = vis.sort_values(sort, ascending=not descending)

    if abonnement == "gratis":
        vis = vis[GRATIS_FELTER]
        maxSize = min(maxSize, 10)

    side = vis.iloc[offset:offset + maxSize]
    return {"hitsTotal": len(vis), "hitsReturned": len(side),
            "maxSize": maxSize, "offset": offset, "companies": til_json(side)}


@app.get("/companies/DK-{cvr}")
def company(cvr: str, x_api_key: str = Header(None)):
    abonnement = tjek_kunde(x_api_key)
    fundet = df[df["cvr"] == cvr]
    if fundet.empty:
        raise HTTPException(404, "CVR " + cvr + " findes ikke")
    if abonnement == "gratis":
        fundet = fundet[GRATIS_FELTER]
    return til_json(fundet)[0]


@app.get("/statistics")
def statistics(groupBy: str = "zipcode", x_api_key: str = Header(None)):
    tjek_kunde(x_api_key, kun_betalt=True)
    if groupBy == "zipcode":
        kolonne = "postnr"
    elif groupBy == "industry":
        kolonne = "branche"
    else:
        raise HTTPException(400, "groupBy skal være zipcode eller industry")
    stat = df.groupby(kolonne).agg(antal=("cvr", "count"),
                                   med_regnskab=("resultat", "count"),
                                   gns_resultat=("resultat", "mean"))
    return til_json(stat.reset_index().sort_values("antal", ascending=False))


@app.get("/usage")
def usage(x_api_key: str = Header(None)):
    """Viser kundens forbrug og pris. Grundlaget for regningen."""
    if x_api_key not in KUNDER:
        raise HTTPException(401, "Ugyldig eller manglende API-nøgle")
    kunde = KUNDER[x_api_key]
    antal = forbrug.get(x_api_key, 0)
    pris = antal * PRIS_PR_KALD if kunde["abonnement"] == "betalt" else 0
    return {"kunde": kunde["navn"], "abonnement": kunde["abonnement"],
            "antal_kald": antal, "pris_kr": pris}


@app.get("/dataquality")
def dataquality():
    """Internt endpoint for OTARI (sælges ikke): hvor mange felter mangler?"""
    return {"antal_virksomheder": len(df),
            "dubletter_cvr": int(df["cvr"].duplicated().sum()),
            "mangler": {kol: int(df[kol].isna().sum()) for kol in df.columns}}
