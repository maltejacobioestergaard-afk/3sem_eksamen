import base64
import requests
import os
from dotenv import load_dotenv
load_dotenv()
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
if not CLIENT_ID or not CLIENT_SECRET:
    raise SystemExit("Mangler CLIENT_ID eller CLIENT_SECRET i .env")
signin_token = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
resp = requests.post("https://apim-prd-bisview.azure-api.net/eaaa/signin",
headers={"Authorization": f"Basic {signin_token}",
"Content-Type": "application/x-www-form-urlencoded"},
data={"grant_type": "client_credentials"},
timeout = 30)
print(resp.status_code, resp.text)
access_token = resp.json()['access_token']
api_header = {"Authorization": f"Bearer {access_token}"}
BASE = "https://apim-prd-bisview.azure-api.net/eaaa"

def hent(sti, params=None):
    r = requests.get(BASE + sti, headers=api_header, params=params, timeout=30)
    r.raise_for_status()
    return r.json()
    
# Data hentes via disse endpoints (brug den allerede definerede api_header)
# GET single company:https://apim-prd-bisview.azure-api.net/eaaa/companies/DK-11620094
# GET companies: https://apim-prd-bisview.azure-api.net/eaaa/companies?maxSize=10&offset=33
# GET financial data:https://apim-prd-bisview.azure-api.net/eaaa/cvr/35669825/financials
if __name__ == "__main__":
    companies = hent("/companies", params={"maxSize": 10, "offset": 33})
    # print(companies)

    company = hent("/companies/DK-11620094")
    print(company)

    cvr = "35669825"
    financials = hent(f"/cvr/{cvr}/financials")
    print(financials)