"""
server.py - vores API, som leverer data til BisView-appen (bisview.py).
Bygger på data/virksomheder_aarhus.csv (lavet af lav_kortdata.py).

Tre endpoints:
  GET /companies              søgning og filtre (kortet og listen)
  GET /companies/DK-{cvr}     én virksomhed (popuppen)
  GET /statistics             antal og overskud pr. postnr eller branche

Kræver BISVIEW_API_KEY i .env. Alle kald sender nøglen i headeren x-api-key.

Kør:   uvicorn server:app --reload
Prøv:  http://127.0.0.1:8000/docs
"""
import json
import os

import pandas as pd
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException

load_dotenv()
API_KEY = os.environ.get("BISVIEW_API_KEY")

DATAFIL = os.getenv("DATAFIL", "data/virksomheder_aarhus.csv")
df = pd.read_csv(DATAFIL, dtype={"cvr": str, "postnr": str}, encoding="utf-8-sig")


def verify_api_key(x_api_key: str = Header()):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Ugyldig API-nøgle")


app = FastAPI(
    title="BisView API",
    dependencies=[Depends(verify_api_key)],
)


def til_json(tabel):
    """Laver en tabel om til en liste af dicts. Tomme felter bliver til null."""
    return json.loads(tabel.to_json(orient="records"))


@app.get("/companies")
def companies(zipcode: str = None, industry: str = None, min_employees: float = None,
              has_financials: bool = None, sort: str = None, descending: bool = True,
              maxSize: int = 50, offset: int = 0):
    vis = df
    if zipcode:
        vis = vis[vis["postnr"] == zipcode]
    if industry:
        vis = vis[vis["branche"].str.contains(industry, case=False, na=False, regex=False)]
    if min_employees is not None:
        vis = vis[vis["ansatte"] >= min_employees]
    if has_financials is not None:
        vis = vis[vis["resultat"].notna() == has_financials]
    if sort:
        if sort not in df.columns:
            raise HTTPException(400, "Kan ikke sortere efter " + sort)
        vis = vis.sort_values(sort, ascending=not descending)

    if maxSize < 1 or offset < 0:
        raise HTTPException(400, "maxSize skal være mindst 1, og offset må ikke være negativ")
    side = vis.iloc[offset:offset + maxSize]
    return {"hitsTotal": len(vis), "hitsReturned": len(side),
            "maxSize": maxSize, "offset": offset, "companies": til_json(side)}


@app.get("/companies/DK-{cvr}")
def company(cvr: str):
    fundet = df[df["cvr"] == cvr]
    if fundet.empty:
        raise HTTPException(404, "CVR " + cvr + " findes ikke")
    return til_json(fundet)[0]


@app.get("/statistics")
def statistics(groupBy: str = "zipcode"):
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
