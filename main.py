"""Point d'entrée du projet, à lancer chaque jour.

    python main.py                     # réglages de config.py
    python main.py --methode ecart     # contrainte d'écart de poids au lieu de la TE
    python main.py --sans-maj          # ne pas retélécharger les données

Étapes :
  1. rafraîchit les données (Yahoo Finance) ;
  2. repère la dernière date de rééquilibrage (par défaut la dernière fin de trimestre,
     date des poids officiels de l'indice) ;
  3. calcule le portefeuille cible avec les données disponibles à cette date, autour des
     poids officiels de l'Euro Stoxx 50 ;
  4. affiche la composition et l'enregistre dans sorties/portefeuille_<date>.csv.
"""
import argparse
import os

import pandas as pd

import config
from src.backtest import dates_reequilibrage, portefeuille_a_date, univers_a_date
from src.donnees import charger_donnees
from src.optimisation import statistiques
from src.univers import NOMS, SECTEURS


def lire_arguments():
    a = argparse.ArgumentParser(description="Portefeuille Euro Stoxx 50 sous contrainte")
    a.add_argument("--methode", choices=["te", "ecart"], default=config.METHODE)
    a.add_argument("--te-max", type=float, default=config.TE_MAX)
    a.add_argument("--ecart-max", type=float, default=config.ECART_MAX)
    a.add_argument("--investissement", type=float, default=config.INVESTISSEMENT)
    a.add_argument("--frequence", default=config.FREQUENCE)
    a.add_argument("--sans-maj", action="store_true", help="utiliser la copie locale des données")
    return a.parse_args()


def main():
    args = lire_arguments()
    donnees = charger_donnees(config.DATE_DEBUT, dossier=config.DOSSIER_DONNEES, maj=not args.sans_maj,
                              fichier_poids=config.FICHIER_POIDS)
    if donnees.source == "simulation":
        print("!!! Résultats calculés sur données SIMULÉES : ne pas les utiliser !!!")

    derniere_seance = donnees.prix.index[-1]
    dates = dates_reequilibrage(donnees.prix.index, args.frequence, config.DECALAGE)
    date = dates[-1]
    publication = donnees.dates_publication[donnees.dates_publication <= date][-1]
    print(f"Poids de l'indice : publication officielle du {publication:%d/%m/%Y}"
          + ("" if publication == date else f", dérivée jusqu'au {date:%d/%m/%Y}") + ".")
    if date == derniere_seance:
        print(f"\nAujourd'hui ({date:%d/%m/%Y}) est un jour de rééquilibrage : nouvelles cibles ci-dessous.")
    else:
        print(f"\nPas de rééquilibrage à la séance du {derniere_seance:%d/%m/%Y}. "
              f"Portefeuille cible en vigueur depuis le {date:%d/%m/%Y} :")
        if args.frequence == "T":
            prochain = (derniere_seance.to_period("Q").end_time.normalize())
            print(f"Prochain rééquilibrage : dernière séance du trimestre (au plus tard le {prochain:%d/%m/%Y}).")

    _, _, exclus = univers_a_date(donnees, date)
    if exclus:
        print("Titres de l'indice écartés faute d'historique (poids redistribué) : " + ", ".join(exclus))
    w, w_b, p, ok = portefeuille_a_date(donnees, date, methode=args.methode, te_max=args.te_max,
                                        ecart_max=args.ecart_max, investissement=args.investissement)
    if not ok:
        print("Attention : l'optimiseur n'a pas trouvé de solution, portefeuille de repli utilisé.")

    compo = pd.DataFrame({
        "ticker": p.titres,
        "nom": [NOMS[t] for t in p.titres],
        "secteur": [SECTEURS[t] for t in p.titres],
        "poids": w,
        "poids_indice_officiel": w_b,
        "ecart": w - w_b,
    }).sort_values("poids", ascending=False)

    s = statistiques(w, p)
    contrainte = f"TE <= {args.te_max:.1%}" if args.methode == "te" else f"écart <= ±{args.ecart_max:.1%}"
    print(f"Méthode : {args.methode} ({contrainte}), investissement {args.investissement:.0%}")
    print(f"Ex ante : rendement actif {s['rdt_actif']:+.2%}, TE {s['te']:.2%}, "
          f"bêta {s['beta']:.2f}, {s['n_titres']} titres\n")
    a_afficher = compo[(compo["poids"] > 1e-4) | (compo["poids_indice_officiel"] > 1e-4)].copy()
    for col in ["poids", "poids_indice_officiel", "ecart"]:
        a_afficher[col] = a_afficher[col].map(lambda x: f"{x:+.2%}" if col == "ecart" else f"{x:.2%}")
    print(a_afficher.to_string(index=False))

    os.makedirs(config.DOSSIER_SORTIES, exist_ok=True)
    fichier = os.path.join(config.DOSSIER_SORTIES, f"portefeuille_{date:%Y-%m-%d}_{args.methode}.csv")
    compo.to_csv(fichier, index=False)
    print(f"\nComposition enregistrée dans {fichier}")


if __name__ == "__main__":
    main()
