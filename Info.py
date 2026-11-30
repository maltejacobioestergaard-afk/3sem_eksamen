import pandas as pd

companies = pd.read_csv("Companies.csv", skipinitialspace=True)

# companies.info()                          # kolonner, datatyper og hukommelse (skal ikke i print)
# print(companies.describe(include="all"))  # statistik for alle kolonner

  #   Column       Dtype  
# ---  ------       -----  
#  0   UnitNumber   int64  
#  1   kommuneNavn  object 
#  2   Postnummer   float64
#  3   Navn         object 
#  4   Branche      object 
#  5   Cvr          int64  
#  6   Status       object 

# finance = pd.read_csv("Finance.csv")

# finance.info()
# print(finance.describe(include="all"))

 #   Column       Non-Null Count  Dtype  
# ---  ------       --------------  -----  
#  0   CVR          2810 non-null   int64  
#  1   LocalName    2810 non-null   object 
#  2   Value        2810 non-null   float64
#  3   Context      2810 non-null   object 
#  4   SlutDato     2810 non-null   object 
#  5   InstantDate  1140 non-null   object 
#  6   DocType      2809 non-null   object 
#  7   DKLabel      2809 non-null   object 