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
