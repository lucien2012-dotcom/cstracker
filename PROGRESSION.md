# Progression

## Le projet
- Tracker de stats CS2 pour un seul utilisateur (Lucien), lié depuis son hub.
- Connexion Steam, bot de récupération des démos, stats CT / T / total sauvegardées.

## Fichiers clés
- `app.py` : point d'entrée (gunicorn `app:app`).
- `tracker/web.py` : routes Flask, connexion, planificateur.
- `tracker/sync.py` : le bot (codes, démos, analyse).
- `tracker/parser.py` : lecture demoparser2.
- `tracker/stats.py` : calcul des stats.
- `bot/resolve.js`, `bot/login.js` : compte Steam du bot.
- `static/app.js`, `static/format.js` : interface.
- `design/tokens.css` : couleurs et formes.

## Où on en est
Dernière mise à jour : 2027-01-01
- Première version complète, 22 tests passent, interface vérifiée dans un navigateur.
- Non testé en vrai : analyse d'une démo CS2 réelle, API Steam, connexion Steam, bot connecté à Steam.

## Prochaines étapes
- [ ] Installer sur la VM, remplir `.env`, `npm run login`.
- [ ] Vérifier une première vraie démo et comparer avec le tableau des scores du jeu.

## Historique récent
- 2027-01-01 : création de l'application (web, bot, analyse, tests).

## Historique ancien

## Décisions importantes
- Flask + SQLite, pages en modules ES sans build : conventions de Lucien.
- Bot en Node (`steam-user`, `globaloffensive`) : le plus fiable pour parler au coordinateur de jeu.
- Second compte Steam pour le bot : se connecter avec le compte principal gênerait le jeu.
- Synchro dans un processus séparé lancé par l'app : rien à planifier sur la VM.
- Démos supprimées après analyse (place disque) ; `KEEP_DEMOS=true` pour les garder.
- Rating HLTV 1.0 : formule publique.

## Problèmes connus
- Les stats d'une partie ne sont pas recalculables si la démo n'est pas gardée.
- FACEIT : envoi manuel uniquement.

## Comment lancer / tester
- Voir `README.md`.
- Tests : `python -m pytest -q`.
