import time
import pandas as pd
from api import hent

BY = "aarhus c"

def find_kandidater(side=10, max_sider=100):
    fundet = []
    for i in range(max_sider):
        firmaer = hent("/companies", params={"maxSize": side, "offset": i * side})["companies"]
        if not firmaer:
            break
        fundet += [c for c in firmaer
                   if (c.get("postalAddress") or {}).get("city", "").lower() == BY]
        print("side", i + 1, "| Aarhus C fundet:", len(fundet))
    return fundet

kandidater = find_kandidater()

detaljer = []
for c in kandidater:
    d = hent(f"/companies/{c['id']}")
    if d.get("zipcode") == "8000":
        detaljer.append(d)
    time.sleep(0.2)

print("Virksomheder i 8000:", len(detaljer))
if detaljer:
    df = pd.json_normalize(detaljer)
    df.to_csv("adresser_8000.csv", index=False, encoding="utf-8-sig")
    print(df.columns.tolist())