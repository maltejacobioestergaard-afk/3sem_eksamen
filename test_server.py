"""
test_server.py - tests af server.py.

Testene bruger test_data.csv (4 falske virksomheder) i stedet for den store fil,
så vi ved præcis, hvad svarene skal være.

Kør:  pytest -v
"""
import os

os.environ["DATAFIL"] = os.path.join(os.path.dirname(__file__), "test_data.csv")

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402

client = TestClient(server.app)
GRATIS = {"X-API-Key": "gratis-123"}
BETALT = {"X-API-Key": "betalt-456"}


# --- Adgang og betaling ---

def test_uden_noegle_giver_401():
    assert client.get("/companies").status_code == 401


def test_forkert_noegle_giver_401():
    assert client.get("/companies", headers={"X-API-Key": "forkert"}).status_code == 401


def test_gratis_faar_kun_basisfelter():
    virksomhed = client.get("/companies/DK-11111111", headers=GRATIS).json()
    assert virksomhed["navn"] == "Bager A/S"
    assert "resultat" not in virksomhed


def test_gratis_faar_hoejst_10_resultater():
    svar = client.get("/companies", params={"maxSize": 500}, headers=GRATIS).json()
    assert svar["maxSize"] == 10


def test_gratis_kan_ikke_se_statistik():
    assert client.get("/statistics", headers=GRATIS).status_code == 403


def test_betalt_faar_regnskab():
    virksomhed = client.get("/companies/DK-11111111", headers=BETALT).json()
    assert virksomhed["resultat"] == 100


def test_forbrug_taelles_og_prissaettes():
    server.forbrug.clear()
    client.get("/companies", headers=BETALT)
    client.get("/companies/DK-11111111", headers=BETALT)
    svar = client.get("/usage", headers=BETALT).json()
    assert svar["antal_kald"] == 2
    assert svar["pris_kr"] == 1.0


def test_kortets_interne_noegle_har_ingen_graense_og_er_gratis():
    server.forbrug.clear()
    intern = {"X-API-Key": "kort-intern"}
    svar = client.get("/companies", params={"maxSize": 500}, headers=intern).json()
    assert svar["maxSize"] == 500
    assert client.get("/usage", headers=intern).json()["pris_kr"] == 0


# --- Filtre, sortering og sider ---

def test_alle_virksomheder():
    assert client.get("/companies", headers=BETALT).json()["hitsTotal"] == 4


def test_filtrer_paa_postnr():
    svar = client.get("/companies", params={"zipcode": "8000"}, headers=BETALT).json()
    assert svar["hitsTotal"] == 2


def test_filtrer_paa_branche_uden_store_bogstaver():
    svar = client.get("/companies", params={"industry": "bager"}, headers=BETALT).json()
    assert svar["companies"][0]["navn"] == "Bager A/S"


def test_filtrer_paa_ansatte_og_regnskab():
    svar = client.get("/companies", params={"min_employees": 10}, headers=BETALT).json()
    assert svar["hitsTotal"] == 2
    svar = client.get("/companies", params={"has_financials": False}, headers=BETALT).json()
    assert svar["hitsTotal"] == 1


def test_sorter_efter_resultat():
    params = {"sort": "resultat", "has_financials": True}
    svar = client.get("/companies", params=params, headers=BETALT).json()
    assert [v["resultat"] for v in svar["companies"]] == [300, 100, -50]


def test_sorter_efter_ukendt_kolonne_giver_400():
    svar = client.get("/companies", params={"sort": "findesikke"}, headers=BETALT)
    assert svar.status_code == 400


def test_sider_med_maxsize_og_offset():
    params = {"maxSize": 2, "offset": 2}
    svar = client.get("/companies", params=params, headers=BETALT).json()
    assert svar["hitsReturned"] == 2
    assert svar["companies"][0]["cvr"] == "33333333"


# --- Enkelt virksomhed, statistik og datakvalitet ---

def test_tomme_felter_bliver_null():
    virksomhed = client.get("/companies/DK-44444444", headers=BETALT).json()
    assert virksomhed["resultat"] is None


def test_ukendt_cvr_giver_404():
    assert client.get("/companies/DK-99999999", headers=BETALT).status_code == 404


def test_statistik_pr_postnr():
    stat = client.get("/statistics", params={"groupBy": "zipcode"}, headers=BETALT).json()
    for raekke in stat:
        if raekke["postnr"] == "8000":
            assert raekke["antal"] == 2
            assert raekke["gns_resultat"] == 25   # (100 + -50) / 2


def test_statistik_med_forkert_gruppe_giver_400():
    svar = client.get("/statistics", params={"groupBy": "by"}, headers=BETALT)
    assert svar.status_code == 400


def test_datakvalitet():
    svar = client.get("/dataquality").json()
    assert svar["antal_virksomheder"] == 4
    assert svar["mangler"]["resultat"] == 1
