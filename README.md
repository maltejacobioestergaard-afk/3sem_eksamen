# BisView – kort over virksomheder i Aarhus Kommune

Det her er vores prototype på en ny version af BisView. Det er et kort over de ca. 54.000 aktive virksomheder i Aarhus Kommune, hvor man kan søge, filtrere på område og branche og se nøgletal fra regnskabet. Virksomheder med overskud og underskud har hver sin farve, og dem uden regnskab er grå.

Appen er bygget i Streamlit og henter sine data fra vores eget API, som er lavet i FastAPI. API'et bygger på CSV-filerne.

## Mapper og filer

```
├── bisview.py               appen (Streamlit + folium)
├── stil/                    designsystemet (tokens.css og bisview.css)
├── .streamlit/              Streamlit-indstillinger
├── server.py                vores API med 3 endpoints
├── test_server.py           tests af API'et (pytest)
├── test_data.csv            4 falske virksomheder, som testene bruger
├── lav_kortdata.py          laver data/virksomheder_aarhus.csv
├── api.py                   login og kald til OTARIs BisView-API
├── requirements.txt
├── Opbygning af data/       gruppens forbehandling af de udleverede filer
│   ├── Samling af CSV/      rensning: Companies.csv + Finance.csv -> Samlet.csv
│   └── Koordinator/         geokodning via OpenStreetMap -> koordinater_aarhus.csv
└── data/
    └── virksomheder_aarhus.csv  det, API'et og appen læser
```

## Installation

Vi har brugt Python 3.9.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```
`.env`-filen skal have login til BisView (bruges af `api.py`) og nøglen til vores eget API: `BISVIEW_API_KEY=...`. Lav nøglen med `python -c "import secrets; print(secrets.token_urlsafe(32))"`. `.env` må **aldrig** committes, og det samme gælder `venv/`. Begge står i `.gitignore`.

## Data

De store CSV-filer i `Opbygning af data/` ligger i Git LFS. Hent dem efter clone med:

```bash
git lfs pull
```

Derefter laver man filen, som API'et og appen bruger:

```bash
python lav_kortdata.py
```

Scriptet tager de aktive virksomheder i Aarhus fra `Opbygning af data/Samling af CSV/Samlet.csv`, kobler koordinaterne på fra `Opbygning af data/Koordinator/koordinater_aarhus.csv` og gemmer resultatet i `data/virksomheder_aarhus.csv`.

## API'et

| Endpoint | Hvad det giver | Bruges i appen til |
|---|---|---|
| `GET /companies` | Liste der kan filtreres på `zipcode`, `industry`, `min_employees` og `has_financials`, sorteres med `sort` og deles op med `maxSize` og `offset` | Kortet og listen |
| `GET /companies/DK-{cvr}` | Én virksomhed med stamdata, koordinater og nøgletal | Popuppen |
| `GET /statistics?groupBy=zipcode` (eller `industry`) | Antal virksomheder og gennemsnitligt resultat pr. postnr eller branche | Listen af postnumre, som appen henter ét ad gangen |

Eksempel: `/companies?zipcode=8000&industry=bager&sort=resultat`

Alle kald skal sende nøglen i headeren `x-api-key`. Mangler nøglen, svarer API'et 422, og er den forkert, svarer det 401. Hvis et CVR ikke findes, svarer det 404, og hvis en parameter er forkert, svarer det 400.

## Sådan kører man det

Start API'et i én terminal:

```bash
uvicorn server:app
```

Åbn http://127.0.0.1:8000/docs, hvor man kan prøve alle endpoints i browseren.

Start appen i en anden terminal:

```bash
streamlit run bisview.py
```

Når API'et kører, henter appen data fra det, ét postnr ad gangen. Kører det ikke (fx på Streamlit Cloud), læser appen bare `data/virksomheder_aarhus.csv` direkte. I terminalen står der, hvilken af delene den gjorde.

## Tests

```bash
pytest -v
```

Der er 13 tests af de tre endpoints. De bruger `test_data.csv` i stedet for de rigtige data, så vi ved præcis, hvad svaret skal være. Testene tjekker blandt andet filtre, sortering, sider, at tomme felter bliver til `null`, og at forkerte input giver 400 eller 404.
