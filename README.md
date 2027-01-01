# cstracker

Tracker de stats CS2 personnel : connexion Steam, bot qui récupère les dernières
parties, analyse des démos, stats séparées **CT** et **T** avec un total.

## Installation

Il faut Python 3.10+ et Node.js 18+.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
(cd bot && npm install --omit=dev)
cp .env.example .env      # puis remplir STEAM_ID, STEAM_API_KEY, BASE_URL
```

Lancement, depuis la racine du dépôt (sans `--preload`) :

```sh
.venv/bin/gunicorn -w 2 -b 127.0.0.1:8000 app:app
```

Le bot tourne tout seul avec l'application (toutes les 30 minutes). Rien d'autre
à planifier.

## Réglages à faire une fois

1. **`.env`** : ton SteamID64, une [clé API Web](https://steamcommunity.com/dev/apikey)
   et l'adresse publique de l'app (`BASE_URL`, sans `/` final).
2. **Compte Steam du bot** : un second compte, gratuit. Ne pas utiliser le compte
   avec lequel tu joues. Puis `cd bot && npm run login` (mot de passe et code
   Steam Guard demandés une fois ; seul un jeton est gardé dans `data/`).
3. **Dans l'app, page Réglages** : le code d'authentification de l'historique et
   le code de partage de ta dernière partie
   ([page Steam](https://help.steampowered.com/fr/wizard/HelpWithGameIssue/?appid=730&issueid=128)).

## Comment ça marche

1. L'API Steam donne les codes de partage plus récents que le dernier connu.
2. Le bot (`bot/resolve.js`) demande le lien de la démo au coordinateur de jeu CS2.
3. La démo est téléchargée, analysée avec `demoparser2`, puis supprimée
   (`KEEP_DEMOS=true` pour la garder).
4. Les stats sont gardées dans `data/tracker.db`.

## Limites

- La récupération automatique couvre le matchmaking Valve (Premier, Compétitif).
  Pour FACEIT ou une autre source, envoyer la démo depuis la page Réglages.
- Valve supprime les démos après environ 30 jours : les parties plus anciennes
  ne peuvent pas être récupérées.
- Le rating affiché est le HLTV Rating 1.0 (formule publique), pas celui de
  Leetify ni le HLTV 2.x.

## Sauvegarde

```sh
sqlite3 data/tracker.db ".backup tracker-$(date +%F).db"
```

## Tests

```sh
.venv/bin/pip install pytest
.venv/bin/python -m pytest -q
```
