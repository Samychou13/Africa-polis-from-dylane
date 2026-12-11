# Préparation Lead Consulting : risque bancaire UEMOA

Auteur : Sameve Eunice Milka SOKOU, décembre 2026. Prise de fonction : janvier 2027 (mission de 3 mois).

## Contenu

| Fichier | Objet |
|---|---|
| `ecl_ifrs9.py` | Cas test IFRS 9 complet sur un portefeuille fictif de 2 000 prêts en FCFA |
| `controles_qualite.py` | Checklist de contrôle des données de prêts, réutilisable en mission |
| `ratios_prudentiels_bceao.py` | CET1, Tier 1, solvabilité globale, levier, LCR, NSFR, division des risques, stress simple |
| `sorties/Cas_IFRS9_ECL_portefeuille_fictif.xlsx` | Résultats exportés (synthèses, matrice, PD, contrôles, hypothèses, détail ligne à ligne) |

```bash
pip install pandas numpy scipy openpyxl
python ecl_ifrs9.py
python ratios_prudentiels_bceao.py
```

## Logique du cas IFRS 9

1. **Données** : prêts amortissables (Particuliers, PME, Grandes entreprises), notes internes 1 à 7 à l'octroi et à la date d'arrêté, jours d'impayés, garanties. Des anomalies sont injectées (doublons, encours négatifs, dates incohérentes, valeurs manquantes) pour exercer la checklist.
2. **Staging** : Stage 3 au-delà de 90 jours d'impayés ou en cas de défaut constaté ; Stage 2 au-delà de 30 jours, si la note s'est dégradée de 2 crans depuis l'octroi, si la note actuelle est 7 ou si le prêt est restructuré ; Stage 1 sinon.
3. **PD** : matrice de transition annuelle estimée par la méthode des cohortes sur un historique de 6 ans, défaut absorbant. PD cumulée à t ans = colonne défaut de M^t ; PD marginale = différence des cumulées.
4. **Forward-looking** : chaque PD annuelle conditionnelle est projetée dans trois scénarios (favorable, central, adverse) par la formule de Vasicek, PD(z) = Φ((Φ⁻¹(PD) − √ρ·z) / √(1−ρ)), puis l'ECL est pondérée par la probabilité des scénarios.
5. **LGD** : part de l'encours non couverte par la garantie décotée, multipliée par une LGD non garantie par segment, avec un plancher de 10 %.
6. **EAD** : encours restant en début de chaque année selon l'échéancier à annuités constantes.
7. **ECL** : Stage 1 = PD 12 mois × LGD × EAD ; Stage 2 = Σ PD marginale(t) × LGD × EAD(t) × actualisation au TIE sur la durée restante ; Stage 3 = LGD × encours.

Les contrôles en fin de script vérifient que l'ECL est positive, inférieure à l'encours, que chaque ligne de la matrice somme à 1 et que le taux de couverture croît du Stage 1 au Stage 3.

## Limites connues (à écrire dans toute note méthodologique)

- Markov homogène : la probabilité de migration ne dépend ni de l'ancienneté du prêt ni du cycle passé.
- La sensibilité ρ = 0,12 et les valeurs de z par scénario sont posées, pas estimées. En mission, elles se calibrent sur l'historique des taux de défaut de la banque et sur les projections macro (croissance UEMOA, prix des matières premières).
- La LGD repose sur des décotes forfaitaires ; les délais de réalisation des garanties dans la zone (procédures OHADA) justifient une analyse des récupérations réelles.
- Le seuil de 90 jours et les catégories de créances en souffrance doivent être alignés sur le PCBR et les textes BCEAO sur le classement des créances, qui priment pour les états réglementaires.

## Ratios BCEAO

Les seuils du script (CET1 7,5 %, Tier 1 8,5 %, solvabilité globale 11,5 %, levier 3 %, division des risques 25 %, LCR et NSFR 100 %) sont des niveaux de travail **à confronter au texte officiel** téléchargé sur le site de la BCEAO, en particulier le calendrier transitoire et les pondérations applicables aux titres souverains de l'Union.

## Planning d'ici janvier

| Semaine | Travail | Livrable |
|---|---|---|
| 1 | Lire le dispositif prudentiel BCEAO et le PCBR ; corriger les seuils et pondérations du script ratios | `ratios_prudentiels_bceao.py` aligné sur les textes |
| 2 | Scoring par régression logistique (statsmodels), Monte-Carlo sur les pertes du portefeuille, tableau Excel d'impasses de liquidité avec contrôles | trois scripts ou classeurs |
| 3 | Rédiger une note méthodologique de 2 pages sur le cas IFRS 9 (choix, données manquantes, limites) | note au format cabinet |

## Modèle de note méthodologique

1. Objet et périmètre (portefeuille, date d'arrêté, norme).
2. Données : source, volume, contrôles appliqués, lignes exclues et motif.
3. Définitions : défaut, critères de dégradation significative, segmentation.
4. Paramètres : méthode d'estimation de PD, LGD, EAD ; scénarios et pondérations.
5. Résultats : ECL par stage et segment, sensibilité aux scénarios.
6. Limites et pistes d'amélioration.
