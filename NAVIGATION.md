# Navigation EuroJackys

Le menu FR/EN est centralisé dans `navigation.py`. Netlify lance toujours
`python3 build.py` : les menus, pages et liens sont générés au même moment.
Les URLs des articles, le calendrier, les pages historiques et la redirection
`/articles/` ne changent pas.

## Mises à jour sans double saisie

- **Actualités** : utiliser les articles existants dans l’admin. La catégorie
  « Weekly Recap » active le raccourci correspondant dès que le premier récap
  est publié. Préparer le texte FR/EN comme pour un article et ajouter la
  couverture existante ; l’article, le filtre et le sitemap sont mis à jour
  par le même déploiement. Aucun lien Instagram n’est nécessaire pour le lire.
- **Concerts et événements** : garder la collection Calendrier existante ; le
  guide reste à son adresse historique et est modifiable comme un article.
- **Univers Jackson / Jacky Zone** : garder les collections Article, Projets
  et Galerie. Throwback Friday et Jackyroscope ont des points d’entrée sur
  le site, mais leurs publications actuelles restent sur les réseaux.
- **Musique** : première page légère, avec albums choisis, Spotify de
  Jackson Wang et liens vers les articles. Ajouter le profil Spotify de
  la fanbase et Stationhead seulement après validation de leurs adresses.
  Le NFC pourra pointer vers une chanson sans dépendre d’un réseau social.
- **Communauté** : réutiliser les projets, la carte et les liens publics.
  Ne publier aucun lien d’invitation de groupe sans accord.
  
À prévoir séparément : modèle visuel pour lire les slides des recaps sur le
site, autres formats natifs, éventuelles mises à jour planifiées. Aucun
nouveau service, flux automatique ou compte n'est activé ici. Les brouillons
et la validation avant mise en ligne restent le fonctionnement prévu.

## Contrôles avant publication

GitHub relance les tests sans publier le site sur chaque demande de fusion
vers `main`. Pour reproduire les contrôles depuis un clone du dépôt :

```sh
python3 -m pip install 'PyYAML==6.0.3' 'playwright==1.62.0'
python3 -m playwright install chromium
python3 build.py
python3 tests/navigation_smoke.py
python3 tests/site_audit.py
python3 tests/publication_smoke.py
python3 tests/navigation_browser.py
```

Pour contrôler aussi un aperçu Netlify déjà construit et les sites tiers :

```sh
python3 tests/site_audit.py --preview https://URL-DE-L-APERCU --external
python3 tests/navigation_browser.py https://URL-DE-L-APERCU
```

Le test externe distingue les 404/410 confirmées des sites qui exigent une
connexion, limitent les robots ou sont temporairement indisponibles. La
simulation de publication n’écrit que dans un dossier temporaire. L’admin
en ligne pointe toujours sur `main`, même depuis un aperçu : ne pas y
enregistrer de contenu de test. Les formulaires ne sont pas soumis par les
tests. Un échec de construction ne doit pas servir des pages anciennes ou
partiellement générées à la place de la nouvelle version.

### Ajouter une édition du JACKSONLAND RECAP.

Dans **Articles / Récaps**, créer un article de catégorie **Weekly Recap**.
Saisir la date du lundi qui clôt la période (le site calcule le lundi
précédent), les titres et résumés FR/EN, puis insérer les images à partir de la
bibliothèque de l’admin. Utiliser un **Titre 2** par actualité, et placer chaque
image sur sa propre ligne dans le corps du texte. Un même fichier image peut
être repris dans les deux langues avec un texte alternatif adapté. La
couverture sert à la carte de l’accueil et aux archives, sans se répéter
au-dessus du texte.

Dans le texte FR et EN, ajouter sous chaque actualité un lien avec le bouton
**Lien** de l’éditeur. Donner au lien un intitulé descriptif, par exemple
« Communiqué de l’organisateur » ou « Statement from the organiser ».
Privilégier l’adresse directe de la publication d’origine, ou signaler
clairement qu’elle est reproduite par un média. Sans source vérifiable,
laisser l’actualité sans lien. Aucune ligne ni aucun champ n’est obligatoire.

Une fois l’édition validée et publiée, le site met automatiquement à jour la
carte du dernier récap en accueil, les archives FR/EN (du plus récent au
plus ancien), le menu et le sitemap. Aucun changement de code ni lien Canva
ou Instagram n’est nécessaire. Ne pas enregistrer un essai sur l’admin de
l’aperçu : comme l’admin du site public, il écrit sur `main`.

## Musique
- Les URL existantes `/fr/musique/` et `/en/music/` ne changent pas. Le catalogue est partagé par les deux langues, généré au build à partir de `content/music/`, éditable dans **Discographie**. Les catégories et boutons sont traduits; le titre officiel, les crédits et la date restent communs.
- Utiliser des visuels issus d'une source officielle et garder les crédits et liens d'écoute. Ne pas télécharger ni republier les fichiers audio/vidéo. La sélection et les vidéos se trouvent dans `music.py`; les lecteurs tiers ne démarrent qu'au clic et les liens directs restent affichés.
- Dans **Liens EuroJackys**, saisir le lien du profil Spotify et celui de la station Stationhead. Dans **Playlists Spotify**, ajouter une fiche par playlist publique avec son nom, son URL de partage et, au besoin, son ordre. Chaque fiche alimente les deux langues. Laisser vide si le lien n'est pas confirmé. Le lecteur Spotify lit la playlist sélectionnée sans nouvelle saisie de morceaux sur le site. La station s'ouvre sur Stationhead, sans détecteur de direct ni lecteur tiers non officiel.
- NFC : conserver `/go/100-ways` sur l'autocollant. Modifier uniquement la destination de la redirection 302 dans `netlify.toml` (et son test) si nécessaire. Vérifier le clip et le scan sur un aperçu Netlify avant impression; la simulation locale ne vérifie ni Netlify ni un autocollant physique.
- Vérifications : `python3 build.py`, `python3 tests/music_smoke.py` et la suite de navigation/publication.
### Jackyroscope à partir de Magic Jackyroscope

Une fois les textes bilingues et le fichier approuvés, déposer le JSON
**inchangé** dans `content/jackyroscope/` sur la branche de préparation.
Nom conseillé : date de début ISO (`2026-12-09.json`). Magic Jackyroscope
reçoit le même fichier qu’avant, sans modification de l’application.

Le site lit `debut`, `fin`, `intro.fr/en`, les 12 entrées
`signs[].sign/fr/en` et `outro.text`. Le générateur ne reprend pas le
champ historique `signes` ni les anciennes rubriques (verdict cosmique et
signe de la semaine), même dans les archives. Le site conserve seulement
la signature à partir du marqueur `✨ JACKYROSCOPE`. Toute édition
invalide ou de date de début dupliquée fait échouer le build sans remplacer
le dernier site déployé. La Jacky Zone et la carte Projets affichent l’édition
la plus récente par date de début ; toutes les éditions ont leur propre
adresse FR/EN et sont classées dans les archives. Ne fusionner que les
éditions autorisées : déposer un JSON ou l’importer dans Magic ne publie
rien à lui seul. Ne pas stocker de brouillon dans `main`.
