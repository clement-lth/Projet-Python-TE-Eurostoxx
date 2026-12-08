# Optimisation de portefeuille sous contrainte de Tracking Error sur l'Euro Stoxx 50

Projet Python · Université Paris Dauphine

## La question

Un gérant benchmarké sur l'Euro Stoxx 50 veut battre son indice sans trop s'en écarter. Deux façons d'encadrer son risque relatif :

| | Contrainte | Type de problème |
|---|---|---|
| **A. Tracking Error** | `TE(w) = sqrt((w − w_b)'Σ(w − w_b)) ≤ TE_max` | quadratique (SLSQP) |
| **B. Écart de poids** | chaque poids reste à ± δ de son poids officiel dans l’indice | linéaire (HiGHS) |

Dans les deux cas, `w_b` est le vecteur des **poids officiels** de l'Euro Stoxx 50 (fichier STOXX trimestriel, `indice/eurostoxx50_poids_officiels.xlsx`), et le portefeuille est **rééquilibré chaque trimestre**, aux dates de publication de ces poids.

La première tient compte des corrélations et optimise exactement le risque relatif. La seconde est plus simple, plus lisible pour un client, et très utilisée en pratique. **Laquelle donne les meilleurs résultats hors échantillon ?**

## Lancer le projet

```bash
pip install -r requirements.txt
python main.py                      # télécharge les données et affiche le portefeuille du jour
python main.py --methode ecart      # même chose avec la contrainte d'écart de poids
streamlit run app.py                # plateforme interactive dans le navigateur
```

`main.py` est fait pour tourner chaque jour : il rafraîchit les données, repère la dernière date de rééquilibrage (par défaut la dernière séance du trimestre écoulé, date des poids officiels), calcule le portefeuille cible et l'enregistre dans `sorties/portefeuille_<date>_<méthode>.csv`.

**Mettre à jour les poids officiels** : remplacer `indice/eurostoxx50_poids_officiels.xlsx` par le nouveau fichier STOXX (même format). Si un nouveau titre entre dans l'indice, `main.py` s'arrête en indiquant son code SEDOL : il suffit d'ajouter une ligne `SEDOL → ticker Yahoo` dans `src/univers.py`.

Tous les réglages (contrainte, fréquence, frais, levier…) sont dans `config.py`.

## Structure

```
main.py              point d'entrée quotidien (production)
app.py               plateforme interactive Streamlit (voir plus bas)
Plateforme_Colab.ipynb  la plateforme dans Google Colab, sans installation
config.py            tous les paramètres
src/
  univers.py         table SEDOL → ticker Yahoo des 71 titres passés par l'indice, noms, secteurs, devises
  indice.py          lecture du fichier STOXX, dérive des poids entre deux publications
  donnees.py         téléchargement Yahoo Finance, conversion en euros, copie locale
  estimation.py      rendements espérés (historique ou momentum), covariance (empirique ou Ledoit-Wolf)
  optimisation.py    méthodes TE et écart de poids, frontières
  backtest.py        calendrier trimestriel, univers à chaque date, backtest glissant avec frais, indicateurs
  graphiques.py      style des graphiques des notebooks
indice/
  eurostoxx50_poids_officiels.xlsx   poids officiels STOXX, fin 2017 → aujourd'hui
notebooks/           la recherche, à lire dans l'ordre
  01_donnees.ipynb       les données, la composition et les poids officiels de l'indice
  02_optimisation.ipynb  les deux contraintes comparées à une date
  03_backtest.ipynb      les deux stratégies dans le temps
  04_sensibilites.ipynb  fréquence, date, niveau de contrainte, levier, signal
```

Les notebooks, `main.py` et la plateforme importent le code de `src/` et les réglages de `config.py` : la logique n'existe qu'à un seul endroit.

## Méthode

- **Données** : cours de clôture Yahoo Finance de tous les titres passés par l'indice depuis fin 2017 et de l'indice `^STOXX50E`, non ajustés des dividendes pour rester cohérents avec un indice prix. Les titres cotés hors zone euro sur Yahoo (CRH, Flutter, Unibail, Unilever) sont convertis en euros.
- **Poids de l'indice** : poids officiels STOXX à chaque fin de trimestre ; entre deux publications, chaque poids dérive avec le cours du titre. L'indice recalculé ainsi suit `^STOXX50E` à 0,1-0,2 % près par trimestre.
- **Univers** : à chaque date, les 50 titres de l'indice à cette date (plus de biais du survivant). Un titre introduit en bourse depuis moins de 6 mois est écarté et son poids redistribué.
- **Rendements espérés** : moyenne historique rétrécie vers le CAPM (`μ = (1−s)·moyenne + s·β·μ_indice`), ou signal momentum 12-1 mois converti en rendement par la règle de Grinold (`α = IC × volatilité spécifique × score`).
- **Titres sans cotation en euros sur Yahoo** (CRH, Flutter, Unibail, Unilever, Linde avant octobre 2018) : on garde ces titres en prenant une autre cotation de la même société (New York ou Londres), convertie en euros. Ils pesaient jusqu'à 10 % de l'indice : les retirer déformerait la référence. Le coût est un peu de bruit quotidien (décalage horaire, change), sans biais sur un trimestre.
- **Benchmark de la performance réalisée** : l'Euro Stoxx 50 recalculé avec ses poids officiels, la même référence que la TE prévue. La série publiée `^STOXX50E` sert seulement de contrôle.
- **Backtest** : rééquilibrage à chaque fin de trimestre (fin 2017 → aujourd'hui), estimation sur les 504 séances précédentes uniquement, ordres à la clôture, 10 bp de frais sur le montant échangé, dérive des poids entre deux dates.

## Résultats

Backtest de janvier 2018 à décembre 2026 sur les cours réels Yahoo Finance : 36 rééquilibrages trimestriels, univers point-in-time, fenêtre de 504 séances, 10 pb de frais. La référence est l'indice recalculé avec ses poids officiels. Les chiffres viennent des notebooks 03 et 04 ; ils peuvent bouger d'un centième si on relance avec des cours plus récents.

**Méthode A (TE ≤ 2 %) contre méthode B (δ = ± 1 %)**, deux réglages qui donnent une TE prévue moyenne proche de 2 % :

| | A · TE ≤ 2 % | B · δ = 1 % | Indice |
|---|---|---|---|
| Rendement annualisé | 7,69 % | 6,87 % | 6,50 % |
| Rendement actif | +1,21 % | +0,48 % | — |
| TE réalisée | 2,89 % | 3,00 % | — |
| Ratio d'information | 0,42 | 0,16 | — |
| Bêta | 1,02 | 1,02 | 1,00 |
| Perte maximale | −37,7 % | −37,0 % | −38,2 % |
| Rotation par an | 150 % | 81 % | — |
| Frais par an | 0,16 % | 0,09 % | — |

- **Performance.** À risque réalisé comparable, la méthode A obtient environ 2,6 fois plus de rendement actif par unité de risque (+10,4 % de surperformance cumulée contre +3,2 %). Le gain vient surtout de 2020 et 2024 ; 2026 est en retard de 5,7 points sur l'indice.
- **Risque.** Avec un δ fixe, la TE prévue de la méthode B change d'un trimestre à l'autre (de 1,5 % à 3,4 % pour δ = 1 %), alors que celle de la méthode A vaut 2 % à chaque date. Mais la TE réalisée dépasse la prévision : 1,44 fois pour A, 1,30 fois pour B, surtout en 2020. Ledoit-Wolf ne change presque rien (2,82 % au lieu de 2,89 %).
- **Sensibilités (notebook 04).** La méthode A garde un meilleur ratio d'information à tous les niveaux de contrainte (0,42 à 0,52, contre 0,10 à 0,19 pour B). Le rééquilibrage mensuel coûte presque deux fois plus de frais sans améliorer le ratio d'information. Un signal momentum fait baisser les résultats des deux méthodes.
- **Prudence.** Neuf ans de données ne suffisent pas pour un résultat statistiquement significatif.

## Limites

- Les poids officiels sont des photos de fin de trimestre : une révision faite quelques jours avant (troisième vendredi de mars, juin, septembre, décembre) n'est prise en compte qu'à la fin du trimestre.
- Quelques titres sont suivis via une cotation à New York ou Londres (décalage horaire, change).
- Un titre tout juste introduit en bourse est écarté de l'univers et son poids redistribué (Universal Music en septembre 2021).
- Levier financé à taux nul, pas de contrainte de liquidité.
- Yahoo Finance est une source gratuite et imparfaite.

## Utiliser le projet dans Google Colab

**Un notebook :**
1. Sur colab.research.google.com : *Fichier → Importer un notebook*, choisir par exemple `notebooks/03_backtest.ipynb`.
2. Dans l'onglet **Fichiers** (icône dossier à gauche), glisser `projet-te-eurostoxx50.zip` sans le décompresser.
3. *Exécution → Tout exécuter* : la première cellule décompresse le projet toute seule.

**Le portefeuille du jour :** dans un notebook vide, après l'étape 2, exécuter
`!unzip -q projet-te-eurostoxx50.zip` puis `%cd projet-te-eurostoxx50` puis `!python main.py`.

## La plateforme interactive (Streamlit)

`app.py` compare les deux méthodes en direct, avec le même moteur (`src/`, `config.py`) : portefeuilles à une date, frontières, backtest trimestriel, composition de l'indice. La barre latérale règle la TE max, δ, le poids max, le shrinkage, la fenêtre d'estimation, la période et les frais.

**En local :** `pip install -r requirements.txt` puis `streamlit run app.py`. Le site s'ouvre sur http://localhost:8501. Le premier chargement télécharge les cours de 71 titres depuis Yahoo Finance (environ 30 secondes).

**Sans installation, dans Google Colab :** importer `Plateforme_Colab.ipynb` seul (*Fichier → Importer un notebook*), puis *Exécution → Tout exécuter*, et cliquer sur le lien affiché en bas. Ce notebook est autonome : il réécrit lui-même dans Colab une copie identique de `src/`, `config.py` et `app.py`, avec les poids officiels en CSV. Il n'a donc pas besoin du zip.

**En ligne (Streamlit Community Cloud) :** déposer le contenu de ce dossier sur un dépôt GitHub, puis sur https://share.streamlit.io choisir le dépôt et `app.py`.
