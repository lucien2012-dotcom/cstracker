"""Lecture d'une démo CS2 avec demoparser2, convertie en données Python simples.

Tout ce qui dépend de demoparser2 est ici ; le calcul est dans stats.py.
"""
import math

EVENTS = [
    "begin_new_match",
    "round_freeze_end",
    "round_end",
    "player_death",
    "player_hurt",
    "weapon_fire",
    "player_blind",
    "bomb_planted",
    "bomb_defused",
    "round_mvp",
]
SIDE_BY_VALUE = {"2": "T", "3": "CT", "T": "T", "CT": "CT", "TERRORIST": "T"}


class DemoError(Exception):
    pass


def _missing(value):
    return value is None or (isinstance(value, float) and math.isnan(value))


def player_id(steamid, name=None):
    """SteamID64 en texte ; les bots (SteamID nul) sont repérés par leur nom."""
    if not _missing(steamid):
        text = str(steamid).strip()
        if text.endswith(".0"):
            text = text[:-2]
        if text not in ("", "0", "None", "nan", "<NA>"):
            return text
    if not _missing(name) and str(name) not in ("", "None", "nan", "<NA>"):
        return f"bot:{name}"
    return None


def side_name(value):
    if _missing(value):
        return None
    text = str(value)
    if text.endswith(".0"):
        text = text[:-2]
    return SIDE_BY_VALUE.get(text.upper())


def _records(frame):
    return [] if frame is None else frame.to_dict("records")


def _flag(value):
    return False if _missing(value) else bool(value)


def _number(value):
    return 0 if _missing(value) else value


def build_match(map_name, events, tick_rows_for):
    """events : {nom: [dict]} ; tick_rows_for(ticks) -> [dict tick/steamid/name/team_num]."""
    start = max((e["tick"] for e in events.get("begin_new_match", [])), default=0)

    def live(name):
        rows = [
            e for e in events.get(name, [])
            if e["tick"] >= start and not _flag(e.get("is_warmup_period"))
        ]
        return sorted(rows, key=lambda e: e["tick"])

    freeze_ends = [e["tick"] for e in live("round_freeze_end")]
    rounds = []
    previous_end = -1
    for event in live("round_end"):
        winner = side_name(event.get("winner"))
        candidates = [t for t in freeze_ends if previous_end < t < event["tick"]]
        if not winner or not candidates:
            continue
        previous_end = event["tick"]
        reason = event.get("reason")
        rounds.append({
            "number": len(rounds) + 1,
            "start": candidates[-1],
            "end": event["tick"],
            "winner": winner,
            "reason": "" if _missing(reason) else str(reason),
            "sides": {},
        })
    if not rounds:
        raise DemoError("Aucune manche complète trouvée dans la démo.")
    for current, following in zip(rounds, rounds[1:]):
        current["next"] = following["start"]
    rounds[-1]["next"] = math.inf

    names = {}
    by_start = {r["start"]: r for r in rounds}
    for row in tick_rows_for(list(by_start)):
        pid = player_id(row.get("steamid"), row.get("name"))
        side = side_name(row.get("team_num"))
        if pid and side and row["tick"] in by_start:
            by_start[row["tick"]]["sides"][pid] = side
            if not _missing(row.get("name")):
                names[pid] = str(row["name"])

    def who(event, prefix):
        return player_id(event.get(f"{prefix}_steamid"), event.get(f"{prefix}_name"))

    data = {"map": map_name, "rounds": rounds, "names": names}
    data["deaths"] = [{
        "tick": e["tick"],
        "attacker": who(e, "attacker"),
        "victim": who(e, "user"),
        "assister": who(e, "assister"),
        "assistedflash": _flag(e.get("assistedflash")),
        "headshot": _flag(e.get("headshot")),
        "weapon": str(e.get("weapon") or ""),
        "wallbang": _number(e.get("penetrated")) > 0,
        "noscope": _flag(e.get("noscope")),
        "thrusmoke": _flag(e.get("thrusmoke")),
        "attackerblind": _flag(e.get("attackerblind")),
    } for e in live("player_death")]
    data["hurts"] = [{
        "tick": e["tick"],
        "attacker": who(e, "attacker"),
        "victim": who(e, "user"),
        "damage": int(_number(e.get("dmg_health"))),
        "health": int(_number(e.get("health"))),
        "weapon": str(e.get("weapon") or ""),
        "hitgroup": str(e.get("hitgroup") or ""),
    } for e in live("player_hurt")]
    data["shots"] = [
        {"tick": e["tick"], "player": who(e, "user"), "weapon": str(e.get("weapon") or "")}
        for e in live("weapon_fire")
    ]
    data["blinds"] = [{
        "tick": e["tick"],
        "attacker": who(e, "attacker"),
        "victim": who(e, "user"),
        "duration": float(_number(e.get("blind_duration"))),
    } for e in live("player_blind")]
    for key, name in (("plants", "bomb_planted"), ("defuses", "bomb_defused"), ("mvps", "round_mvp")):
        data[key] = [{"tick": e["tick"], "player": who(e, "user")} for e in live(name)]
    return data


def read_demo(path):
    from demoparser2 import DemoParser

    try:
        parser = DemoParser(str(path))
        map_name = parser.parse_header().get("map_name", "?")
        events = {
            name: _records(frame)
            for name, frame in parser.parse_events(EVENTS, other=["is_warmup_period"])
        }

        def tick_rows_for(ticks):
            return _records(parser.parse_ticks(["team_num"], ticks=ticks))

        return build_match(map_name, events, tick_rows_for)
    except DemoError:
        raise
    except BaseException as exc:  # demoparser2 (Rust) peut lever des erreurs hors Exception
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        raise DemoError(f"Démo illisible : {exc}") from exc
