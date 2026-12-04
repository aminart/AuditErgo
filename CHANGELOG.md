# Historique des versions d'AuditErgo

Format : chaque version liste ses changements par type (Ajouté, Modifié, Corrigé). Les numéros suivent
le [versionnage sémantique](https://semver.org/lang/fr/) : voir README, « Versions ».

## [Non publié]

## [1.6.0] — 2026-12-04

### Ajouté

- **Annexe du rapport : justification des critères et recommandations UX.** Pour chaque problème, l'annexe
  donne le critère retenu (code et libellé), sa justification (colonne « Justification du critère » de l'audit,
  ou celle proposée par l'IA en relecture) et la recommandation formulée avec son type. Affichée dans
  l'application, l'export HTML et le rapport Word ; absente si l'audit n'a ni justification ni recommandation.

## [1.5.0] — 2026-12-03

### Ajouté

- **Rapport entièrement modifiable** : en plus des textes, les titres et intertitres, les informations de la page
  de titre, l'impact et l'effort des chantiers, leurs thématiques traitées et leurs pistes, l'horizon des suites ;
  chantiers, quick wins et suites s'ajoutent, se suppriment et se réordonnent. Le rapport Word suit.
- **Mettre à jour le rapport** avec l'audit actuel au lieu de le régénérer : les textes du designer sont repris,
  les nouveaux constats rattachés aux thématiques, et chaque passage réécrit par l'IA devient une proposition à
  accepter ou refuser (refusée, l'ancienne version revient et n'est plus modifiée ; une partie supprimée n'est pas
  reproposée).
- **Mettre à jour un ancien rapport** exporté en HTML ou en Word : les exports embarquent le contenu du rapport
  (exports faits à partir de cette version seulement). L'export Word n'a été vérifié que dans LibreOffice.
- **Versions précédentes du rapport** : chaque version remplacée (régénération, mise à jour, restauration) est
  gardée, consultable en lecture seule et restaurable (30 dernières par audit).
- Relecture : **« Garder ma saisie »** écarte un avis de l'IA qui diffère de la saisie ; « Reconsidérer » le
  rétablit.

### Modifié

- Relecture : les décisions sur les propositions de l'IA sont gardées d'une analyse à l'autre (et d'une version
  du fichier à l'autre). Une proposition refusée n'est plus reproposée : l'IA est informée du refus et cherche une
  autre option. Validations, corrections et avis adoptés sont conservés.
- **Export HTML identique au rapport affiché** : même thème (clair ou sombre), sommaire qui suit la lecture,
  impression en clair ; il ne reprend plus les champs de saisie quand on exporte en mode édition.
- `studiodock_ia` n'est plus copié dans l'app : il vient du paquet partagé `studiodock-contrat` (Studio Dock),
  ce qui apporte `transcription()` et `intervenants()`. Workflow « Mises à jour de la suite » : chaque jour, PR
  automatique si Night Navy ou ce contrat ont une nouvelle version (tests passés, sans changement de version).
- Publication automatique : fusionner sur `main` une PR qui change de version (`scripts/bump_version.py`) crée le
  tag, la release (notes tirées du CHANGELOG) et y joint les fichiers de l'app. Les autres PR ne publient rien.

### Corrigé

- Rapport en mode édition : la liste du niveau de maturité ne prend plus toute la largeur.

### Retiré

- `scripts/release.sh` (release depuis le poste) : la release se publie toute seule à la fusion, comme pour les
  autres apps de la suite.

## [1.4.1] — 2026-11-21

### Modifié

- Design system Night Navy 1.2.1 : les cases à cocher (Historique, Suggestion, Relecture) prennent le style
  commun aux apps de la suite — contour gris foncé, coché en bleu marine, focus visible, clair et sombre. La case
  « remplir » de la relecture par l'IA reste violette, la couleur de l'IA.

## [1.4.0] — 2026-11-19

### Ajouté

- **Nouvelle version du fichier** : un audit corrigé dans Excel se recharge dans le même audit, au lieu d'être
  déposé comme un nouveau document. L'analyse par l'IA se relance seule, et seuls les constats modifiés repartent
  vers le modèle, y compris quand on recharge le fichier complété téléchargé depuis l'application.
- **Prendre l'avis de l'IA** en un clic quand elle propose un autre critère, une autre recommandation ou une autre
  gravité que le designer ; « Revenir à votre saisie » rétablit la valeur d'origine.
- Relecture : filtre « Bloquants », tri par urgence, bandeau d'état et chiffres clés cliquables.
- Temps restant estimé pendant l'analyse par l'IA ; titre de l'onglet et notification quand elle se termine.
- Lien vers le template vierge sur l'écran de dépôt.
- Rapport : sommaire qui reste visible pendant la lecture, avec la partie en cours.
- Tests de l'interface sur l'écran Relecture (décisions affichées sans attente, suivi de l'analyse repris),
  lancés par la CI avec ceux du serveur.

### Modifié

- Les décisions (Valider, Modifier, Refuser) s'affichent tout de suite, sans bloquer les autres boutons.
- La gravité s'affiche partout sous la forme « 3 · Élevée ».
- Le nombre de critères à revoir et de recommandations à améliorer ne compte plus les avis déjà adoptés.

### Corrigé

- Les liens du sommaire du rapport ne renvoient plus vers l'écran Relecture.
- Recharger la page pendant une analyse par l'IA ne bloque plus l'application jusqu'à la fin de l'analyse : l'audit
  s'ouvre tout de suite.
- Changer d'écran pendant l'analyse par l'IA ou la rédaction du rapport ne fait plus perdre la progression : elle
  réapparaît au retour, même après un rechargement. Une seule tâche à la fois par audit : relancer l'analyse rejoint
  celle en cours, et les décisions ou le rapport attendent sa fin.
- Le dépôt d'un audit ne bloque plus le reste de l'application pendant sa lecture.
- Modifier ou refuser une gravité proposée met tout de suite à jour le niveau affiché (« 3 · Élevée »), au lieu
  de montrer l'ancien jusqu'à la réponse du serveur.

### Sécurité

- Les requêtes qui modifient quelque chose (dépôt, réglages, certificat, suppression…) sont refusées si elles
  viennent d'une autre page web que l'application.

## [1.3.0] — 2026-11-17

### Ajouté

- Modèles d'IA de Studio Dock : quand Studio Dock fournit la connexion (Réglages › Modèles d'IA, commune à toutes
  les apps de la suite, y compris un modèle local d'Ollama), AuditErgo l'utilise avec le modèle choisi pour lui.
  L'écran Réglages l'affiche en lecture seule ; les paramètres propres à AuditErgo sont gardés et reprennent la
  main si Studio Dock lui laisse sa configuration propre. Un fichier .env reste prioritaire.
- Choix du modèle parmi ceux de Studio Dock : champ « Modèle d'IA » au lancement de la relecture par l'IA, de la
  suggestion et du rapport de synthèse, valable pour la session ; modèle par défaut dans Réglages.

## [1.2.0] — 2026-11-08

### Ajouté

- Nouvelle icône AuditErgo, commune avec Studio Dock : icône de l'exe, logo de l'en-tête et icône de l'onglet (dossier `icone/`).
- Chaque release contient aussi un zip `AuditErgo-X.Y.Z-windows.zip` (exe, journal, `.env.exemple`), qui passe les
  filtres bloquant le téléchargement d'un `.exe`.
- `scripts/release.sh` : publier une release depuis un PC Windows (tests, exe, tag, release GitHub avec l'exe et le
  zip), sans consommer de minutes GitHub Actions. Voir README, « Release locale ».

### Modifié

- En-tête commun à la suite (design system Night Navy 1.1.0) : la barre latérale devient une barre d'onglets en
  haut ; badge « LLM connecté », langue, thème et réglages (roue crantée) à droite. Le contenu prend toute la largeur.
- Titres de page au format commun (32 px, alignés à gauche).

## [1.1.0] — 2026-11-05

### Modifié

- Nouveau nom : **AuditErgo** (titre de l'interface, fenêtre, `/health`, propriétés de l'exe).

### Ajouté

- Exécutable Windows `AuditErgo.exe`, sans Python à installer : fabriqué par GitHub à chaque push et joint à
  chaque release. Depuis l'exe, l'historique et le cache sont dans `%APPDATA%\AuditErgo`, le `.env`
  facultatif à côté de l'exe.
- Versionnement : fichier `VERSION` unique, ce journal, `scripts/bump_version.py`.
- Écran Réglages : connexion au modèle comme dans SpecGen (URL, clé chiffrée, certificat `.crt` importé,
  modèle, délai, test avec diagnostic). Le `.env` reste prioritaire champ par champ.

### Modifié

- `start.bat` n'ouvre plus le Bloc-notes au premier lancement : la connexion se règle dans l'application.

## [1.0.0] — version de référence

État de l'application avant le versionnement : relecture et complétion d'audits heuristiques, suggestion
de critère, rapport de synthèse Word, historique et comparaison, interface FR / EN en clair et sombre
(design system Night Navy), contrat du portail (port 8501, `/health`).
