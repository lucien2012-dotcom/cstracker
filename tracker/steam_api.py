"""Suite des codes de partage via l'API web Steam (ICSGOPlayers_730)."""
import re
import time

import requests

URL = "https://api.steampowered.com/ICSGOPlayers_730/GetNextMatchSharingCode/v1"
SHARE_CODE_RE = re.compile(r"^CSGO(-[A-Za-z0-9]{5}){5}$")
AUTH_CODE_RE = re.compile(r"^[A-Z0-9]{4}-[A-Z0-9]{5}-[A-Z0-9]{4}$")
ERRORS = {
    403: "Steam refuse l'accès : vérifie la clé API, le SteamID et le code d'authentification.",
    412: "Code de partage de départ refusé : il doit venir d'une de tes parties.",
    429: "Steam limite les requêtes, nouvel essai à la prochaine synchro.",
    503: "Steam limite les requêtes ou est indisponible, nouvel essai à la prochaine synchro.",
}


class SteamError(Exception):
    pass


def next_share_codes(api_key, steam_id, auth_code, known_code, limit=50, pause=1.0, get=requests.get):
    """Renvoie les codes plus récents que known_code, du plus ancien au plus récent."""
    code = known_code
    for _ in range(limit):
        params = {"key": api_key, "steamid": steam_id, "steamidkey": auth_code, "knowncode": code}
        try:
            response = get(URL, params=params, timeout=20)
        except requests.RequestException as exc:
            # Le texte de l'exception contient l'URL, donc la clé API : on ne le reprend pas.
            raise SteamError(f"Steam injoignable ({type(exc).__name__}).") from None
        if response.status_code == 202:
            return
        if response.status_code != 200:
            status = response.status_code
            raise SteamError(ERRORS.get(status, f"Erreur Steam HTTP {status}."))
        code = (response.json().get("result") or {}).get("nextcode")
        if not code or code == "n/a":
            return
        if not SHARE_CODE_RE.match(code):
            raise SteamError("Réponse Steam inattendue.")
        yield code
        time.sleep(pause)
