# ParionsSafe

Probabilités des matchs de Ligue 1, Premier League, Liga, Serie A et Bundesliga, recalculées toutes les heures en journée. Coupe de France comprise (flux public non officiel d’ESPN). Aucune IA, aucun jeton, aucun serveur à payer.

## Installation

1. Crée un dépôt **public** sur GitHub et déposes-y tous ces fichiers, dossier `.github` compris.
2. **Settings > Pages > Source : GitHub Actions**.
3. **Actions > Mise à jour des pronos > Run workflow**. L'adresse de la page s'affiche à la fin.

La page est publique. Les cotes que tu y saisis restent dans ton navigateur.
GitHub suspend les mises à jour programmées après 60 jours sans activité dans un dépôt public : un clic dans l'onglet Actions les relance.

## Comment l'estimation est faite

1. **Avec des cotes** (les tiennes, sinon la moyenne du marché) : la marge est retirée, puis les buts attendus sont calés dessus pour en tirer les paris sur les buts et les scores.
2. **Sans cotes** : modèle seul (buts, tirs cadrés, tirs, avantage du terrain, Elo, deux divisions par pays), corrigé par les absents que tu saisis.

La synthèse de chaque match répartit la probabilité entre les facteurs du modèle (valeurs de Shapley), puis montre la correction apportée par les cotes.

## Tests : 8 906 matchs, saisons 2021-22 à 2025-26

Chaque saison est prédite avec des réglages appris sur les saisons d'avant.

| | Favori gagnant | Erreur (log, plus bas = mieux) |
|---|---|---|
| Cotes du marché, marge retirée | 53,7 % | 0,970 |
| Modèle + absents | 53,0 % | 0,981 |
| Modèle seul | 52,8 % | 0,983 |

- Absents : gain réel sans cotes, aucun gain mesurable une fois les cotes connues.
- Enjeu au classement, corners, jours de repos : aucun gain mesurable, écartés.
- Valeur des effectifs : gain presque nul avec des valeurs anciennes, écartée.
- Plus de 2,5 buts : erreur de 0,677 (modèle) à 0,673 (cotes 1N2), puis 0,671 (avec la cote +2,5).
- Miser contre les cotes quand le modèle les juge trop généreuses (écart de plus de 5 %) : -13 %. Toujours miser sur le favori : -2 %.

Tests faits avec des cotes de marché, pas celles de Parions Sport.

Données : football-data.co.uk. Historique des blessures utilisé pour les tests : salimt/football-datasets.
