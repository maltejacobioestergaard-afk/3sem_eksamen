import pandas as pd


Companies = pd.read_csv("Companies.csv", skipinitialspace=True)
Finance = pd.read_csv("Finance.csv")

# Grundtjek af hver fil: antal rækker og kolonner, datatyper, andel tomme felter pr. kolonne og dubletter på Cvr.
# Status i Companies: den blander "Aktiv"/"Ophørt" med CVR-koder som NORMAL og OPLØSTEFTERKONKURS. Saml dem til få kategorier, f.eks. aktiv, ophørt og konkurs.
# Kommuner: der er ca. 330 navne, men Danmark har 98 kommuner. Det skyldes gamle navne fra før 2007 og stavevarianter, så map dem til de 98.
# Brancher: find top 20 brancher og antal aktive virksomheder pr. branche og kommune. Det giver jer markedsstørrelse til persona og strategi.
# Sammenkobling: hvor mange Cvr fra Companies findes i Finance og omvendt? Det viser, hvor meget af datagrundlaget der har regnskabstal.
# Finance: hvilke år og nøgletal er dækket? Kig efter outliers og negative værdier.

# Grupperede så hvert cvr har alt information under sig.
# Finance_wide = (
#     Finance.groupby(["CVR", "SlutDato", "LocalName"])["Value"]
#     .first()
#     .unstack()
#     .reset_index()
# )
# Finance_wide.to_csv("Pivoterede_finance.csv", index=False)

# print(Companies["Status"].unique())

# status = Companies["Status"].str.upper()

# Companies["StatusKategori"] = "Ophørt"
# Companies.loc[status.isin(["AKTIV", "NORMAL", "FREMTID"]), "StatusKategori"] = "Aktiv"
# Companies.loc[status.str.contains("KONKURS", na=False), "StatusKategori"] = "Konkurs"
# Companies.loc[status.str.startswith("UNDER", na=False), "StatusKategori"] = "Under afvikling"

# print(Companies["StatusKategori"].value_counts())
# Companies.to_csv("Companies_status.csv", index=False)

