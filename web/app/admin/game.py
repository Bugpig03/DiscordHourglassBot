"""Figures of the "Christmas game" section of the admin page (/admin/game): players, production, clicks, play time,
upgrades, duos and chat; and its wiki (/admin/game/wiki): every upgrade level by level, the duos, the events and the rules. Read only: nothing here changes a game. The rules are in app/events/christmas.py."""

import json
from collections import Counter
from datetime import datetime, timedelta
from functools import cache

from flask import url_for

from app.database import safe_rows, utc_now
from app.events import chat, christmas as game
from app.i18n import tr


def _iso(at: datetime | None) -> str | None:
    return at.isoformat(timespec="seconds") + "Z" if at else None


def _levels(raw) -> dict:
    return raw if isinstance(raw, dict) else json.loads(raw or "{}")


def _highest(upgrade: tuple) -> int:
    return 1 if upgrade[6] in game.ONCE else game.max_level(upgrade[0])


@cache
def _spent(key: str) -> tuple[float, ...]:
    """What the upgrade costs in all up to each level (index 0: nothing bought)."""
    out = [0.0]
    for level in range(_highest(game.BY_KEY[key])):
        out.append(out[-1] + game.cost(key, level))
    return tuple(out)


def _payback(levels: dict, key: str, level: int) -> float | None:
    """Seconds this level takes to pay for itself in a village with these levels, with 10 clicks a second (the pace of
    the bear). None: it brings nothing there."""
    before, after = game.rates({**levels, key: level - 1}), game.rates({**levels, key: level})
    if game.BY_KEY[key][6] == "helper":
        gain = game.BEAR_CLICKS * after[0]
    else:
        gain = after[1] - before[1] + game.MAX_CLICKS_PER_SECOND * (after[0] - before[0])
    return game.cost(key, level - 1) / gain if gain > 0 else None


def _items(levels: dict) -> list[dict]:
    """The upgrades of a player: spent so far, share of the production lost without it, then the next level."""
    second, out = game.rates(levels)[1], []
    for key, level in levels.items():
        price = game.cost(key, level)
        out.append({"key": key, "level": level, "spent": _spent(key)[level],
                    "share": 1 - game.rates({**levels, key: 0})[1] / second if second else 0.0,
                    "next": price, "payback": _payback(levels, key, level + 1) if price is not None else None})
    return out


def _hours() -> tuple[list[datetime], dict[int, dict[datetime, tuple]]]:
    """The last snapshot of each hour: the moments, and for each player {moment: (score, per_second, clicks)}.
    The snapshots of a slot share the same time, so an hour has one moment for everybody."""
    rows = safe_rows(
        "SELECT s.at, s.user_id, s.score, s.per_second, s.clicks FROM event_snapshots s JOIN ("
        "SELECT MAX(at) AS at FROM event_snapshots WHERE event_key = %s GROUP BY date_trunc('hour', at)) h ON h.at = s.at "
        "WHERE s.event_key = %s ORDER BY s.at", (game.KEY, game.KEY))
    moments, players = [], {}
    for at, user_id, score, rate, clicks in rows:
        if not moments or moments[-1] != at:
            moments.append(at)
        players.setdefault(int(user_id), {})[at] = (float(score), float(rate), int(clicks))
    return moments, players


def _timeline(moments: list[datetime], players: dict[int, dict[datetime, tuple]]) -> dict:
    """Everybody together at each moment, then the hand-made clicks and the players who clicked since the one before
    (None for the first moment: what came before the first snapshot has no date)."""
    total, rate, clicks, clickers = [], [], [], []
    for i, at in enumerate(moments):
        here = [p[at] for p in players.values() if at in p]
        total.append(sum(h[0] for h in here))
        rate.append(sum(h[1] for h in here))
        if i == 0:
            clicks.append(None)
            clickers.append(None)
            continue
        before = moments[i - 1]
        made = [max(0, p[at][2] - (p[before][2] if before in p else 0)) for p in players.values() if at in p]
        clicks.append(sum(made))
        clickers.append(sum(1 for m in made if m))
    return {"at": [_iso(at) for at in moments], "total": total, "rate": rate, "clicks": clicks, "clickers": clickers}


def _scores_at(at: datetime) -> dict[int, float]:
    """Totals in the last snapshot taken before this moment (empty: nothing recorded yet)."""
    return {int(user_id): float(score) for user_id, score in safe_rows(
        "SELECT user_id, score FROM event_snapshots WHERE event_key = %s AND at = "
        "(SELECT MAX(at) FROM event_snapshots WHERE event_key = %s AND at <= %s)", (game.KEY, game.KEY, at))}


def _players(now: datetime, live: bool) -> list[dict]:
    """Every ranked player, the first one first. levels goes with the name: only upgrades that still exist."""
    rows = safe_rows(
        game._RANKED + "SELECT k.user_id, " + game.NAME + ", " + game.HAS_PROFILE + ", k.score, k.per_second, k.place, k.elf, k.owner, k.last_tick, "
        "p.flakes + k.score - p.total, p.clicks, p.play_seconds, p.created_at, p.upgrades, "
        "(SELECT COUNT(*) FROM event_chat c WHERE c.event_key = %(k)s AND c.user_id = k.user_id AND c.deleted_at IS NULL AND c.body <> %(shared)s) "
        "FROM ranked k JOIN event_players p ON p.event_key = %(k)s AND p.user_id = k.user_id " + game.JOIN_NAMES + " ORDER BY k.place",
        game._params(now, shared=chat.SHARED))
    honey, sled = _games("honey", now, game.HONEY_FULL), _games("sled", now, game.SLED_FULL)
    hour, day = _scores_at(now - timedelta(hours=1)), _scores_at(now - timedelta(days=1))
    out = []
    for (user_id, name, avatar, profile, score, rate, place, elf, owner, seen, flakes, clicks, play, joined, upgrades, messages) in rows:
        user_id, score, levels = int(user_id), float(score), _levels(upgrades)
        out.append({
            "id": str(user_id), "name": name or str(user_id), "avatar": avatar,
            "url": url_for("user_profile.profile", username=user_id) if profile else None,
            "rank": int(place), "elf": bool(elf), "owner": bool(owner and not elf), "total": score, "rate": float(rate) if live else 0.0, "flakes": max(0.0, float(flakes)),
            # None before the first snapshot; a player who was not there yet made everything since
            "hour": score - hour.get(user_id, 0.0) if hour else None, "day": score - day.get(user_id, 0.0) if day else None,
            **_setup(levels), "pact": levels.get(game.PACT, 0),
            "clicks": int(clicks), "play": float(play), "messages": int(messages), "honey": honey.get(user_id), "sled": sled.get(user_id),
            "seen": _iso(seen), "joined": _iso(joined),
            "online": bool(live and seen >= now - timedelta(seconds=game.ONLINE_SECONDS)),
            "levels": {u[0]: int(levels[u[0]]) for u in game.UPGRADES if int(levels.get(u[0], 0) or 0) > 0},
            "duos": [d[0] for d in game.DUOS if d[0] in game.duos_found(levels)],
        })
    return out


def _games(kind: str, now: datetime, full: int) -> dict[int, dict]:
    """Games of honey rush (honey) or New Year sled (sled) by player: how many, over the last day, stopped before the end,
    with the best bonus (this score or more), average score of the whole ones, best score (all games), last one, and apart, those
    played for the record only on the last day (free)."""
    return {int(row[0]): {"games": int(row[1]), "day": int(row[2]), "stopped": int(row[3]), "full": int(row[4]),
                          "average": float(row[5]) if row[5] is not None else None, "best": int(row[6]), "last": _iso(row[7]), "free": int(row[8])}
            for row in safe_rows(
                "SELECT user_id, COUNT(*) FILTER (WHERE NOT free), COUNT(*) FILTER (WHERE at >= %s AND NOT free), COUNT(*) FILTER (WHERE NOT whole), COUNT(*) FILTER (WHERE score >= %s AND NOT free), "
                f"AVG(score) FILTER (WHERE whole AND NOT free), MAX(score), MAX(at), COUNT(*) FILTER (WHERE free) FROM event_{kind} WHERE event_key = %s GROUP BY user_id",
                (now - timedelta(days=1), full, game.KEY))}


def _setup(levels: dict) -> dict:
    """How the member plays: the device they play on the most (None: not seen since it is measured), the seconds on
    each, and potato mode (None: not told yet)."""
    mobile, pc = levels.get(game.ON_MOBILE), levels.get(game.ON_PC)
    device = None if mobile is None and pc is None else "mobile" if pc is None or (mobile or 0) > pc else "pc"
    return {"device": device, "on_mobile": float(mobile or 0), "on_pc": float(pc or 0),
            "potato": bool(levels[game.POTATO]) if game.POTATO in levels else None}


def _upgrades(players: list[dict], lang: str) -> list[dict]:
    out = []
    for u in game.UPGRADES:
        levels = [p["levels"][u[0]] for p in players if u[0] in p["levels"]]
        out.append({"key": u[0], "name": tr(u[1], u[2], lang), "max": _highest(u), "owners": len(levels),
                    "average": sum(levels) / len(levels) if levels else 0.0, "best": max(levels, default=0),
                    "maxed": sum(1 for level in levels if level >= _highest(u))})
    return out


def compute_game(lang: str) -> dict:
    now = utc_now()
    status = game.status(now)
    live = status == "open"
    players = _players(now, live)
    moments, series = _hours()
    goal = game.community()
    left = max(0.0, (game.end() - now).total_seconds()) if live else 0.0
    messages = safe_rows(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE created_at >= %s) FROM event_chat WHERE event_key = %s AND deleted_at IS NULL AND body <> %s",
        (now - timedelta(days=1), game.KEY, chat.SHARED))
    found = Counter(d for p in players for d in p["duos"])
    for p in players:
        p["items"], p["per_click"] = _items(p["levels"]), game.rates({**p["levels"], game.PACT: p["pact"]})[0]
        mine = series.get(int(p["id"]), {})
        p["series"] = {"total": [mine[at][0] if at in mine else None for at in moments],
                       "rate": [mine[at][1] if at in mine else None for at in moments]}
    return {
        "generated_at": _iso(now), "status": status, "start": _iso(game.start()), "end": _iso(game.end()),
        "goal": {**goal, "seconds": (goal["goal"] - goal["total"]) / goal["rate"] if goal["rate"] and goal["total"] < goal["goal"] else None,
                 "at_end": goal["total"] + goal["rate"] * left},
        "seen_day": sum(1 for p in players if p["seen"] >= _iso(now - timedelta(days=1))),
        "messages": int(messages[0][0]) if messages else 0, "messages_day": int(messages[0][1]) if messages else 0,
        "timeline": _timeline(moments, series),
        "players": players,
        "upgrades": _upgrades(players, lang),
        "duos": [{"key": d[0], "name": tr(d[1], d[2], lang), "count": found[d[0]],
                  "players": [p["name"] for p in players if d[0] in p["duos"]]} for d in game.DUOS],
    }


# ------------------------------------------------------------------------------------------- wiki of the upgrades

def wiki_groups(lang: str) -> list[dict]:
    """The list of the wiki: upgrades, bonuses (bought once), secret duos, events and rules."""
    def upgrades(once: bool) -> list[dict]:
        return [{"key": u[0], "name": tr(u[1], u[2], lang), "icon": u[5]} for u in game.UPGRADES if (u[6] in game.ONCE) == once]
    return [
        {"name": tr("Améliorations", "Upgrades", lang), "items": upgrades(False)},
        {"name": tr("Bonus", "Bonuses", lang), "items": upgrades(True)},
        {"name": tr("Duos", "Duos", lang), "items": [{"key": d[0], "name": tr(d[1], d[2], lang), "icon": "sparkle"} for d in game.DUOS]},
        {"name": tr("Événements", "Events", lang), "items": [
            {"key": "event_golden", "name": tr("Flocon doré", "Golden snowflake", lang), "icon": "snowflake"},
            {"key": "event_gift", "name": tr("Cadeau du Père Noël", "Santa’s gift", lang), "icon": "sleigh"},
            {"key": "event_tree", "name": tr("Sapin du 25 décembre", "Tree of 25 December", lang), "icon": "tree"},
            {"key": "event_party", "name": tr("Nouvel An 2027", "New Year 2027", lang), "icon": "star"},
            {"key": "event_shine", "name": tr("Trésors propres", "Clean treasures", lang), "icon": "sparkle"},
            {"key": "event_sled", "name": tr("La luge du Nouvel An", "The New Year sled", lang), "icon": "sleigh"},
            {"key": "event_bells", "name": tr("Grelots divins", "Divine bells", lang), "icon": "bell"},
            {"key": "event_goal", "name": tr("Objectif commun", "Shared goal", lang), "icon": "target"}]},
        {"name": tr("Règles", "Rules", lang), "items": [
            {"key": "rule_clicks", "name": tr("Limite de clics", "Click limit", lang), "icon": "zap"},
            {"key": "rule_away", "name": tr("Page fermée", "Page closed", lang), "icon": "moon"},
            {"key": "rule_end", "name": tr("Fin et badges", "End and badges", lang), "icon": "trophy"}]},
    ]


def _decimal(n: float, lang: str) -> str:
    text = f"{n:.1f}"
    return text if lang == "en" else text.replace(".", ",")


def _span(seconds: tuple, lang: str) -> str:
    return tr("{a} à {b} min", "{a} to {b} min", lang, a=f"{seconds[0] / 60:g}".replace(".", "." if lang == "en" else ","), b=f"{seconds[1] / 60:g}".replace(".", "." if lang == "en" else ","))


def _upgrade_notes(key: str, lang: str) -> list[list[str]]:
    """What the figures of an upgrade do not tell."""
    if key == "bear":
        return [
            [tr("Sommeil", "Sleep", lang), tr("il s’endort au bout de {n} h ; le réveiller repart pour {n} h, sans jamais s’additionner", "it falls asleep after {n} h; waking it up starts {n} h again, never added up", lang, n=game.BEAR_SECONDS // 3600)],
            [tr("Avec les bonus", "With the bonuses", lang), tr("le flocon doré multiplie ses clics, la Frénésie d’un cadeau non", "the golden snowflake multiplies its clicks, the Frenzy of a gift does not", lang)],
            [tr("Limite de clics", "Click limit", lang), tr("éveillé, il la remplit à lui seul : le joueur n’ajoute des clics que pendant un bonus", "awake, it fills it alone: the player only adds clicks during a bonus", lang)]]
    if key == "frost_gloves":
        return [[tr("Ne compte pas", "Leaves out", lang), tr("la Comète de Noël, le Sablier céleste et toutes les améliorations à partir du Sablier cosmique", "the Christmas comet, the Celestial hourglass and every upgrade from the Cosmic hourglass on", lang)]]
    if key == "santa_gloves":
        return [[tr("Compte seulement", "Only counts", lang), tr("la production du Sablier céleste, multiplicateurs compris", "the production of the Celestial hourglass, multipliers included", lang)]]
    return []


def _duo_notes(key: str, lang: str) -> list[list[str]]:
    average, only_open = tr("En moyenne", "On average", lang), [tr("Condition", "Condition", lang), tr("seulement avec la page du jeu ouverte", "only with the game page open", lang)]
    if key == "duo_snowball":
        return [[average, tr("+{n} % de production", "+{n}% production", lang, n=_decimal(100 * game.SNOWBALL_SECONDS / game.SNOWBALL_EVERY, lang))],
                [tr("Avec les bonus", "With the bonuses", lang), tr("le flocon doré multiplie aussi la boule", "the golden snowflake multiplies the ball too", lang)],
                [tr("Page fermée", "Page closed", lang), tr("les boules comptent tant que l’ours est éveillé ; sans lui, il faut cliquer", "the balls count as long as the bear is awake; without it, a click is needed", lang)]]
    if key == "duo_factory":
        return [[tr("Portée", "Scope", lang), tr("toute la production, dernières améliorations comprises", "the whole production, last upgrades included", lang)]]
    if key == "duo_star":
        return [[tr("Rythme", "Pace", lang), tr("un cadeau toutes les {t} après un cadeau ouvert", "a gift every {t} after an opened one", lang, t=_span(tuple(s / game.STAR_GIFTS for s in game.GIFT_EVERY), lang))]]
    if key == "duo_stardust":
        return [[tr("Avec les bonus", "With the bonuses", lang), tr("s’ajoute au flocon doré : ×3 devient ×3,2", "adds up with the golden snowflake: ×3 becomes ×3.2", lang)], only_open]
    if key == "duo_time":
        return [[tr("Allonge", "Makes longer", lang), tr("flocon doré, Frénésie, ours, auréole et bal des glaces", "golden snowflake, Frenzy, bear, halo and ice ball", lang)]]
    if key == "duo_halo":
        return [[tr("Tirage", "Draw", lang), tr("au hasard parmi les améliorations de production du joueur, même les petites", "at random among the player’s production upgrades, even the small ones", lang)],
                [tr("Avec les bonus", "With the bonuses", lang), tr("le flocon doré ne multiplie pas l’auréole", "the golden snowflake does not multiply the halo", lang)], only_open]
    if key == "duo_ball":
        return [[average, tr("+{n} % de production", "+{n}% production", lang, n=_decimal(100 * game.BALL_BONUS * game.BALL_SECONDS / game.BALL_EVERY, lang))],
                [tr("Rythme", "Pace", lang), tr("au même moment pour tous les joueurs qui ont le duo", "at the same time for every player with the duo", lang)],
                [tr("Avec les bonus", "With the bonuses", lang), tr("s’ajoute au flocon doré : ×3 devient ×4", "adds up with the golden snowflake: ×3 becomes ×4", lang)], only_open]
    return []


def _duo_pages(players: list[dict], levels: dict, name: dict, lang: str) -> list[dict]:
    out = []
    for key, name_fr, name_en, what_fr, what_en, hint_fr, hint_en, pair in game.DUOS:
        out.append({
            "key": key, "name": tr(name_fr, name_en, lang), "what": tr(what_fr, what_en, lang), "done": key in game.duos_found(levels),
            "stats": [[tr("Coût des deux", "Cost of both", lang), {"flakes": sum(_spent(k)[level] for k, level in pair)}, tr("du niveau 1 au niveau demandé", "from level 1 to the level needed", lang)]],
            "notes": [*_duo_notes(key, lang), [tr("Indice donné au joueur", "Hint given to the player", lang), tr(hint_fr, hint_en, lang)]],
            "table": {"title": tr("Ce qu’il faut", "What it takes", lang),
                      "head": [tr("Amélioration", "Upgrade", lang), tr("Niveau demandé", "Level needed", lang), tr("Dans ce village", "In this village", lang), tr("Coût", "Cost", lang)],
                      "rows": [[{"item": k, "name": name[k]}, level, levels.get(k, 0), {"flakes": _spent(k)[level]}] for k, level in pair]},
            "owners": [{"id": p["id"], "name": p["name"]} for p in players if key in p["duos"]],
        })
    return out


def _gift_rows(levels: dict, lang: str) -> list[list]:
    """What a gift may hold: name, chance, content, and what it brings in this village."""
    click, second = game.rates(levels)
    names = {1: tr("Petit cadeau", "Small gift", lang), 3: tr("Beau cadeau", "Nice gift", lang), 5: tr("Gros cadeau", "Big gift", lang),
             game.GIFT_JACKPOT: tr("Jackpot !", "Jackpot!", lang)}
    lasts = game.longer(levels, game.BOOST_SECONDS)
    # Clicks the player can add by hand during the bonus
    room = game.BONUS_CLICKS_PER_SECOND - (game.BEAR_CLICKS if levels.get("bear") else 0)
    out = []
    for chance, kind, value in game.GIFTS:
        gain = max(click, second) * value * 60
        if kind == "minutes":
            row = [names[value], tr("{n} min de production", "{n} min of production", lang, n=value), {"flakes": gain}]
        elif kind == "shared":
            row = [tr("Cadeau partagé", "Shared gift", lang), tr("{n} min de production, et autant de la leur pour les joueurs en ligne", "{n} min of production, and as much of their own for the players online", lang, n=value), {"flakes": gain}]
        elif kind == "clicks":
            row = [tr("Frénésie", "Frenzy", lang), tr("clics à la main ×{x} pendant {s} s, et {n} s de production par clic", "hand-made clicks ×{x} for {s} s, and {n} s of production for each click", lang, x=value, s=f"{lasts:g}", n=_decimal(game.FRENZY_WORTH, lang)), {"flakes": (click * value + second * game.FRENZY_WORTH) * room * lasts, "most": True}]
        else:
            row = [tr("Renne doré", "Golden reindeer", lang), tr("émoji rare du chat ; déjà trouvé : {n} min de production", "rare chat emoji; already found: {n} min of production", lang, n=game.GIFT_AGAIN), "—"]
        out.append([row[0], {"percent": chance / 100}, *row[1:]])
    return out


def _event_pages(levels: dict, lang: str) -> list[dict]:
    """The events and the rules, with the figures of app/events/christmas.py."""
    second = game.rates(levels)[1]
    found = game.duos_found(levels)
    boost = game.FOREST_BOOST if "duo_forest" in found else game.BOOST
    lasts = game.longer(levels, game.BOOST_SECONDS)
    often = game.STAR_GIFTS if "duo_star" in found else 1
    goal = game.community()
    here = tr("dans ce village", "in this village", lang)
    closed = [tr("Page fermée", "Page closed", lang), tr("il ne se passe rien : il faut être sur le jeu", "nothing happens: the player has to be on the game", lang)]
    pages = {
        "event_golden": {
            "what": tr("Un flocon doré tombe : attrapé à temps, il multiplie la production et les clics.", "A golden snowflake falls: caught in time, it multiplies the production and the clicks.", lang),
            "stats": [[tr("Effet", "Effect", lang), f"×{boost}", tr("pendant {s} s, {here}", "for {s} s, {here}", lang, s=f"{lasts:g}", here=here)],
                      [tr("Rapporte", "Brings", lang), {"flakes": second * (boost - 1) * lasts}, tr("de production en plus, {here}", "of extra production, {here}", lang, here=here)],
                      [tr("Tombe toutes les", "Falls every", lang), _span(game.GOLDEN_EVERY, lang), tr("attrapé ou raté", "caught or missed", lang)],
                      [tr("Temps pour l’attraper", "Time to catch it", lang), f"{game.GOLDEN_WINDOW} s", ""]],
            "notes": [[tr("Premier flocon", "First one", lang), tr("{t} après la toute première visite", "{t} after the very first visit", lang, t=_span(game.GOLDEN_FIRST, lang))],
                      [tr("Limite de clics", "Click limit", lang), tr("elle monte à {n} par seconde pendant l’effet", "it goes up to {n} a second during the effect", lang, n=game.BONUS_CLICKS_PER_SECOND)],
                      [tr("Multiplie aussi", "Also multiplies", lang), tr("les clics de l’ours et la boule de neige géante", "the clicks of the bear and the giant snowball", lang)],
                      [tr("Deux à la suite", "Two in a row", lang), tr("le temps repart de zéro, il ne s’additionne pas", "the time starts again, it does not add up", lang)],
                      [tr("Duos", "Duos", lang), tr("La Forêt magique donne ×{x} au lieu de ×{y}, Le Temps suspendu le fait durer 25 % de plus", "The magic forest gives ×{x} instead of ×{y}, Time stands still makes it last 25% longer", lang, x=game.FOREST_BOOST, y=game.BOOST)],
                      closed]},
        "event_gift": {
            "what": tr("Le Père Noël passe en traîneau et lâche un cadeau : un clic l’ouvre.", "Santa flies by in his sleigh and drops a gift: a click opens it.", lang),
            "stats": [[tr("Passe toutes les", "Comes every", lang), _span(tuple(s / often for s in game.GIFT_EVERY), lang), tr("après un cadeau ouvert, {here}", "after an opened gift, {here}", lang, here=here)],
                      [tr("Après un cadeau raté", "After a missed gift", lang), _span(game.GIFT_RETRY, lang), ""],
                      [tr("Temps pour l’ouvrir", "Time to open it", lang), f"{game.GIFT_WINDOW} s", tr("passage du traîneau compris", "flight of the sleigh included", lang)],
                      [tr("Rapporte en moyenne", "Brings on average", lang), {"flakes": max(game.rates(levels)) * 60 * sum(c * v for c, k, v in game.GIFTS if k in ("minutes", "shared")) / 100}, tr("hors Frénésie et renne doré, {here}", "without Frenzy and golden reindeer, {here}", lang, here=here)]],
            "notes": [[tr("Premier cadeau", "First gift", lang), tr("{t} après la toute première visite", "{t} after the very first visit", lang, t=_span(game.GIFT_FIRST, lang))],
                      [tr("Production comptée", "Production counted", lang), tr("celle du village avec le Nouvel An, les trésors et les grelots, sans le flocon doré ni les autres effets temporaires (non comptés dans les chiffres d’ici) ; au début du jeu, les clics s’ils sont plus forts", "the one of the village with the New Year, the treasures and the bells, without the golden snowflake or the other temporary effects (left out of the figures here); early in the game, the clicks if they are stronger", lang)],
                      [tr("Frénésie", "Frenzy", lang), tr("ne multiplie pas les clics de l’ours ; la limite monte à {n} clics par seconde", "does not multiply the clicks of the bear; the limit goes up to {n} clicks a second", lang, n=game.BONUS_CLICKS_PER_SECOND)],
                      [tr("Cadeau partagé", "Shared gift", lang), tr("annoncé dans la discussion", "told in the chat", lang)],
                      [tr("Duos", "Duos", lang), tr("La Bonne Étoile double le rythme, Le Temps suspendu allonge la Frénésie de 25 %", "The lucky star doubles the pace, Time stands still makes the Frenzy 25% longer", lang)],
                      closed],
            "table": {"title": tr("Contenu du cadeau", "What a gift holds", lang),
                      "head": [tr("Cadeau", "Gift", lang), tr("Chance", "Chance", lang), tr("Contenu", "Content", lang), tr("Rapporte ici", "Brings here", lang)],
                      "rows": _gift_rows(levels, lang)}},
        "event_tree": {
            "what": tr("Un grand sapin apparaît dans le village avec cinq cadeaux, à ouvrir l’un après l’autre.", "A big tree appears in the village with five gifts, to open one after the other.", lang),
            "stats": [[tr("Quand", "When", lang), tr("9 h à minuit", "9 am to midnight", lang), tr("le 25 décembre, heure de Paris", "on 25 December, Paris time", lang)],
                      [tr("Cadeaux du Père Noël", "Santa’s gifts", lang), _span(tuple(s / often / game.TREE_MORE for s in game.GIFT_EVERY), lang), tr("entre deux, {here}", "between two, {here}", lang, here=here)],
                      [tr("Flocon doré", "Golden snowflake", lang), _span(tuple(s / game.TREE_MORE for s in game.GOLDEN_EVERY), lang), tr("entre deux", "between two", lang)],
                      [tr("Bonus du flocon doré", "Golden snowflake boost", lang), f"{lasts * game.TREE_MORE:g} s", tr("au lieu de {s} s, {here}", "instead of {s} s, {here}", lang, s=f"{lasts:g}", here=here)]],
            "notes": [[tr("Cumul", "Stacking", lang), tr("les bonus s’ajoutent aux duos (La Bonne Étoile, La Forêt magique, Le Temps suspendu)", "the bonuses stack with the duos (The lucky star, The magic forest, Time stands still)", lang)],
                      [tr("Dès l’ouverture", "Once opened", lang), tr("le cadeau et le flocon doré déjà prévus arrivent plus tôt eux aussi", "the gift and the golden snowflake already planned come sooner too", lang)],
                      [tr("Pas tout ouvert", "Not all opened", lang), tr("le joueur reprend où il en était, jusqu’à minuit", "the player carries on where they stopped, until midnight", lang)]],
            "table": {"title": tr("Contenu des cadeaux", "What the gifts hold", lang),
                      "head": [tr("Cadeau", "Gift", lang), tr("Contenu", "Content", lang), tr("Durée", "Lasts", lang)],
                      "rows": [["1", tr("+50 % de cadeaux du Père Noël", "+50% Santa’s gifts", lang), tr("jusqu’à minuit", "until midnight", lang)],
                               ["2", tr("+50 % de flocons dorés", "+50% golden snowflakes", lang), tr("jusqu’à minuit", "until midnight", lang)],
                               ["3", tr("bonus du flocon doré +50 % plus long", "golden snowflake boost 50% longer", lang), tr("jusqu’à minuit", "until midnight", lang)],
                               ["4", tr("émoji du Père Noël", "Santa emoji", lang), tr("pour toujours", "for ever", lang)],
                               ["5", tr("un gros bisou du Père Noël et l’émoji bisou", "a big kiss from Santa and the kiss emoji", lang), tr("pour toujours", "for ever", lang)]]}},
        "event_party": {
            "what": tr("Pour fêter 2027, tous les villages produisent plus.", "To celebrate 2027, every village produces more.", lang),
            "stats": [[tr("Effet", "Effect", lang), f"+{game.PARTY_BONUS * 100:g} %", tr("de production, ours et miel compris", "of production, bear and honey included", lang)],
                      [tr("Rapporte", "Brings", lang), {"flakes": second * game.PARTY_BONUS}, tr("par seconde, sans l’ours ni les autres bonus, {here}", "a second, without the bear nor the other bonuses, {here}", lang, here=here)],
                      [tr("Dernier jour", "Last day", lang), f"+{(game.PARTY_BONUS + game.EVE_BONUS) * 100:g} %", (game.eve_at() + timedelta(hours=1)).strftime("%d/%m, %H:%M")],
                      [tr("Quand", "When", lang), (game.party_at() + timedelta(hours=1)).strftime("%d/%m, %H:%M"), tr("heure de Paris, jusqu’à la fin de l’événement", "Paris time, until the end of the event", lang)]],
            "notes": [[tr("Ne compte pas", "Leaves out", lang), tr("les clics à la main et les cadeaux", "the clicks by hand and the gifts", lang)],
                      [tr("Avec les bonus", "With the bonuses", lang), tr("il s’ajoute aux trésors et aux grelots ; les feux de la luge s’appliquent ensuite sur le tout", "it adds up with the treasures and the bells; the fireworks of the sled then count on all of it", lang)],
                      [tr("Page fermée", "Page closed", lang), tr("il compte pareil", "it counts the same", lang)]]},
        "event_shine": {
            "what": tr("Les trésors du coffre se salissent ; plus ils sont propres, plus le village produit.", "The treasures of the chest get dirty; the cleaner they are, the more the village makes.", lang),
            "stats": [[tr("Au plus", "At most", lang), f"+{game.SHINE_BONUS * 100:g} %", tr("de production, tous les trésors propres", "of production, every treasure clean", lang)],
                      [tr("Rapporte au plus", "Brings at most", lang), {"flakes": second * game.SHINE_BONUS}, tr("par seconde, sans l’ours ni les autres bonus, {here}", "a second, without the bear nor the other bonuses, {here}", lang, here=here)],
                      [tr("Se salit", "Gets dirty", lang), f"{game.SHINE_CHANCE * 100:g} %", tr("de chance par heure de commencer, pour chaque trésor propre", "chance an hour to start, for each clean treasure", lang)],
                      [tr("Puis tout sale au bout de", "Then all dirty after", lang), f"{game.SHINE_DIRTY // 3600} h", tr("il ne rapporte plus rien", "it brings nothing any more", lang)]],
            "notes": [[tr("Calcul", "Reckoning", lang), tr("la moyenne de la propreté de tous les trésors du joueur, lettre du Père Noël comprise", "the mean cleanliness of all the treasures of the player, letter from Santa included", lang)],
                      [tr("Avec les bonus", "With the bonuses", lang), tr("il s’ajoute au Nouvel An et aux grelots ; les feux de la luge s’appliquent ensuite sur le tout", "it adds up with the New Year and the bells; the fireworks of the sled then count on all of it", lang)],
                      [tr("Première fois", "First time", lang), tr("les trésors déjà trouvés arrivent sales, les suivants arrivent propres", "the treasures already found come dirty, the next ones come clean", lang)],
                      [tr("Page fermée", "Page closed", lang), tr("il compte pareil, en baissant avec la saleté", "it counts the same, going down with the dirt", lang)]]},
        "event_sled": {
            "what": tr("Un mini-jeu : un lutin en luge ramasse des feux d’artifice, que le village tire ensuite un par un.", "A small game: an elf on a sled picks up fireworks, which the village then fires one by one.", lang),
            "stats": [[tr("Effet", "Effect", lang), f"+{game.SLED_BONUS * 100:g} %", tr("de production tant qu’il reste des feux, tous les autres bonus compris", "of production while some are left, every other bonus included", lang)],
                      [tr("Un feu tiré toutes les", "One fired every", lang), f"{game.longer(levels, game.SLED_SHOT):g} s", here],
                      [tr("Au plus", "At most", lang), f"{game.longer(levels, game.SLED_FULL * game.SLED_SHOT) / 60:g} min", tr("dès {n} feux, {here}", "from {n} fireworks on, {here}", lang, n=game.SLED_FULL, here=here)],
                      [tr("Une partie toutes les", "A game every", lang), f"{game.SLED_EVERY // 60} min", tr("de {n} s", "of {n} s", lang, n=game.SLED_PLAY)]],
            "notes": [[tr("Multiplicateur", "Multiplier", lang), tr("+1 tous les 8 obstacles passés de suite, jusqu’à ×4 ; un feu doré vaut 3", "+1 every 8 obstacles passed in a row, up to ×4; a golden firework is worth 3", lang)],
                      [tr("Obstacle touché", "Obstacle hit", lang), tr("retour à ×1, les feux ramassés sont gardés", "back to ×1, the fireworks picked up are kept", lang)],
                      [tr("Partie arrêtée", "Game stopped", lang), tr("aucun feu, et l’attente court quand même", "no firework, and the wait runs all the same", lang)],
                      [tr("Triche", "Cheating", lang), tr("le serveur vérifie la durée et plafonne le score à {n}", "the server checks how long it lasted and caps the score at {n}", lang, n=game.SLED_MOST)],
                      [tr("Page fermée", "Page closed", lang), tr("les feux continuent", "the fireworks go on", lang)]]},
        "event_bells": {
            "what": tr("Un colis du Père Noël par joueur ; chaque colis ouvert fait produire plus à tous les villages.", "One parcel from Santa for each player; each parcel opened makes every village produce more.", lang),
            "stats": [[tr("Par grelot", "For each bell", lang), f"+{game.BELL_BONUS * 100:g} %", tr("de production pour tout le monde, ours et miel compris", "of production for everybody, bear and honey included", lang)],
                      [tr("Quand", "When", lang), (game.bell_at() + timedelta(hours=1)).strftime("%d/%m, %H:%M"), tr("heure de Paris, jusqu’à la fin de l’événement", "Paris time, until the end of the event", lang)],
                      [tr("Colis ouverts", "Parcels opened", lang), str(len(game.bells())), tr("jusqu’ici", "so far", lang)]],
            "notes": [[tr("Avec les bonus", "With the bonuses", lang), tr("il s’ajoute au Nouvel An et aux trésors ; les feux de la luge s’appliquent ensuite sur le tout", "it adds up with the New Year and the treasures; the fireworks of the sled then count on all of it", lang)],
                      [tr("Condition", "Condition", lang), tr("le colis arrive après {n} min de jeu, contre les comptes créés pour l’occasion", "the parcel comes after {n} min of play, against accounts made for the occasion", lang, n=game.BELL_AFTER // 60)],
                      [tr("Page fermée", "Page closed", lang), tr("il compte pareil", "it counts the same", lang)]]},
        "event_goal": {
            "what": tr("Les flocons récoltés par tous les joueurs ensemble.", "The snowflakes collected by all the players together.", lang),
            "stats": [[tr("Récoltés", "Collected", lang), {"flakes": goal["total"]}, tr("tous les joueurs", "every player", lang)],
                      [tr("Étape 1", "Step 1", lang), {"flakes": game.COMMUNITY_GOAL}, tr("atteinte", "reached", lang) if goal["step"] >= 2 else tr("en cours", "in progress", lang)],
                      [tr("Étape 2", "Step 2", lang), {"flakes": game.COMMUNITY_GOAL_2}, [tr("cachée tant que la première n’est pas atteinte", "hidden until the first one is reached", lang), tr("en cours", "in progress", lang), tr("atteinte", "reached", lang)][min(goal["step"], 3) - 1]],
                      [tr("Étape 3", "Step 3", lang), {"flakes": game.COMMUNITY_GOAL_3}, [tr("cachée tant que la deuxième n’est pas atteinte", "hidden until the second one is reached", lang), tr("en cours", "in progress", lang), tr("atteinte", "reached", lang)][max(goal["step"], 2) - 2]],
                      [tr("Étape 4", "Step 4", lang), {"flakes": game.COMMUNITY_GOAL_4}, tr("en cours", "in progress", lang) if goal["step"] == 4 else tr("cachée tant que la troisième n’est pas atteinte", "hidden until the third one is reached", lang)]],
            "notes": [[tr("Récompense", "Reward", lang), tr("un badge pour chaque joueur à {n} flocons ou plus ; le badge d’une étape remplace celui de la précédente", "a badge for each player with {n} snowflakes or more; the badge of a step replaces the one before", lang, n=game.PARTICIPANT_MIN)],
                      [tr("Remis", "Given", lang), tr("à la fin de l’événement, sur le total final", "at the end of the event, on the final total", lang)]]},
        "rule_clicks": {
            "what": tr("Le serveur n’accepte qu’un certain nombre de clics par seconde, ours compris.", "The server only accepts so many clicks a second, the bear’s included.", lang),
            "stats": [[tr("En temps normal", "Normally", lang), f"{game.MAX_CLICKS_PER_SECOND} /s", ""],
                      [tr("Pendant un bonus", "During a bonus", lang), f"{game.BONUS_CLICKS_PER_SECOND} /s", tr("flocon doré ou Frénésie", "golden snowflake or Frenzy", lang)],
                      [tr("Ours éveillé", "Bear awake", lang), f"{game.BEAR_CLICKS} /s", tr("pris sur la limite", "taken from the limit", lang)]],
            "notes": [[tr("Réserve", "Reserve", lang), tr("jusqu’à {n} s de clics non utilisés sont gardées, sauf quand l’ours remplit la limite", "up to {n} s of unused clicks are kept, except when the bear fills the limit", lang, n=game.CLICK_BUDGET_SECONDS)],
                      [tr("Compteur de clics", "Click counter", lang), tr("il compte les clics du joueur, jamais ceux de l’ours", "it counts the player’s clicks, never the bear’s", lang)]]},
        "rule_away": {
            "what": tr("Le village continue de produire quand la page est fermée.", "The village keeps producing while the page is closed.", lang),
            "stats": [],
            "notes": [[tr("Continue", "Goes on", lang), tr("la production de base, et l’ours jusqu’à ce qu’il s’endorme", "the basic production, and the bear until it falls asleep", lang)],
                      [tr("S’arrête", "Stops", lang), tr("flocon doré, cadeaux, boule de neige, Poussière d’étoiles, auréole et bal des glaces", "golden snowflake, gifts, snowball, Stardust, halo and ice ball", lang)],
                      [tr("Résumé au retour", "Summary on return", lang), tr("affiché après {n} min d’absence", "shown after {n} min away", lang, n=game.AWAY_MIN_SECONDS // 60)],
                      [tr("Temps de jeu", "Play time", lang), tr("compté seulement avec la page ouverte et affichée", "only counted with the page open and shown", lang)]]},
        "rule_end": {
            "what": tr("Le jeu s’arrête le 31 décembre à 23 h 59 (heure de Paris).", "The game stops on 31 December at 11:59 pm (Paris time).", lang),
            "stats": [],
            "notes": [[tr("Classement", "Ranking", lang), tr("sur le total récolté : acheter ne fait jamais perdre de places ; à égalité, le premier arrivé passe devant", "on the total collected: buying never costs places; on a tie, the first one there is ahead", lang)],
                      [tr("Participant", "Participant", lang), tr("{n} flocons ou plus", "{n} snowflakes or more", lang, n=game.PARTICIPANT_MIN)],
                      [tr("Podium", "Podium", lang), tr("un badge différent pour chacun des {n} premiers", "a different badge for each of the first {n}", lang, n=game.TOP)],
                      [tr("Objectif commun", "Shared goal", lang), tr("un badge de plus pour tous les participants s’il est atteint", "one more badge for every participant if it is reached", lang)]]},
    }
    names = {i["key"]: i["name"] for g in wiki_groups(lang) for i in g["items"]}
    return [{"key": key, "name": names[key], "done": False, "table": None, "owners": None, **page} for key, page in pages.items()]


def _effect(upgrade: tuple, level: int) -> float:
    """What the upgrade itself gives at this level, before every multiplier (the unit depends on its kind)."""
    kind, value = upgrade[6], upgrade[8]
    if level <= 0:
        return 0.0
    if kind in ("click", "auto"):
        return value * level * 2 ** (level / game.TIER_STEP)
    if kind == "auto_add":
        return game.added(upgrade[0], level)
    return value * level if kind == "click_rate" else value


def _level_rows(upgrade: tuple, levels: dict) -> list[dict]:
    """Every level of the upgrade: price and effect, then what it changes in a village with these levels."""
    key, out = upgrade[0], []
    before = game.rates({**levels, key: 0})
    for level in range(1, _highest(upgrade) + 1):
        after = game.rates({**levels, key: level})
        effect = _effect(upgrade, level)
        out.append({"level": level, "price": game.cost(key, level - 1), "spent": _spent(key)[level],
                    "effect": effect, "more": effect - _effect(upgrade, level - 1),
                    "rate": after[1], "rate_more": after[1] - before[1], "click": after[0], "click_more": after[0] - before[0],
                    "payback": _payback(levels, key, level),
                    "tier": game.tier(level, key) if upgrade[6] not in game.ONCE and game.tier(level, key) > game.tier(level - 1, key) else 0})
        before = after
    return out


def compute_wiki(lang: str, player_id: str) -> dict:
    """Every upgrade level by level, then the pages of the duos, events and rules (pages), worked out in the village of
    this player (unknown: an empty village)."""
    now = utc_now()
    players = _players(now, game.status(now) == "open")
    chosen = next((p for p in players if p["id"] == player_id), None)
    levels = chosen["levels"] if chosen else {}
    name = {u[0]: tr(u[1], u[2], lang) for u in game.UPGRADES}
    items = []
    for u in game.UPGRADES:
        key, need, soft = u[0], game.NEEDS.get(u[0]), game.SOFT_OF.get(u[0])
        items.append({
            "key": key, "name": name[key], "what": tr(u[3], u[4], lang), "kind": u[6], "max": _highest(u),
            "growth": game.GROWTH_OF.get(key, game.GROWTH), "soft": {"after": soft[0], "growth": soft[1]} if soft else None,
            "needs": {"name": name[need[0]], "level": need[1]} if need else None,
            "opens": [{"name": name[k], "level": n[1]} for k, n in game.NEEDS.items() if n[0] == key],
            "duos": [{"key": d[0], "name": tr(d[1], d[2], lang), "what": tr(d[3], d[4], lang), "level": dict(d[7])[key],
                      "with": [{"name": name[k], "level": level} for k, level in d[7] if k != key]} for d in game.DUOS if key in dict(d[7])],
            "level": levels.get(key, 0),
            "owners": [{"id": p["id"], "name": p["name"], "level": p["levels"][key]}
                       for p in sorted(players, key=lambda p: (-p["levels"].get(key, 0), p["rank"])) if key in p["levels"]],
            "levels": _level_rows(u, levels), "notes": _upgrade_notes(key, lang),
        })
    return {"player": chosen["id"] if chosen else "", "players": [{"id": p["id"], "name": p["name"], "rank": p["rank"], "owner": p["owner"]} for p in players],
            "items": items, "pages": _duo_pages(players, levels, name, lang) + _event_pages(levels, lang)}
