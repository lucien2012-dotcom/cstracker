"""Connexion « Se connecter avec Steam » (OpenID 2.0), réservée à STEAM_ID."""
import re
from urllib.parse import urlencode

import requests

OPENID_URL = "https://steamcommunity.com/openid/login"
NS = "http://specs.openid.net/auth/2.0"
IDENTIFIER_SELECT = "http://specs.openid.net/auth/2.0/identifier_select"
CLAIMED_RE = re.compile(r"^https://steamcommunity\.com/openid/id/(\d{17})$")
MUST_BE_SIGNED = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce"}


def login_url(return_to, realm):
    return OPENID_URL + "?" + urlencode({
        "openid.ns": NS,
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to,
        "openid.realm": realm,
        "openid.identity": IDENTIFIER_SELECT,
        "openid.claimed_id": IDENTIFIER_SELECT,
    })


def verify(args, return_to, post=requests.post):
    """Renvoie le SteamID64 confirmé par Steam, ou None."""
    claimed = args.get("openid.claimed_id", "")
    match = CLAIMED_RE.match(claimed)
    if (
        args.get("openid.mode") != "id_res"
        or args.get("openid.op_endpoint") != OPENID_URL
        or args.get("openid.return_to") != return_to
        or args.get("openid.identity") != claimed
        or not MUST_BE_SIGNED <= set(args.get("openid.signed", "").split(","))
        or not match
    ):
        return None
    payload = {k: v for k, v in args.items() if k.startswith("openid.")}
    payload["openid.mode"] = "check_authentication"
    try:
        response = post(OPENID_URL, data=payload, timeout=20)
    except requests.RequestException:
        return None
    if response.status_code != 200 or "is_valid:true" not in response.text.split():
        return None
    return match.group(1)
