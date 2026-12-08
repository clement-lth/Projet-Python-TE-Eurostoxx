"""Univers d'investissement : tous les titres passés par l'Euro Stoxx 50 depuis fin 2017.

Le fichier des poids officiels (STOXX) identifie les titres par leur code SEDOL. La table
CORRESPONDANCE ci-dessous traduit chaque SEDOL en ticker Yahoo Finance.

Cinq titres ne sont plus cotés en euros sur Yahoo (radiés de leur marché européen). On utilise
alors une autre cotation de la même société, convertie en euros (dernière colonne = devise) :
  - CRH        : CRH (New York, USD) ;
  - Flutter    : FLUT (New York, USD) ;
  - Unilever NV: ULVR.L (Unilever plc à Londres, en pence), économiquement équivalente ;
  - Unibail-Rodamco-Westfield : UNBLF (marché hors cote américain, USD).

Linde plc (LIN.DE, Francfort) ne cote qu'à partir du 29/10/2018 : avant, on raccorde la série
avec le cours de LIN à New York (USD converti en euros), voir RACCORDS.
Ces choix ont été vérifiés : l'indice recalculé avec les poids officiels et ces cours suit
^STOXX50E à 0,1-0,2 % près chaque trimestre.
"""

INDICE = "^STOXX50E"

# Taux de change Yahoo utilisés pour convertir en euros
CHANGES = {
    "USD": "EURUSD=X",    # 1 EUR = x USD   ->  prix en EUR = prix en USD / x
    "GBp": "GBPEUR=X",    # 1 GBP = x EUR   ->  prix en EUR = prix en pence / 100 * x
}

# Séries raccordées : ticker -> (ticker de remplacement, devise, date à partir de laquelle
# on utilise le vrai ticker). Avant cette date, on prend les variations du remplaçant.
RACCORDS = {
    "LIN.DE": ("LIN", "USD", "2018-10-29"),
}

# SEDOL -> (ticker Yahoo, nom, secteur, devise de la cotation Yahoo)
CORRESPONDANCE = {
    # Énergie
    "714505": ("ENI.MI", "Eni", "Énergie", "EUR"),
    "B15C55": ("TTE.PA", "TotalEnergies", "Énergie", "EUR"),
    # Technologie
    "B3MSM2": ("AMS.MC", "Amadeus", "Technologie", "EUR"),
    "BJDS7L": ("PRX.AS", "Prosus", "Technologie", "EUR"),
    "484628": ("SAP.DE", "SAP", "Technologie", "EUR"),
    "B929F4": ("ASML.AS", "ASML", "Technologie", "EUR"),
    "588950": ("IFX.DE", "Infineon", "Technologie", "EUR"),
    # Matériaux
    "B1YXBJ": ("AI.PA", "Air Liquide", "Matériaux", "EUR"),
    "508657": ("BAS.DE", "BASF", "Matériaux", "EUR"),
    "G5495010": ("LIN.DE", "Linde", "Matériaux", "EUR"),
    # Télécoms
    "590294": ("NOKIA.HE", "Nokia", "Télécoms", "EUR"),
    "584235": ("DTE.DE", "Deutsche Telekom", "Télécoms", "EUR"),
    "517617": ("ORA.PA", "Orange", "Télécoms", "EUR"),
    "573252": ("TEF.MC", "Telefónica", "Télécoms", "EUR"),
    # Santé
    "721247": ("EL.PA", "EssilorLuxottica", "Santé", "EUR"),
    "598662": ("PHIA.AS", "Philips", "Santé", "EUR"),
    "BNHKYX": ("ARGX.BR", "argenx", "Santé", "EUR"),
    "506921": ("BAYN.DE", "Bayer", "Santé", "EUR"),
    "567173": ("SAN.PA", "Sanofi", "Santé", "EUR"),
    "BT7JGG": ("FRE.DE", "Fresenius", "Santé", "EUR"),
    # Industrie
    "738048": ("SGO.PA", "Saint-Gobain", "Industrie", "EUR"),
    "018270": ("CRH", "CRH", "Industrie", "USD"),
    "B1XH02": ("DG.PA", "Vinci", "Industrie", "EUR"),
    "401225": ("AIR.PA", "Airbus", "Industrie", "EUR"),
    "B058TZ": ("SAF.PA", "Safran", "Industrie", "EUR"),
    "533458": ("RHM.DE", "Rheinmetall", "Industrie", "EUR"),
    "572797": ("SIE.DE", "Siemens", "Industrie", "EUR"),
    "483410": ("SU.PA", "Schneider Electric", "Industrie", "EUR"),
    "461785": ("DHL.DE", "DHL Group", "Industrie", "EUR"),
    "B09M9D": ("KNEBV.HE", "Kone", "Industrie", "EUR"),
    "567151": ("WKL.AS", "Wolters Kluwer", "Industrie", "EUR"),
    "BMTVQK": ("ENR.DE", "Siemens Energy", "Industrie", "EUR"),
    # Finance
    "550190": ("BBVA.MC", "BBVA", "Finance", "EUR"),
    "570594": ("SAN.MC", "Banco Santander", "Finance", "EUR"),
    "730968": ("BNP.PA", "BNP Paribas", "Finance", "EUR"),
    "575035": ("DBK.DE", "Deutsche Bank", "Finance", "EUR"),
    "BZ5739": ("INGA.AS", "ING", "Finance", "EUR"),
    "407683": ("ISP.MI", "Intesa Sanpaolo", "Finance", "EUR"),
    "BFM0SV": ("NDA-FI.HE", "Nordea", "Finance", "EUR"),
    "BYMXPS": ("UCG.MI", "UniCredit", "Finance", "EUR"),
    "596651": ("GLE.PA", "Société Générale", "Finance", "EUR"),
    "702196": ("DB1.DE", "Deutsche Börse", "Finance", "EUR"),
    "BZ1HM4": ("ADYEN.AS", "Adyen", "Finance", "EUR"),
    "523148": ("ALV.DE", "Allianz", "Finance", "EUR"),
    "708842": ("CS.PA", "AXA", "Finance", "EUR"),
    "529412": ("MUV2.DE", "Munich Re", "Finance", "EUR"),
    # Immobilier
    "BF2PQ0": ("UNBLF", "Unibail-Rodamco-Westfield", "Immobilier", "USD"),
    "BBJPFY": ("VNA.DE", "Vonovia", "Immobilier", "EUR"),
    # Consommation discrétionnaire
    "575602": ("BMW.DE", "BMW", "Consommation discrétionnaire", "EUR"),
    "552902": ("MBG.DE", "Mercedes-Benz", "Consommation discrétionnaire", "EUR"),
    "549716": ("VOW3.DE", "Volkswagen", "Consommation discrétionnaire", "EUR"),
    "BD6G50": ("RACE.MI", "Ferrari", "Consommation discrétionnaire", "EUR"),
    "BMD8KX": ("STLAM.MI", "Stellantis", "Consommation discrétionnaire", "EUR"),
    "403197": ("ADS.DE", "Adidas", "Consommation discrétionnaire", "EUR"),
    "525397": ("RMS.PA", "Hermès", "Consommation discrétionnaire", "EUR"),
    "550507": ("KER.PA", "Kering", "Consommation discrétionnaire", "EUR"),
    "406141": ("MC.PA", "LVMH", "Consommation discrétionnaire", "EUR"),
    "BP9DL9": ("ITX.MC", "Inditex", "Consommation discrétionnaire", "EUR"),
    "BNZGVV": ("UMG.AS", "Universal Music Group", "Consommation discrétionnaire", "EUR"),
    "483477": ("VIV.PA", "Vivendi", "Consommation discrétionnaire", "EUR"),
    "BWXC0Z": ("FLUT", "Flutter Entertainment", "Consommation discrétionnaire", "USD"),
    # Consommation de base
    "405780": ("OR.PA", "L'Oréal", "Consommation de base", "EUR"),
    "BYYHL2": ("ABI.BR", "AB InBev", "Consommation de base", "EUR"),
    "468232": ("RI.PA", "Pernod Ricard", "Consommation de base", "EUR"),
    "B1Y9TB": ("BN.PA", "Danone", "Consommation de base", "EUR"),
    "BD0Q39": ("AD.AS", "Ahold Delhaize", "Consommation de base", "EUR"),
    "B1527V": ("ULVR.L", "Unilever", "Consommation de base", "GBp"),
    # Services publics
    "714456": ("ENEL.MI", "Enel", "Services publics", "EUR"),
    "B288C9": ("IBE.MC", "Iberdrola", "Services publics", "EUR"),
    "B0C2CQ": ("ENGI.PA", "Engie", "Services publics", "EUR"),
    "494290": ("EOAN.DE", "E.ON", "Services publics", "EUR"),
}

TICKER_DE_SEDOL = {s: v[0] for s, v in CORRESPONDANCE.items()}
COMPOSANTS = {v[0]: (v[1], v[2]) for v in CORRESPONDANCE.values()}   # ticker -> (nom, secteur)
NOMS = {t: v[0] for t, v in COMPOSANTS.items()}
SECTEURS = {t: v[1] for t, v in COMPOSANTS.items()}
DEVISES = {v[0]: v[3] for v in CORRESPONDANCE.values()}
