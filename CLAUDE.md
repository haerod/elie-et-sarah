# Contexte du projet : site du mariage d'Elie & Sarah

## Le besoin

Site de mariage informatif + RSVP, compatible PC et mobile, bilingue FR/EN, public. Thème automne, style aquarelle moderne. Les illustrations seront **achetées** (kit PNG transparent, Etsy ou équivalent), jamais générées par IA. Les textes actuels sont des modèles : les mariés réécriront les leurs. Délai : au plus vite. Hébergement gratuit : GitHub Pages (Orange ne propose plus d'hébergement, Pages Perso fermé le 05.09.2023).

## Les infos fixes

- Mariés : Elie & Sarah. Contact : sarah.elie.famille@gmail.com (publié sur le site, à leur demande).
- Date : samedi 16.10.2027, début à 14h. Brunch facultatif le dimanche 17.10.2027.
- Lieu unique : Domaine de la Grande Canague, Montady (Hérault), https://domainelagrandecanague.fr/
- Environ 100 invités, tous invités à tout. Le brunch est seulement pour ceux qui le veulent.
- Tipis sur place (4 places max par tipi), réservés auprès des mariés via le formulaire RSVP, à la charge des invités : 30 €/personne/nuit. Rien à payer au moment du RSVP : les mariés organisent ensuite la répartition et préviennent les invités. Tentes autorisées si les tipis sont complets.
- Programme volontairement peu détaillé.
- Pas de liste de mariage : RIB affiché sur le site pour la lune de miel, boîte à enveloppes sur place.

## Choix techniques

- Statique, HTML/CSS/JS pur, sans build ni framework.
- `index.html` : toutes les sections, dans l'ordre du menu : accueil + compte à rebours, programme, lieu + boutons d'itinéraire et photos, hébergement, tenue, cadeaux (RIB avec bouton « Copier »), FAQ, RSVP, partage des photos, contact. Balises `og:` pour l'aperçu du lien (WhatsApp, SMS) avec `assets/og-image.jpg` (1200×630), en URL absolue `https://haerod.github.io/elie-et-sarah/` : à corriger si l'URL publique diffère. Balise `robots` en `noindex` : le site n'apparaît pas dans les moteurs de recherche.
- `js/i18n.js` : tous les textes dans `window.TRANSLATIONS.fr` / `.en`. Le HTML les référence avec `data-i18n`, `data-i18n-html`, `data-i18n-placeholder` et `data-i18n-aria`. Une clé manquante lève une erreur (fail fast, voulu).
- `js/main.js` : choix de la langue (localStorage puis langue du navigateur), menu mobile, compte à rebours vers `2027-10-16T14:00:00+02:00`, envoi du RSVP (en cas d'erreur, l'écran va au champ fautif, encadré ; après l'envoi, un encadré de remerciement remplace le formulaire), bouton fixe en bas de l'écran : RSVP, puis à partir du 13.10.2027 « Partage tes photos » vers le dossier Drive (masqué quand la section correspondante est à l'écran), formulaire RSVP masqué à partir du 18.10.2027, IBAN et numéros de téléphone affichés au clic (stockés en base64 dans `data-secret`, contre les robots simples), copie de l'IBAN.
- RSVP : `fetch` POST en `text/plain` (pour éviter le preflight CORS) vers un Web App Google Apps Script (`apps-script/Code.gs`), qui remplit les lignes du Google Sheet des invités (correspondance approchée sur le nom, onglets « À trier » et « Historique »). Un champ honeypot `website` filtre les bots. `RSVP_ENDPOINT` est renseigné dans `main.js`. Détails dans le README et dans DEFINITION_OF_DONE.md.
- `css/style.css` : variables de couleur sur `:root`, mode sombre via `prefers-color-scheme` et `[data-theme]` ; le site est forcé en sombre (`data-theme="dark"` sur `<html>`). Palette alignée sur celle du dress code, chaque couleur de texte à un contraste d'au moins 4,5 : en sombre, fond brun #241a14, titres sauge #8cc0a2 (`--wine`), liens et boutons terracotta #d9774a, étiquettes moutarde #e0ac4f (`--olive`) ; en clair, titres vert sapin #1f5a42, terracotta #a8481f, étiquettes moutarde foncé #7b5a12, moutarde vif #e0a526 réservé au décor. Pied de page vert sapin #1f5a42. Polices Google Fonts : Allura (prénoms), Cormorant Garamond (titres), Nunito Sans (texte). Menu burger sous 820px, avec le choix FR/EN toujours visible dans la barre du haut.
- Illustrations aquarelle achetées dans `assets/` (couronne du hero, brin, citrouilles).

## Conventions

- Réponses à l'utilisateur en français. Code et commentaires en anglais.
- Simple, pas de fallback, pas de sur-ingénierie. Modifications ciblées.
- Dates au format JJ.MM.AAAA dans les textes FR.
- Tester en local avec `python3 -m http.server 8000`, en vérifiant le mobile (~390px) et le desktop, en FR et en EN.

## Fait

- Textes et rubriques, formulaire RSVP et branchement au Google Sheet : terminés (voir DEFINITION_OF_DONE.md, qui fait référence pour l'avancement).
- Kit aquarelle intégré.
- Mise en ligne : GitHub Pages (Deploy from a branch, `main`, `/ (root)`), site public à https://haerod.github.io/elie-et-sarah/. Un `git push` sur `main` le met à jour.

## Reste à faire

1. Contacts des témoins dans la section Contact, à ajouter une fois que les mariés en auront discuté avec eux.
2. FAQ « Comment rentrer après la soirée si je ne dors pas sur place ? » : à ajouter quand les mariés auront réglé la question de leur côté (taxis, navette, covoiturage…).
3. Validation finale des textes par les mariés.
