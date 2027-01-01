"""Calcul des stats : compteurs additionnables par manche, puis ratios à l'affichage."""
TICKRATE = 64
TRADE_TICKS = 5 * TICKRATE
MIN_FLASH_SECONDS = 1.0
PISTOL_ROUNDS = (1, 13)  # format MR12
GRENADES = {
    "hegrenade": "he_thrown",
    "flashbang": "flash_thrown",
    "smokegrenade": "smoke_thrown",
    "molotov": "molotov_thrown",
    "incgrenade": "molotov_thrown",
    "decoy": "decoy_thrown",
}
UTILITY_DAMAGE = {"hegrenade", "inferno", "molotov", "incgrenade"}

COUNTERS = [
    "rounds", "rounds_won", "kills", "deaths", "assists", "headshot_kills", "damage",
    "util_damage", "kast_rounds", "survived_rounds", "opening_kills", "opening_deaths",
    "opening_kills_won", "trade_kills", "traded_deaths", "flash_assists", "enemies_flashed",
    "flash_seconds", "he_thrown", "flash_thrown", "smoke_thrown", "molotov_thrown",
    "decoy_thrown", "plants", "defuses", "mvps", "wallbang_kills", "noscope_kills",
    "smoke_kills", "blind_kills", "shots", "shots_hit", "head_hits", "team_kills",
    "suicides", "pistol_rounds", "pistol_rounds_won",
] + [f"mk{n}" for n in range(1, 6)] + [
    f"clutch{n}_{kind}" for n in range(1, 6) for kind in ("try", "won")
]


class PlayerNotFound(Exception):
    pass


def empty_counters():
    counters = dict.fromkeys(COUNTERS, 0)
    counters["weapons"] = {}
    return counters


def merge(total, part):
    for key, value in part.items():
        if key == "weapons":
            for name, weapon in value.items():
                target = total["weapons"].setdefault(name, dict.fromkeys(weapon, 0))
                for field, amount in weapon.items():
                    target[field] = target.get(field, 0) + amount
        else:
            total[key] = total.get(key, 0) + value
    return total


def weapon_name(raw):
    name = raw.removeprefix("weapon_")
    if name.startswith("knife") or name == "bayonet":
        return "knife"
    return name


def _weapon(counters, name):
    return counters["weapons"].setdefault(
        name, {"kills": 0, "headshots": 0, "damage": 0, "shots": 0, "hits": 0}
    )


def _is_gun(name):
    return name not in GRENADES and name not in UTILITY_DAMAGE and name != "knife"


def _slice(events, start, stop):
    return [e for e in events if start <= e["tick"] < stop]


def round_counters(match, round_):
    """Compteurs de chaque joueur présent pour une manche."""
    sides = round_["sides"]
    start, end, stop = round_["start"], round_["end"], round_["next"]
    players = {pid: empty_counters() for pid in sides}

    def enemies(a, b):
        return a != b and (sides.get(a) is None or sides.get(b) is None or sides[a] != sides[b])

    for pid, counters in players.items():
        won = int(sides[pid] == round_["winner"])
        counters["rounds"] = 1
        counters["rounds_won"] = won
        if round_["number"] in PISTOL_ROUNDS:
            counters["pistol_rounds"] = 1
            counters["pistol_rounds_won"] = won

    deaths = _slice(match["deaths"], start, stop)
    dead, round_kills, active, traded = set(), {}, set(), set()
    alive = {side: {p for p, s in sides.items() if s == side} for side in ("CT", "T")}
    clutchers = {}
    opening_done = False

    for index, death in enumerate(deaths):
        attacker, victim, assister = death["attacker"], death["victim"], death["assister"]
        if victim in players:
            players[victim]["deaths"] += 1
            dead.add(victim)
            if attacker is None or attacker == victim:
                players[victim]["suicides"] += 1

        valid_kill = attacker is not None and victim is not None and enemies(attacker, victim)
        if attacker in players and victim in players and attacker != victim and not valid_kill:
            players[attacker]["team_kills"] += 1

        if valid_kill and attacker in players:
            me = players[attacker]
            me["kills"] += 1
            round_kills[attacker] = round_kills.get(attacker, 0) + 1
            active.add(attacker)
            weapon = _weapon(me, weapon_name(death["weapon"]))
            weapon["kills"] += 1
            if death["headshot"]:
                me["headshot_kills"] += 1
                weapon["headshots"] += 1
            me["wallbang_kills"] += death["wallbang"]
            me["noscope_kills"] += death["noscope"]
            me["smoke_kills"] += death["thrusmoke"]
            me["blind_kills"] += death["attackerblind"]
            # Échange : la victime venait de tuer un coéquipier.
            avenged = [
                d["victim"] for d in deaths[:index]
                if d["attacker"] == victim and d["victim"] in players
                and sides.get(d["victim"]) == sides[attacker]
                and death["tick"] - d["tick"] <= TRADE_TICKS
            ]
            if avenged:
                me["trade_kills"] += 1
                for pid in avenged:
                    if pid not in traded:
                        traded.add(pid)
                        players[pid]["traded_deaths"] += 1

        if valid_kill and not opening_done:
            opening_done = True
            if attacker in players:
                players[attacker]["opening_kills"] += 1
                players[attacker]["opening_kills_won"] += int(sides[attacker] == round_["winner"])
            if victim in players:
                players[victim]["opening_deaths"] += 1

        if assister in players and victim is not None and enemies(assister, victim):
            players[assister]["assists"] += 1
            active.add(assister)
            if death["assistedflash"]:
                players[assister]["flash_assists"] += 1

        # Clutch : dernier survivant de son équipe face à au moins un adversaire.
        for team in alive.values():
            team.discard(victim)
        if death["tick"] <= end:
            for side, other in (("CT", "T"), ("T", "CT")):
                if len(alive[side]) == 1 and alive[other]:
                    (last,) = alive[side]
                    clutchers.setdefault(last, min(len(alive[other]), 5))

    for pid, versus in clutchers.items():
        players[pid][f"clutch{versus}_try"] += 1
        players[pid][f"clutch{versus}_won"] += int(sides[pid] == round_["winner"])

    health = {}
    for hurt in _slice(match["hurts"], start, stop):
        attacker, victim = hurt["attacker"], hurt["victim"]
        before = health.get(victim, 100)
        # Les dégâts en trop (ex. tir à 400 sur 30 PV) ne comptent pas.
        dealt = max(0, min(hurt["damage"], before))
        health[victim] = hurt["health"]
        if attacker not in players or victim is None or not enemies(attacker, victim):
            continue
        me = players[attacker]
        name = weapon_name(hurt["weapon"])
        me["damage"] += dealt
        if name in UTILITY_DAMAGE:
            me["util_damage"] += dealt
        weapon = _weapon(me, name)
        weapon["damage"] += dealt
        if _is_gun(name):
            me["shots_hit"] += 1
            weapon["hits"] += 1
            me["head_hits"] += hurt["hitgroup"] == "head"

    for shot in _slice(match["shots"], start, stop):
        if shot["player"] not in players:
            continue
        me = players[shot["player"]]
        name = weapon_name(shot["weapon"])
        if name in GRENADES:
            me[GRENADES[name]] += 1
        elif _is_gun(name):
            me["shots"] += 1
            _weapon(me, name)["shots"] += 1

    for blind in _slice(match["blinds"], start, stop):
        attacker, victim = blind["attacker"], blind["victim"]
        if (attacker in players and victim in players and enemies(attacker, victim)
                and blind["duration"] >= MIN_FLASH_SECONDS):
            players[attacker]["enemies_flashed"] += 1
            players[attacker]["flash_seconds"] += round(blind["duration"], 2)

    for key in ("plants", "defuses", "mvps"):
        for event in _slice(match[key], start, stop):
            if event["player"] in players:
                players[event["player"]][key] += 1

    for pid, counters in players.items():
        kills = min(round_kills.get(pid, 0), 5)
        if kills:
            counters[f"mk{kills}"] += 1
        counters["survived_rounds"] = int(pid not in dead)
        counters["kast_rounds"] = int(pid in active or pid not in dead or pid in traded)
    return players


def ratios(counters):
    """Ajoute les ratios (K/D, ADR, rating…) à une somme de compteurs."""
    c = counters
    rounds = c.get("rounds", 0)

    def div(a, b, digits=2):
        return round(a / b, digits) if b else 0

    rating = 0
    if rounds:
        # HLTV Rating 1.0 (formule publique).
        multi = sum(c.get(f"mk{n}", 0) * n * n for n in range(1, 6))
        rating = (
            c["kills"] / rounds / 0.679
            + 0.7 * (rounds - c["deaths"]) / rounds / 0.317
            + multi / rounds / 1.277
        ) / 2.7
    return {
        "rating": round(rating, 2),
        "kd": div(c.get("kills", 0), c.get("deaths", 0) or 1),
        "kpr": div(c.get("kills", 0), rounds),
        "dpr": div(c.get("deaths", 0), rounds),
        "adr": div(c.get("damage", 0), rounds, 1),
        "hs_pct": div(100 * c.get("headshot_kills", 0), c.get("kills", 0), 1),
        "kast_pct": div(100 * c.get("kast_rounds", 0), rounds, 1),
        "win_pct": div(100 * c.get("rounds_won", 0), rounds, 1),
        "survival_pct": div(100 * c.get("survived_rounds", 0), rounds, 1),
        "opening_pct": div(
            100 * c.get("opening_kills", 0),
            c.get("opening_kills", 0) + c.get("opening_deaths", 0), 1),
        "accuracy_pct": div(100 * c.get("shots_hit", 0), c.get("shots", 0), 1),
        "head_hit_pct": div(100 * c.get("head_hits", 0), c.get("shots_hit", 0), 1),
    }


def analyze(match, steam_id):
    """Stats du joueur par côté, score de la partie et tableau des scores."""
    my_rounds = [r for r in match["rounds"] if steam_id in r["sides"]]
    if not my_rounds:
        raise PlayerNotFound("Ton SteamID n'apparaît pas dans cette démo.")
    teammates = {
        pid for r in my_rounds for pid, side in r["sides"].items() if side == r["sides"][steam_id]
    }

    sides = {"CT": empty_counters(), "T": empty_counters()}
    everyone, timeline = {}, []
    won = lost = 0
    for round_ in match["rounds"]:
        players = round_counters(match, round_)
        for pid, counters in players.items():
            merge(everyone.setdefault(pid, empty_counters()), counters)

        if steam_id in round_["sides"]:
            my_side = round_["sides"][steam_id]
        else:  # absent : le côté est celui de la majorité de ses coéquipiers
            votes = [s for p, s in round_["sides"].items() if p in teammates]
            my_side = max(("CT", "T"), key=votes.count)
        round_won = round_["winner"] == my_side
        won += round_won
        lost += not round_won

        mine = players.get(steam_id)
        if mine:
            merge(sides[my_side], mine)
        timeline.append({
            "number": round_["number"],
            "side": my_side,
            "won": round_won,
            "reason": round_["reason"],
            "kills": mine["kills"] if mine else None,
            "deaths": mine["deaths"] if mine else None,
            "damage": mine["damage"] if mine else None,
        })

    scoreboard = []
    for pid, counters in everyone.items():
        derived = ratios(counters)
        scoreboard.append({
            "name": match["names"].get(pid, pid),
            "me": pid == steam_id,
            "team": "us" if pid in teammates else "them",
            "kills": counters["kills"],
            "deaths": counters["deaths"],
            "assists": counters["assists"],
            "adr": derived["adr"],
            "hs_pct": derived["hs_pct"],
            "rating": derived["rating"],
        })
    scoreboard.sort(key=lambda p: (p["team"] != "us", -p["rating"]))

    return {
        "map": match["map"],
        "rounds_won": won,
        "rounds_lost": lost,
        "result": "win" if won > lost else "loss" if lost > won else "draw",
        "sides": sides,
        "scoreboard": scoreboard,
        "rounds": timeline,
    }
