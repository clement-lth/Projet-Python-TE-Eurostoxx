"""Paramètres du projet, regroupés en un seul endroit.

Modifier une valeur ici change le comportement de main.py, des notebooks et de l'application.
"""

# --- Données -----------------------------------------------------------------------
DATE_DEBUT = "2015-10-01"          # début des cours téléchargés (2 ans avant les 1ers poids officiels)
DOSSIER_DONNEES = "data"           # copie locale des cours téléchargés
DOSSIER_SORTIES = "sorties"        # compositions de portefeuille produites par main.py
FICHIER_POIDS = "indice/eurostoxx50_poids_officiels.xlsx"   # poids officiels STOXX (trimestriels)

# --- Estimation --------------------------------------------------------------------
FENETRE_ESTIMATION = 504           # nombre de séances utilisées à chaque rééquilibrage (≈ 2 ans)
HISTORIQUE_MIN = 126               # séances minimum pour garder un titre de l'indice (≈ 6 mois)
COVARIANCE = "echantillon"         # "echantillon" ou "ledoit_wolf" (cf. notebook 03 : LW surestime la TE)
RENDEMENTS_ESPERES = "historique"  # "historique" ou "momentum"
SHRINKAGE_MU = 0.5                 # pour "historique" : 0 = moyenne pure, 1 = CAPM pur
IC_MOMENTUM = 0.05                 # pour "momentum" : corrélation supposée signal / rendement futur

# --- Contrainte du gérant ----------------------------------------------------------
METHODE = "te"                     # "te" (Tracking Error) ou "ecart" (écart aux poids officiels)
TE_MAX = 0.02                      # méthode "te" : Tracking Error annualisée maximale
ECART_MAX = 0.02                   # méthode "ecart" : |w_i - w_indice,i| <= ECART_MAX pour chaque titre
POIDS_MAX = 0.15                   # poids maximum d'un titre (méthode "te")
INVESTISSEMENT = 1.0               # somme des poids : 1 = 100 % investi, 1.2 = levier de 20 %

# --- Rééquilibrage -----------------------------------------------------------------
FREQUENCE = "T"                    # "T" trimestriel aux dates des poids officiels ; "M" mensuel, "W"…
DECALAGE = 0                       # "T" : séances après la fin du trimestre (0 = date officielle)
FRAIS_BP = 10                      # frais de transaction, en points de base du montant échangé

ANNUALISATION = 252
