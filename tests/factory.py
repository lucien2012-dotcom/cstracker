"""Fabrique des événements au format de demoparser2, pour tester sans démo."""
from tracker import parser

ME, MATE, E1, E2 = (str(76561198000000000 + i) for i in range(1, 5))
NAMES = {ME: "moi", MATE: "ami", E1: "ennemi1", E2: "ennemi2"}


def death(tick, attacker, victim, **extra):
    return {"tick": tick, "attacker_steamid": attacker, "user_steamid": victim,
            "assister_steamid": None, "assistedflash": False, "headshot": False,
            "weapon": "ak47", "penetrated": 0, "noscope": False, "thrusmoke": False,
            "attackerblind": False, "is_warmup_period": False, **extra}


def hurt(tick, attacker, victim, damage, health, weapon="ak47", hitgroup="chest"):
    return {"tick": tick, "attacker_steamid": attacker, "user_steamid": victim,
            "dmg_health": damage, "health": health, "weapon": weapon, "hitgroup": hitgroup}


def two_round_events():
    """Manche 1 : moi CT, je gagne un clutch 1v2. Manche 2 : moi T, je perds."""
    return {
        "round_freeze_end": [{"tick": 100}, {"tick": 2000}],
        "round_end": [{"tick": 1000, "winner": "CT", "reason": "t_killed"},
                      {"tick": 3000, "winner": "CT", "reason": "time_ran_out"}],
        "player_death": [
            death(200, E1, MATE),
            death(300, ME, E1, headshot=True),          # échange + clutch 1v1 ensuite
            death(400, ME, E2, assister_steamid=MATE),
            death(2100, E1, ME),
            death(2150, MATE, E1),                      # ma mort est échangée
        ],
        "player_hurt": [
            hurt(295, ME, E1, 30, 70),
            hurt(300, ME, E1, 200, 0, hitgroup="head"),  # seuls 70 PV comptent
            hurt(390, ME, E2, 55, 45, weapon="hegrenade", hitgroup="generic"),
            hurt(400, ME, E2, 60, 0),
        ],
        "weapon_fire": [{"tick": t, "user_steamid": ME, "weapon": "weapon_ak47"}
                        for t in (295, 300, 398, 400)]
        + [{"tick": 380, "user_steamid": ME, "weapon": "weapon_hegrenade"}],
        "player_blind": [{"tick": 390, "attacker_steamid": ME, "user_steamid": E2,
                          "blind_duration": 2.5}],
        "bomb_planted": [{"tick": 2050, "user_steamid": ME}],
        "round_mvp": [{"tick": 1000, "user_steamid": ME}],
    }


def two_round_ticks(ticks):
    sides = {100: {ME: 3, MATE: 3, E1: 2, E2: 2}, 2000: {ME: 2, MATE: 2, E1: 3, E2: 3}}
    return [{"tick": t, "steamid": int(pid), "name": NAMES[pid], "team_num": team}
            for t in ticks for pid, team in sides[t].items()]


def two_round_match():
    return parser.build_match("de_mirage", two_round_events(), two_round_ticks)
