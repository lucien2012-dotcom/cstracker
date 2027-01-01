"""Lecture de la base et mise en forme des stats pour l'interface."""
import json

from . import db, stats

SIDES = ("all", "CT", "T")


class Group:
    def __init__(self):
        self.matches = self.wins = self.losses = self.draws = 0
        self.sides = {side: stats.empty_counters() for side in SIDES}

    def add(self, row, sides):
        self.matches += 1
        self.wins += row["result"] == "win"
        self.losses += row["result"] == "loss"
        self.draws += row["result"] == "draw"
        for side, counters in sides.items():
            stats.merge(self.sides[side], counters)
            stats.merge(self.sides["all"], counters)

    def to_dict(self):
        return {
            "matches": self.matches,
            "wins": self.wins,
            "losses": self.losses,
            "draws": self.draws,
            "sides": {
                side: {**counters, **stats.ratios(counters)}
                for side, counters in self.sides.items()
            },
        }


def _done_matches(conn):
    rows = conn.execute(
        "SELECT id, map, played_at, rounds_won, rounds_lost, result, source FROM matches "
        "WHERE status = 'done' ORDER BY played_at DESC, id DESC"
    ).fetchall()
    sides = {}
    for row in conn.execute("SELECT match_id, side, counters FROM side_stats"):
        sides.setdefault(row["match_id"], {})[row["side"]] = json.loads(row["counters"])
    return [(row, sides.get(row["id"], {})) for row in rows]


def _summary(row, sides):
    total = stats.empty_counters()
    for counters in sides.values():
        stats.merge(total, counters)
    per_side = {
        side: stats.ratios(counters)["rating"] if counters["rounds"] else None
        for side, counters in sides.items()
    }
    return {
        "id": row["id"],
        "map": row["map"],
        "played_at": row["played_at"],
        "rounds_won": row["rounds_won"],
        "rounds_lost": row["rounds_lost"],
        "result": row["result"],
        "source": row["source"],
        "kills": total["kills"],
        "deaths": total["deaths"],
        "assists": total["assists"],
        **{k: stats.ratios(total)[k] for k in ("adr", "rating", "hs_pct")},
        "rating_ct": per_side.get("CT"),
        "rating_t": per_side.get("T"),
    }


def overview(config, map_name=None):
    with db.connect(config.db_path) as conn:
        matches = _done_matches(conn)
    total, maps, history = Group(), {}, []
    for row, sides in matches:
        maps.setdefault(row["map"], Group()).add(row, sides)
        if map_name and row["map"] != map_name:
            continue
        total.add(row, sides)
        history.append(_summary(row, sides))
    return {
        "total": total.to_dict(),
        "maps": sorted(
            ({"map": name, **group.to_dict()} for name, group in maps.items()),
            key=lambda m: -m["matches"],
        ),
        "matches": history,
    }


def match_detail(config, match_id):
    with db.connect(config.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM matches WHERE id = ? AND status = 'done'", (match_id,)
        ).fetchone()
        if not row:
            return None
        sides = {
            r["side"]: json.loads(r["counters"])
            for r in conn.execute("SELECT * FROM side_stats WHERE match_id = ?", (match_id,))
        }
    group = Group()
    group.add(row, sides)
    return {**_summary(row, sides), **json.loads(row["detail"]), "sides": group.to_dict()["sides"]}


def queue(config):
    with db.connect(config.db_path) as conn:
        counts = dict(conn.execute("SELECT status, COUNT(*) FROM matches GROUP BY status"))
        problems = [
            dict(row) for row in conn.execute(
                "SELECT id, source, status, error, added_at FROM matches "
                "WHERE status IN ('error', 'expired') ORDER BY id DESC LIMIT 10"
            )
        ]
        queued = conn.execute(
            "SELECT COUNT(*) FROM matches WHERE source = 'upload' AND status = 'pending'"
        ).fetchone()[0]
    return {"counts": counts, "problems": problems, "queued_uploads": queued}
