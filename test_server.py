"""
test_server.py - tests af server.py.

Testene bruger test_data.csv (4 falske virksomheder) i stedet for den store fil,
så vi ved præcis, hvad svarene skal være.

Kør:  pytest -v
"""
import os

os.environ["DATAFIL"] = os.path.join(os.path.dirname(__file__), "test_data.csv")
os.environ["BISVIEW_API_KEY"] = "test-noegle"  # før server importeres!

from fastapi.testclient import TestClient  # noqa: E402
from server import app  # noqa: E402

client = TestClient(app, headers={"x-api-key": "test-noegle"})


# --- /companies: filtre, sortering og sider ---

def test_alle_virksomheder_og_noegle():
    assert client.get("/companies").json()["hitsTotal"] == 4
    assert TestClient(app).get("/companies").status_code == 422  # uden nøgle
    assert TestClient(app).get("/companies", headers={"x-api-key": "forkert"}).status_code == 401


def test_filtrer_paa_postnr():
    svar = client.get("/companies", params={"zipcode": "8000"}).json()
    assert svar["hitsTotal"] == 2


def test_filtrer_paa_branche_uden_store_bogstaver():
    svar = client.get("/companies", params={"industry": "bager"}).json()
    assert svar["companies"][0]["navn"] == "Bager A/S"


def test_filtrer_paa_ansatte_og_regnskab():
    assert client.get("/companies", params={"min_employees": 10}).json()["hitsTotal"] == 2
    assert client.get("/companies", params={"has_financials": False}).json()["hitsTotal"] == 1


def test_sorter_efter_resultat():
    svar = client.get("/companies", params={"sort": "resultat", "has_financials": True}).json()
    assert [v["resultat"] for v in svar["companies"]] == [300, 100, -50]


def test_sorter_efter_ukendt_kolonne_giver_400():
    assert client.get("/companies", params={"sort": "findesikke"}).status_code == 400


def test_sider_med_maxsize_og_offset():
    svar = client.get("/companies", params={"maxSize": 2, "offset": 2}).json()
    assert svar["hitsReturned"] == 2
    assert svar["companies"][0]["cvr"] == "33333333"


# --- /companies/DK-{cvr}: én virksomhed ---

def test_en_virksomhed():
    virksomhed = client.get("/companies/DK-11111111").json()
    assert virksomhed["navn"] == "Bager A/S"
    assert virksomhed["resultat"] == 100


def test_tomme_felter_bliver_null():
    assert client.get("/companies/DK-44444444").json()["resultat"] is None


def test_ukendt_cvr_giver_404():
    assert client.get("/companies/DK-99999999").status_code == 404


# --- /statistics ---

def test_statistik_pr_postnr():
    stat = client.get("/statistics", params={"groupBy": "zipcode"}).json()
    aarhus_c = [r for r in stat if r["postnr"] == "8000"][0]
    assert aarhus_c["antal"] == 2
    assert aarhus_c["gns_resultat"] == 25   # (100 + -50) / 2


def test_statistik_pr_branche():
    stat = client.get("/statistics", params={"groupBy": "industry"}).json()
    assert len(stat) == 4


def test_statistik_med_forkert_gruppe_giver_400():
    assert client.get("/statistics", params={"groupBy": "by"}).status_code == 400
