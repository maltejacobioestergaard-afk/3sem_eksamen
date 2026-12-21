import pandas as pd

Companies = pd.read_csv("Companies_status.csv")
Finance = pd.read_csv("Pivoterede_finance.csv")
Aarhus = pd.read_csv("aarhus_adresser.csv", dtype=str, usecols=["cvr", "adresse", "kommune"])

# Fjern fejl-linjer (401/404) og dubletter i adresserne
Aarhus = Aarhus[Aarhus.adresse.notna()].drop_duplicates("cvr")
Aarhus["cvr"] = Aarhus["cvr"].astype("int64")

samlet = pd.merge(
    Companies,
    Finance,
    left_on="Cvr",
    right_on="CVR",
    how="left"
).drop(columns="CVR")

# Tilføj Aarhus-adresser (kun adresse og kommune)
samlet = pd.merge(
    samlet,
    Aarhus,
    left_on="Cvr",
    right_on="cvr",
    how="left"
).drop(columns="cvr")

# Tilføj koordinater (lat/lon) fra OpenStreetMap
Koordinater = pd.read_csv("../Koordinator/koordinater_aarhus.csv", usecols=["cvr", "lat", "lon"])
Koordinater = Koordinater.drop_duplicates("cvr")

samlet = pd.merge(
    samlet,
    Koordinater,
    left_on="Cvr",
    right_on="cvr",
    how="left"
).drop(columns="cvr")

# Flyt adresse ind som kolonne nr. 2
samlet.insert(1, "adresse", samlet.pop("adresse"))

print(samlet.shape)
print(samlet.head())

samlet.to_csv("Samlet_raa.csv", index=False)

beloebskolonner = [
    "Assets",
    "CashAndCashEquivalents",
    "Equity",
    "GrossProfitLoss",
    "GrossResult",
    "LongtermLiabilitiesOtherThanProvisions",
    "OtherFinanceExpenses",
    "OtherFinanceIncome",
    "ProfitLoss",
    "ProfitLossFromOrdinaryActivitiesBeforeTax",
    "ProfitLossFromOrdinaryOperatingActivities",
    "Revenue",
    "ShorttermLiabilitiesOtherThanProvisions",
]

datatyper = {
    "UnitNumber": "int64",
    "kommuneNavn": "category",
    "Postnummer": "Int16",
    "Navn": "string",
    "Branche": "category",
    "Cvr": "string",
    "Status": "category",
    "StatusKategori": "category",
    "AverageNumberOfEmployees": "float64",
    "adresse": "string",
    "kommune": "category",
    "lat": "float64",
    "lon": "float64",
    **{kolonne: "float64" for kolonne in beloebskolonner},
}

# Disse nøgletal slettes (se R9)
slettes = ["EquityRatio", "LiquidityRatio", "ReturnOnEquity"]

# CSV-filen gemmer ikke datatyper, så de sættes ved indlæsningen
Samlet = pd.read_csv(
    "Samlet_raa.csv",
    dtype=datatyper,
    parse_dates=["SlutDato"],
    usecols=lambda kolonne: kolonne not in slettes,
)

# show_counts=True viser Non-Null Count, også ved store datasæt
Samlet.info(show_counts=True)

# R1: Samme CVR flere gange. Behold nyeste SlutDato
Samlet = Samlet.sort_values("SlutDato", na_position="first").drop_duplicates("Cvr", keep="last")

# R2: Er et beløb over 1.000 mia. kr., tømmes alle pengetal i rækken
Samlet.loc[(Samlet[beloebskolonner] > 1e12).any(axis=1), beloebskolonner] = float("nan")

# R3: Aktiver, gæld, omsætning og ansatte under 0 sættes til NaN
kolonner = ["Assets", "LongtermLiabilitiesOtherThanProvisions",
            "ShorttermLiabilitiesOtherThanProvisions", "Revenue", "AverageNumberOfEmployees"]
Samlet[kolonner] = Samlet[kolonner].mask(Samlet[kolonner] < 0)

# R4: Finansielle omkostninger med minus får vendt fortegnet
Samlet["OtherFinanceExpenses"] = Samlet["OtherFinanceExpenses"].abs()

# R4: Finansielle indtægter med minus får kun et flag (kan være kurstab)
Samlet["flag_negativ_finansindtaegt"] = Samlet["OtherFinanceIncome"] < 0

# R5: Ansatte
kol = "AverageNumberOfEmployees"

# Trin 1: Runde tusinder divideres med 1.000
Samlet.loc[(Samlet[kol] >= 1000) & (Samlet[kol] % 1000 == 0), kol] /= 1000

# Trin 2: Fjern antal over 30.000
Samlet.loc[Samlet[kol] > 30_000, kol] = float("nan")

# Trin 3: Fjern antal fra 50 og op med under 10.000 kr. pr. ansat
stoerrelse = Samlet[["Assets", "Revenue", "GrossProfitLoss"]].abs().max(axis=1)
Samlet.loc[(Samlet[kol] >= 50) & (stoerrelse / Samlet[kol] < 10_000), kol] = float("nan")

# R6: Egenkapital og likvider må ikke være større end aktiverne
# Tolerance: 1 % af aktiverne, dog mindst 1.000 kr. (afrunding)
graense = Samlet["Assets"] + (Samlet["Assets"] * 0.01).clip(lower=1000)

Samlet.loc[Samlet["Equity"] > graense, "Equity"] = float("nan")
Samlet.loc[Samlet["CashAndCashEquivalents"] > graense, "CashAndCashEquivalents"] = float("nan")
Samlet.loc[Samlet["CashAndCashEquivalents"] < 0, "CashAndCashEquivalents"] = float("nan")

# R9: Beregn selv nøgletallene. Nævneren skal være over 0
aktiver = Samlet["Assets"].where(Samlet["Assets"] > 0)
egenkapital = Samlet["Equity"].where(Samlet["Equity"] > 0)

Samlet["Soliditet_pct"] = Samlet["Equity"] / aktiver * 100
Samlet["ROE_pct"] = Samlet["ProfitLoss"] / egenkapital * 100

# Gem de rensede data
Samlet.to_csv("Samlet.csv", index=False)