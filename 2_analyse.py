import pandas as pd

S = pd.read_csv("Samlet.csv", low_memory=False)

S = S[~S["StatusKategori"].isin(["Konkurs", "Ophørt", "Under afvikling"])]
S.describe(include="all").T.to_excel("describe_samlet.xlsx")