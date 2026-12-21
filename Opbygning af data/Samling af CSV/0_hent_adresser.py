import base64, csv, os, time, threading
import requests
import pandas as pd
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor

load_dotenv()
CLIENT_SECRET = os.environ.get("CLIENT_SECRET")
CLIENT_ID = os.environ.get("CLIENT_ID")
signin_token = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()

api_header = {}
laas = threading.Lock()

def login():
    global api_header
    resp = requests.post("https://apim-prd-bisview.azure-api.net/eaaa/signin",
                         headers={"Authorization": f"Basic {signin_token}"},
                         data={"grant_type": "client_credentials"}, timeout=10)
    resp.raise_for_status()
    api_header = {"Authorization": f"Bearer {resp.json()['access_token']}"}

login()

UD = "aarhus_adresser.csv"
df = pd.read_csv("Samlet.csv",
                 usecols=["Cvr", "kommuneNavn", "StatusKategori"], dtype=str)
cvrs = df[df.kommuneNavn.isin(["AARHUS", "ÅRHUS"]) & (df.StatusKategori == "Aktiv")].Cvr.unique()

faerdige = set()
if os.path.exists(UD):
    faerdige = set(pd.read_csv(UD, dtype=str).cvr)
mangler = [c for c in cvrs if c not in faerdige]
print("Mangler:", len(mangler))

def hent(cvr):
    for forsoeg in range(3):
        try:
            r = requests.get(f"https://apim-prd-bisview.azure-api.net/eaaa/companies/DK-{cvr}",
                             headers=api_header, timeout=30)
            if r.status_code == 200:
                a = r.json().get("postalAddress") or {}
                return [cvr, a.get("address"), a.get("zipcode"), a.get("city"),
                        (a.get("municipality") or {}).get("name")]
            if r.status_code == 401:
                with laas:
                    login()
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(5)
                continue
            return [cvr, None, None, None, r.status_code]
        except requests.exceptions.RequestException:
            time.sleep(5)
    return None

ny_fil = not os.path.exists(UD)
with open(UD, "a", newline="") as f, ThreadPoolExecutor(max_workers=16) as ex:
    w = csv.writer(f)
    if ny_fil:
        w.writerow(["cvr", "adresse", "postnr", "by", "kommune"])
    for i, row in enumerate(ex.map(hent, mangler)):
        if row:
            w.writerow(row)
        if i % 50 == 0:
            print(i, "/", len(mangler))
            f.flush()