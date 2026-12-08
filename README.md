# Site du mariage

Site statique (HTML, CSS, JS, sans build), bilingue FR/EN. Les réponses RSVP arrivent dans un Google Sheet.

## Structure

```
index.html          structure des pages
css/style.css       styles (couleurs en variables en haut du fichier)
js/i18n.js          TOUS les textes, en français et en anglais
js/main.js          langue, menu mobile, compte à rebours, envoi du RSVP
apps-script/Code.gs script à coller dans Google Sheets
assets/             illustrations (à venir)
```

Pour modifier un texte : `js/i18n.js`, même clé dans `fr` et `en`. Une clé manquante lève une erreur dans la console.

## Tester en local

```bash
python3 -m http.server 8000
```

Puis ouvrir http://localhost:8000.

## Tester le formulaire RSVP

Tests automatiques dans `tests/` : le formulaire dans un vrai navigateur (validation, questions affichées ou masquées, données envoyées, remerciement, erreurs, anglais, mobile) et `apps-script/Code.gs` sur un faux Google Sheet (correspondance des noms, « À trier », « Valider », « Historique »). Rien n'est envoyé à Google.

Installation (une fois) :

```bash
python -m pip install -r tests/requirements.txt
python -m playwright install chromium-headless-shell
```

Lancer :

```bash
python -m pytest tests
```

Avec `--live`, deux requêtes de plus vérifient que le script déployé répond. Elles sont refusées ou ignorées par le script : rien n'est écrit dans le Sheet.

## Brancher le RSVP (Google Sheets)

Les réponses remplissent les lignes de l'onglet « Liste des invités » du Google Sheet « Planification du mariage ». Le script retrouve chaque personne par son nom (sans tenir compte des accents, des majuscules, de l'ordre prénom/nom ni des petites fautes). S'il n'est pas sûr, la personne va dans l'onglet « À trier ». Toutes les réponses brutes sont gardées dans « Historique ».

1. Ouvrir le Sheet, menu **Extensions > Apps Script**.
2. Remplacer tout le contenu de `Code.gs` par `apps-script/Code.gs`, enregistrer.
3. Choisir la fonction `setup` dans la liste en haut, cliquer **Exécuter**, puis autoriser l'accès (compte Google > Paramètres avancés > Accéder au projet). `setup` ajoute les colonnes du bloc « RSVP » après « Remarques », les onglets « Historique » et « À trier », et le déclencheur qui gère la case « Valider ». On peut la relancer sans risque.
4. **Déployer > Nouveau déploiement**, type **Application Web** :
   - Exécuter en tant que : **Moi**
   - Qui a accès : **Tout le monde**
5. Copier l'URL qui finit par `/exec` et la coller dans `js/main.js` : `const RSVP_ENDPOINT = "https://script.google.com/macros/s/.../exec";`

Après une modification de `Code.gs`, il faut **Déployer > Gérer les déploiements > Modifier (crayon) > Version : Nouvelle version > Déployer**, sinon l'ancienne version reste en ligne. L'URL ne change pas.

Ce que le script écrit sur la ligne d'un invité : K « Réponse » = Présent / Absent / Peut-être, O « Régime spécial », et les colonnes du bloc « RSVP ». Il ne touche à aucune autre colonne. Une nouvelle réponse remplace la précédente.

### Onglet « À trier »

Une ligne par personne que le script n'a pas su rattacher (nom ambigu, faute trop importante, accompagnant absent de la liste). Choisir l'invité dans la colonne « Invité » (les noms les plus proches sont en haut de la liste), puis cocher « Valider » : la ligne de l'invité est remplie et la colonne « Statut » le confirme. Fonctionne aussi depuis l'application Google Sheets sur téléphone.

## Mettre en ligne (GitHub Pages)

1. Créer un dépôt sur GitHub et pousser ce dossier.
2. **Settings > Pages > Source : Deploy from a branch**, branche `main`, dossier `/ (root)`.
3. Le site est en ligne quelques minutes plus tard sur `https://<utilisateur>.github.io/<depot>/`.

## À compléter

- Numéros des témoins (section Contact de `index.html`)
- Date limite RSVP (`rsvp.intro` et `faq.a4` dans `js/i18n.js`)
- Liste de mariage
- Illustrations : remplacer les feuilles SVG provisoires par les images retenues
- Infos d'accès à vérifier (adresse exacte, gare, aéroport)
