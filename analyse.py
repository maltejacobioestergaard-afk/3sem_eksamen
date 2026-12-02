import pandas as pd
from api import hent

cvr = "43707620"
financials = hent(f"/cvr/{cvr}/financials")

df = pd.DataFrame(financials).set_index("DKLabelCategory")
df = df.drop(columns=["LocalName", "SortOrder", "IsHeader", "DiagramNumber"])
print(df)
#df.to_csv(f"financials_{cvr}.csv")