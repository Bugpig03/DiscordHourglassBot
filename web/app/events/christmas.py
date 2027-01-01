"""Le sablier enneigé (the snowy hourglass), Christmas 2026 clicker: click the snowy hourglass to collect snowflakes, buy upgrades, climb the ranking.

Members only (Discord login), from 21 to 31 December 2026 (Paris time). The server alone moves the figures:
- production per second runs from last_tick to now (also while the page is closed), never past the end;
- clicks come in batches and are accepted within a budget of MAX_CLICKS_PER_SECOND, BONUS_CLICKS_PER_SECOND during a bonus, the bear's
  clicks included (an auto-clicker gains almost nothing: the bear already does the same for everyone);
- prices and effects are computed here; the page only shows a prediction between two syncs.
The ranking is the total collected during the event (spending never costs places); ties go to who got there first.
When the event is over, award() hands out the badges (event_badges) when the admin of the game asks for it: 100 snowflakes or more, then the top 10 and the best player of each small game.
"""

import json
import logging
import math
import os
import random
import zlib
from datetime import datetime, timedelta

from app.background import start_periodic
from app.config import Config
from app.database import db, safe_rows, utc_now
from app.events import habits
from app.i18n import tr

log = logging.getLogger(__name__)

KEY = "sablier-enneige-2026"
# Paris time: 21/12 00:00 to 31/12 23:59:59 (UTC+1 in winter). The environment variables are for local tests only.
START = datetime(2026, 12, 20, 23, 0, 0)
END = datetime(2026, 12, 31, 22, 59, 59)
LETTERS = datetime(2026, 12, 28, 8, 0, 0)  # Santa's letters reach everybody (9:00 in Paris): nothing shows before, no village stands still
PARTICIPANT_MIN = 100  # snowflakes collected to earn the participant badge
TOP = 10  # places that earn their own badge
MAX_CLICKS_PER_SECOND = 10
BONUS_CLICKS_PER_SECOND = 20  # while a golden snowflake or a click multiplier runs
PODIUM = 3  # places kept for who never cheated
# The pact with Santa of the players marked by the admin (app/events/elves.py), by level: % of the snowflakes he takes,
# % off everything the village makes until the end
PACTS = {1: (30, 15), 2: (50, 25), 3: (75, 40)}
PACT = "pact"  # the second figure, kept with the upgrade levels like RARE_EMOJI once it is signed
FROZEN = 100   # the same, as long as the letter was not read: the village makes nothing
CLICK_BUDGET_SECONDS = 30  # unused click allowance kept at most (a pause does not stack thousands of clicks)
MAX_CLICKS_PER_SYNC = 2000
# Golden snowflake: the server decides when one falls (every 4 to 12 minutes for a member on the page), it can be
# caught for GOLDEN_WINDOW seconds and triples everything (clicks and production) for BOOST_SECONDS. A script can
# only catch it as often as an attentive player.
GOLDEN_FIRST = (60, 240)
GOLDEN_EVERY = (240, 720)
GOLDEN_WINDOW = 15
BOOST_SECONDS = 60
BOOST = 3
# Santa's gift: the server decides when he drops one ("Ho ho ho!"); it stays on the ground about a minute and is
# opened with a click. The next one is planned after a gift opened, or sooner after one missed (page closed).
GIFT_FIRST = (120, 420)
GIFT_EVERY = (900, 1800)
GIFT_RETRY = (240, 900)
GIFT_WINDOW = 75  # the sleigh, the fall and a minute on the ground
# What a gift holds: chance in %, kind, value
#   minutes: of the member's production, with the bonuses that last (shared_x); clicks: each click x this for BOOST_SECONDS
#   shared: minutes for the member and for every player online (each one of their own production), told in the chat
#   emoji: the golden reindeer of the chat, only found here; once owned, a gift of GIFT_AGAIN minutes instead
GIFT_JACKPOT = 10
GIFT_AGAIN = 3
GIFTS = ((35, "minutes", 1), (25, "minutes", 3), (15, "clicks", 5), (10, "shared", 1), (7, "minutes", 5),
         (5, "minutes", GIFT_JACKPOT), (3, "emoji", 0))
FRENZY_WORTH = 0.1  # seconds of production (counted like the gifts: shared_x) each hand-made click brings on top while clicks are multiplied
GIFT_SHOW = 7  # seconds the page takes to open the gift: added to the click multiplier, so that none of it is lost
# The Christmas bear: clicks for the member, page open or closed, until it falls asleep and has to be woken up. Its
# clicks fill the limit alone: awake, the member's own clicks only count during a bonus, when the limit is higher
BEAR_CLICKS = MAX_CLICKS_PER_SECOND
BEAR_SECONDS = 8 * 3600
# Christmas morning: a big tree in the village with five gifts at its foot, opened one after the other. The same for
# everybody, and nothing worth more in the evening: the bonuses run until midnight. From 9:00 to midnight on 25 December
# (Paris time); the environment variables are for local tests only
#   more_gifts: Santa's gifts come TREE_MORE times as often; more_golden: the golden snowflakes too; longer_golden: their
#   boost lasts TREE_MORE times as long; santa, kiss: a chat emoji never given again (the kiss comes with a joke)
TREE_START = datetime(2026, 12, 25, 8, 0, 0)
TREE_END = datetime(2026, 12, 25, 23, 0, 0)
TREE_GIFTS = ("more_gifts", "more_golden", "longer_golden", "santa", "kiss")
TREE_MORE = 1.5
TREE_KEY = "tree"  # gifts opened by the member, kept with the upgrade levels like RARE_EMOJI
TREE_EMOJI = ("santa", "kiss")  # kept the same way, under the name of their gift
# How the member plays, for the figures of the admin page only: seconds played on each kind of device, and potato mode
# as it was last time (1 / 0). Kept the same way
ON_MOBILE, ON_PC, POTATO = "on_mobile", "on_pc", "potato"
HONEY_EMOJI = "honey_pot"  # the same, for whoever played the honey rush once
RARE_EMOJI = "rare_deer"  # kept with the upgrade levels of the member (1: found); the rules of the game ignore it

# Secret duos: two upgrades at these levels unlock an effect and a chat emoji. The shop only tells what the member
# found: duos() never sends the name or the upgrades of the others.
#   key, name fr, en, what it does fr, en, hint once half is found fr, en, the two upgrades and their level
SNOWBALL_EVERY = 30   # seconds between two giant snowballs, whatever the clicks (an auto-clicker gains nothing)
SNOWBALL_SECONDS = 2  # of production in each
# Page closed, the bear keeps throwing them while it is awake: counted as this share of the production, seen or not
SNOWBALL_SHARE = SNOWBALL_SECONDS / SNOWBALL_EVERY
FACTORY_BONUS = 0.03
FOREST_BOOST = 5      # the golden snowflake instead of BOOST
STAR_GIFTS = 2        # gifts this many times as often
STAR_HOURS = (20, 24)  # Paris time, every evening: more production for who is there to see the stars (page open)
STAR_BONUS = 0.2
# The letter from Santa to who never cheated (elves.read): their village makes more for a day from its opening, page closed too
NICE_BONUS, NICE_HOURS = 0.2, 24
# The honey rush (js/pages/event_honey.js): once an hour, the bear goes and gets honey. With the pot brought
# back, each click of the bear adds a share of a second of production, bonuses included, for HONEY_SECONDS, page closed too. The game runs in the page: the server starts it, checks how long
# it lasted and caps the pot, and the best pot a script could claim is worth no more than the one of a good player
HONEY_EVERY = 3600     # seconds between the starts of two games
HONEY_PLAY = 30        # length of a game
HONEY_LATE = 900       # a game not finished by then is lost (a phone call pauses it)
HONEY_SECONDS = 1800
# Share of the production per click of the bear: from the first figure (nothing brought back, or left early) to the second one,
# reached at HONEY_FULL, in a straight line
HONEY_X, HONEY_FULL = (0.0025, 0.015), 700
HONEY_MOST = 2000      # no game holds more
# The New Year update: from PARTY_START to the end of the event, all the villages make PARTY_BONUS more, bear included
PARTY_START = datetime(2026, 12, 29, 8, 0, 0)  # 9:00 in Paris; nothing of the update shows before
PARTY_BONUS = 0.27
# The New Year sled (js/pages/event_sled.js): every 75 minutes, a game brings fireworks back. The village fires one every
# SLED_SHOT seconds, and all it makes, the other bonuses included, is worth SLED_BONUS more until the last one, page closed too. Same rules as the honey:
# the server starts the game, checks how long it lasted, and caps what a script could claim to what a player can do
SLED_EVERY = 4500
SLED_PLAY = 30
SLED_LATE = 900
SLED_SHOT = 10
SLED_BONUS = 0.2
SLED_FULL = 180        # fireworks fired at most: 30 minutes, a perfect game
# The treasures of the chest (every emoji of the chat the member has, and the letter from Santa) get dirty with time: each
# hour, a spotless one has SHINE_CHANCE to start, then takes SHINE_DIRTY seconds to be all dirty. When it starts is drawn as soon
# as it is clean, so that the ranking can count with the page closed. All spotless, the village makes SHINE_BONUS more; else a
# share of it, the mean of how clean they are. From PARTY_START too
SHINE_BONUS = 0.15
SHINE_CHANCE, SHINE_DIRTY = 0.12, 6 * 3600
SLED_EMOJI = "firework"  # like HONEY_EMOJI, for whoever played the sled once
SLED_MOST = 300        # no slope holds more
# The divine bells: from BELL_START, a parcel from Santa waits for each player. Once opened, its bell stays in every village:
# each one makes BELL_BONUS more for all the players, until the end, page closed too. Only for who played BELL_AFTER seconds:
# a second account opened just for its bell is worth less than the time it takes
BELL_START = datetime(2026, 12, 29, 17, 0, 0)  # 18:00 in Paris; nothing tells about it before
BELL_BONUS = 0.1
BELL_AFTER = 600
BELL_EMOJI = "divine_bell"  # like HONEY_EMOJI, for whoever opened the parcel
# The lively village: from LIVELY_START, all a village makes, the other bonuses included, is worth LIVELY_BONUS more until
# LIVELY_SECONDS after the last visit of its player (last_tick), then the usual production again. Added to the fireworks of the sled
LIVELY_START = datetime(2026, 12, 30, 17, 30, 0)  # 18:30 in Paris; nothing made before counts, and nothing tells about it before
LIVELY_BONUS = 0.25
LIVELY_SECONDS = 12 * 3600
# The last day: from EVE_START to the end, Santa adds EVE_BONUS to the bonus of the New Year, and the small games can be played as
# often as wanted for the record only (free_game)
EVE_START = datetime(2026, 12, 31, 8, 0, 0)  # 9:00 in Paris; nothing tells about it before
EVE_BONUS = 0.27
YEAR_LETTER = "year_letter"  # the last letter from Santa, a treasure once opened: kept with the levels like HONEY_EMOJI
LONGER = 1.25          # every temporary effect lasts this many times as long (the two hourglasses)
BALL_EVERY = 120       # the ice ball: every two minutes of the clock, the production doubles for BALL_SECONDS (page open)
BALL_SECONDS = 10
BALL_BONUS = 1
# The halo: now and then, one producing upgrade of the member, taken at random, makes twice as much for HALO_SECONDS (page
# open). Its time and its upgrade are kept with the levels, like RARE_EMOJI; the next one is planned once it is over
HALO_SECONDS = 60
HALO_FIRST = (20, 60)
HALO_EVERY = (180, 300)
HALO_AT, HALO_KEY = "halo_at", "halo_key"
DUOS = (
    ("duo_snowball", "Bataille de boules de neige", "Snowball fight",
     "Toutes les 30 s, un clic (de toi ou de l’ours) lance une boule de neige géante : tu gagnes d’un coup 2 secondes de ta production",
     "Every 30 s, a click (yours or the bear’s) throws a giant snowball: you get 2 seconds of your production at once",
     "Des mains, de la neige… il ne manque que la bagarre.", "Hands, snow… all that is missing is the fight.",
     (("mittens", 100), ("snowman", 100))),
    ("duo_factory", "La Fabrique", "The toy factory", "+3 % de production", "+3% production",
     "Un artisan sans établi, un établi sans artisan…", "A craftsman without a bench, a bench without a craftsman…",
     (("elf", 100), ("workshop", 100))),
    ("duo_forest", "La Forêt magique", "The magic forest", "Le flocon doré donne ×5 au lieu de ×3", "The golden snowflake gives ×5 instead of ×3",
     "Quand la lumière du ciel touche les branches…", "When the light of the sky touches the branches…",
     (("fir_tree", 100), ("aurora", 100))),
    ("duo_star", "La Bonne Étoile", "The lucky star", "Le Père Noël lâche des cadeaux deux fois plus souvent", "Santa drops gifts twice as often",
     "Le voyageur de la nuit suit toujours la même lumière…", "The night traveller always follows the same light…",
     (("sleigh", 100), ("north_star", 75))),
    ("duo_stardust", "Poussière d’étoiles", "Stardust", "De 20 h à minuit (heure de Paris), +20 % de production tant que le jeu est ouvert",
     "From 8 pm to midnight (Paris time), +20% production while the game is open",
     "L’une passe, l’autre reste… lève les yeux le soir.", "One passes, the other stays… look up in the evening.",
     (("comet", 75), ("north_star", 100))),
    # The end of the game: both upgrades at their highest level. These ones stay out of the list until the member opened both upgrades (duos)
    ("duo_time", "Le Temps suspendu", "Time stands still", "Tous les effets temporaires durent 25 % plus longtemps (flocon doré, Frénésie, ours…)",
     "Every temporary effect lasts 25% longer (golden snowflake, Frenzy, bear…)",
     "Un sablier, c’est bien. Deux, c’est du temps en plus.", "One hourglass is good. Two is extra time.",
     (("sky_hourglass", 15), ("cosmic_hourglass", 5))),
    ("duo_halo", "Les Auréoles", "The halos", "Toutes les 4 à 6 min, une amélioration au hasard reçoit une auréole : sa production double pendant 60 s (jeu ouvert)",
     "Every 4 to 6 min, a random upgrade gets a halo: its production doubles for 60 s (game open)",
     "Ces deux-là prêtent volontiers leur auréole.", "These two gladly lend their halo.",
     (("divine_elf", 5), ("divine_snowman", 5))),
    ("duo_ball", "Le Bal des glaces", "The ice ball", "Toutes les 2 min, le Roi et la Reine dansent 10 s : la production double pendant la danse (jeu ouvert)",
     "Every 2 min, the King and the Queen dance for 10 s: the production doubles during the dance (game open)",
     "Deux couronnes, une seule danse.", "Two crowns, a single dance.",
     (("ice_queen", 5), ("ice_king", 5))),
)

# key, label fr, label en, what it does fr, en, pixel icon, kind, base cost, value
#   click: +value per click and level; auto: +value per second and level (repeatable, price x GROWTH each time)
#   click_mult / auto_mult: clicks or production x value (bought once); click_share: each click also gives
#   value x the production per second (bought once)
#   click_rate: each click also gives value x the production per second of the celestial hourglass alone (multipliers
#   included, auto_add left out) and per level (repeatable, no tier boost): a producer added later never raises the clicks
#   auto_add: +value per second for the first level, then ADD_STEP times more for each level (repeatable, no tier boost), left
#   out of the auto_mult; never the clicks, not even through the gloves
#   helper: the bear (bought once), value clicks per second while it is awake
UPGRADES = [
    ("mittens", "Moufles", "Mittens", "+1 flocon par clic", "+1 snowflake per click", "mitten", "click", 20, 1),
    ("snowman", "Bonhomme de neige", "Snowman", "+0,2 flocon par seconde", "+0.2 snowflake per second", "snowman", "auto", 15, 0.2),
    ("elf", "Lutin du sablier", "Hourglass elf", "+2 flocons par seconde", "+2 snowflakes per second", "elf", "auto", 120, 2),
    ("hot_chocolate", "Chocolat chaud", "Hot chocolate", "Clics x2", "Clicks x2", "mug", "click_mult", 400, 2),
    ("sleigh", "Traîneau", "Sleigh", "+10 flocons par seconde", "+10 snowflakes per second", "sleigh", "auto", 1_300, 10),
    ("bells", "Grelots", "Sleigh bells", "Production x2", "Production x2", "bell", "auto_mult", 6_000, 2),
    ("fir_tree", "Sapin enneigé", "Snowy fir", "+50 flocons par seconde", "+50 snowflakes per second", "tree", "auto", 14_000, 50),
    ("scarf", "Écharpe tricotée", "Knitted scarf", "Clics x2", "Clicks x2", "scarf", "click_mult", 40_000, 2),
    ("frost_gloves", "Gants de givre", "Frost gloves", "Chaque clic rapporte aussi 1 % de la production par seconde",
     "Each click also gives 1% of the production per second", "snowflake", "click_share", 120_000, 0.01),
    ("workshop", "Atelier de Noël", "Christmas workshop", "+260 flocons par seconde", "+260 snowflakes per second", "home", "auto", 150_000, 260),
    ("garlands", "Guirlandes", "Garlands", "Production x2", "Production x2", "garland", "auto_mult", 600_000, 2),
    ("aurora", "Aurore boréale", "Northern lights", "+1 400 flocons par seconde", "+1,400 snowflakes per second", "aurora", "auto", 1_600_000, 1_400),
    ("north_star", "Étoile polaire", "North star", "+7 800 flocons par seconde", "+7,800 snowflakes per second", "star", "auto", 20_000_000, 7_800),
    # Added on the first evening (the first players reached the north star within an hour): a long goal for the
    # whole event, with its own much steeper price (GROWTH_OF); the upgrades above keep their balance
    ("comet", "Comète de Noël", "Christmas comet", "+60 000 flocons par seconde", "+60,000 snowflakes per second", "comet", "auto", 3_000_000_000, 60_000),
    # Added with the smooth tiers (web 3.61.0): a second long goal once the village is complete
    ("sky_hourglass", "Sablier céleste", "Celestial hourglass", "+5 000 000 flocons par seconde", "+5,000,000 snowflakes per second",
     "hourglass", "auto", 2_000_000_000_000, 5_000_000),
    # End of the game: opened by the level of another upgrade (NEEDS), not by the snowflakes, and few levels
    # (MAX_OF). The gloves reward clicking, from a price above the celestial hourglass: +0.14 % of the production of
    # that hourglass per level at each click (about 0.1 % of the whole production when they are bought)
    ("santa_gloves", "Gants du Père Noël", "Santa's gloves", "+0,14 % de la production du Sablier céleste par clic, ceux de l’ours compris",
     "+0.14% of the Celestial hourglass’s production per click, the bear’s included", "mitten", "click_rate", 2_500_000_000_000, 0.0014),
    # From here on, one rule: a fixed production; each level adds ADD_STEP times what the one before adds and costs
    # 28 % more (GROWTH_OF); the first level of an upgrade adds 3 times what the last level of the one before
    # adds, for 3 times its price (rounded): a wait before each new upgrade
    ("cosmic_hourglass", "Sablier cosmique", "Cosmic hourglass", "+55 000 000 flocons par seconde", "+55,000,000 snowflakes per second",
     "hourglass", "auto_add", 6_000_000_000_000, 55_000_000),
    ("winter_heart", "Cœur de l’Hiver", "Heart of winter", "+403 000 000 flocons par seconde", "+403,000,000 snowflakes per second",
     "heart", "auto_add", 48_300_000_000_000, 403_000_000),
    ("divine_elf", "Lutin divin", "Divine elf", "+2 950 000 000 flocons par seconde", "+2,950,000,000 snowflakes per second",
     "elf", "auto_add", 389_000_000_000_000, 2_950_000_000),
    # The last four, each opened by the first level of the one before: a very long goal, for the first players only
    ("divine_snowman", "Bonhomme de neige divin", "Divine snowman", "+21 600 000 000 flocons par seconde", "+21,600,000,000 snowflakes per second",
     "snowman", "auto_add", 3_130_000_000_000_000, 21_600_000_000),
    ("reindeer", "Renne", "Reindeer", "+158 000 000 000 flocons par seconde", "+158,000,000,000 snowflakes per second",
     "star", "auto_add", 25_200_000_000_000_000, 158_000_000_000),
    ("ice_queen", "Reine des glaces", "Ice queen", "+1 160 000 000 000 flocons par seconde", "+1,160,000,000,000 snowflakes per second",
     "crown", "auto_add", 203_000_000_000_000_000, 1_160_000_000_000),
    ("ice_king", "Roi des glaces", "Ice king", "+8 500 000 000 000 flocons par seconde", "+8,500,000,000,000 snowflakes per second",
     "swords", "auto_add", 1_630_000_000_000_000_000, 8_500_000_000_000),
    ("bear", "Ours de Noël", "Christmas bear", "Clique 10 fois par seconde pendant 8 h, même page fermée. Réveille-le quand il dort !",
     "Clicks 10 times a second for 8 h, even with the page closed. Wake it up when it sleeps!", "bear", "helper", 10_000_000, BEAR_CLICKS),
    ("fireplace", "Feu de cheminée", "Fireplace", "Production x3", "Production x3", "flame", "auto_mult", 60_000_000, 3),
]
GROWTH = 1.1375
# Past this level, the price climbs by this much only: the comet stays within reach up to the level of its duo
SOFT_OF = {"comet": (25, 1.05)}
GROWTH_OF = {"comet": 1.3, "sky_hourglass": 1.35, "santa_gloves": 1.15, "cosmic_hourglass": 1.28, "winter_heart": 1.28, "divine_elf": 1.28,
             "divine_snowman": 1.28, "reindeer": 1.28, "ice_queen": 1.28, "ice_king": 1.28}  # price x this at each level instead of GROWTH
ADD_STEP = 1.25  # each level of an auto_add upgrade makes this many times what the level before makes
CLICK_RATE_OF = "sky_hourglass"  # the only production that Santa's gloves count
NO_CLICK_SHARE = ("comet", "sky_hourglass")  # its production is left out of the frost gloves (it never raises the clicks)
MAX_LEVEL = 100
MAX_OF = {"sky_hourglass": 15, "santa_gloves": 10, "cosmic_hourglass": 5, "winter_heart": 5, "divine_elf": 5,
          "divine_snowman": 5, "reindeer": 5, "ice_queen": 5, "ice_king": 5}  # highest level, when it is not MAX_LEVEL
# Level of another upgrade that opens it
NEEDS = {"santa_gloves": ("sky_hourglass", 3), "cosmic_hourglass": ("sky_hourglass", 5), "winter_heart": ("cosmic_hourglass", 2),
         "divine_elf": ("winter_heart", 2), "divine_snowman": ("divine_elf", 1), "reindeer": ("divine_snowman", 1),
         "ice_queen": ("reindeer", 1), "ice_king": ("ice_queen", 1)}
# Tiers of a repeatable upgrade: new look in the village and the shop. Its effect doubles every 25 levels, spread
# over the levels (x2^(level/25), +2.8 % a level) instead of a jump at each tier: never less than the old steps
TIER_LEVELS = (25, 50, 75, 100)
TIER_STEP = 25
# "While you were away": shown when the village produced alone for at least this long
AWAY_MIN_SECONDS = 300
# Shared goal: the snowflakes collected by all the players together; reached at the end, every participant gets a badge
COMMUNITY_GOAL = 1e15
# Second step, a secret: nothing in the page tells it before the first one is reached; its badge replaces the first one
COMMUNITY_GOAL_2 = 1e16
# Third step, kept secret the same way until the second one is reached
COMMUNITY_GOAL_3 = 1e17
# Fourth step, the same again: added on 30 December, once the third one was reached
COMMUNITY_GOAL_4 = 1e18
BY_KEY = {u[0]: u for u in UPGRADES}
ONCE = ("click_mult", "auto_mult", "click_share", "helper")


def _env_time(name: str, default: datetime) -> datetime:
    value = os.environ.get(name)
    try:
        return datetime.fromisoformat(value) if value else default
    except ValueError:
        return default


def start() -> datetime:
    return _env_time("EVENT_SABLIER_START", START)


def end() -> datetime:
    return _env_time("EVENT_SABLIER_END", END)


def letters_at() -> datetime:
    return _env_time("EVENT_LETTERS_AT", LETTERS)


def letters_out(now: datetime | None = None) -> bool:
    return (now or utc_now()) >= letters_at()


def party_at() -> datetime:
    return _env_time("EVENT_PARTY_AT", PARTY_START)


def party(now: datetime | None = None) -> bool:
    """The New Year update is there: its bonus, and the sled."""
    now = now or utc_now()
    return now >= party_at() and status(now) == "open"


def bell_at() -> datetime:
    return _env_time("EVENT_BELL_AT", BELL_START)


def lively_at() -> datetime:
    return _env_time("EVENT_LIVELY_AT", LIVELY_START)


def eve_at() -> datetime:
    return _env_time("EVENT_EVE_AT", EVE_START)


def eve(now: datetime | None = None) -> bool:
    """The last day: more of the New Year bonus, and small games without any wait."""
    now = now or utc_now()
    return now >= eve_at() and status(now) == "open"


def year_bonus(now: datetime) -> float:
    """The bonus of the New Year at this moment. As in _SHARED_NOW."""
    return (PARTY_BONUS + (EVE_BONUS if now >= eve_at() else 0.0)) if party(now) else 0.0


def lively_left(seen: datetime, now: datetime) -> float:
    """Seconds left of the lively village, for a player last seen at this moment (0: over, or not there yet)."""
    return max(0.0, (min(end(), seen + timedelta(seconds=LIVELY_SECONDS)) - now).total_seconds()) if now >= lively_at() else 0.0


def bells_out(now: datetime | None = None) -> bool:
    """The parcels of Santa have arrived (still true once the event is over: the bells stay)."""
    return (now or utc_now()) >= bell_at()


def status(now: datetime | None = None) -> str:
    """before, open or closed."""
    now = now or utc_now()
    return "before" if now < start() else "open" if now <= end() else "closed"


def tree_left(now: datetime | None = None) -> float:
    """Seconds before the big tree of 25 December goes away (0: not there)."""
    now = now or utc_now()
    first, last = _env_time("EVENT_TREE_START", TREE_START), _env_time("EVENT_TREE_END", TREE_END)
    return (last - now).total_seconds() if first <= now < last and status(now) == "open" else 0.0


def tree_x(levels: dict, kind: str, now: datetime | None = None) -> float:
    """TREE_MORE when the member opened this gift of the big tree and it is still there, else 1."""
    return TREE_MORE if int(levels.get(TREE_KEY, 0)) > TREE_GIFTS.index(kind) and tree_left(now) else 1.0


def season(now: datetime | None = None) -> bool:
    """Christmas look of the whole site (falling snow, hat on the logo): every year from 1 December to 6 January."""
    now = now or utc_now()
    return now.month == 12 or (now.month == 1 and now.day <= 6)


def visible(now: datetime | None = None) -> bool:
    """The Tools menu shows the event a week before it opens (countdown) and three weeks after (results)."""
    now = now or utc_now()
    return start() - timedelta(days=7) <= now <= end() + timedelta(days=21)


# ------------------------------------------------------------------------------------------- rules of the game

def cost(key: str, level: int) -> float | None:
    """Price of the next level of an upgrade (None: bought once and owned, or level 100 reached)."""
    u = BY_KEY[key]
    if u[6] in ONCE:
        return None if level >= 1 else float(u[7])
    if level >= max_level(key):
        return None
    growth, (soft, slow) = GROWTH_OF.get(key, GROWTH), SOFT_OF.get(key, (MAX_LEVEL, 1.0))
    steep = min(level, soft - 1)
    return float(math.ceil(u[7] * growth ** steep * slow ** (level - steep)))


def max_level(key: str) -> int:
    return MAX_OF.get(key, MAX_LEVEL)


def is_open(key: str, levels: dict) -> bool:
    """Whether these levels open the upgrade (NEEDS); one already bought stays open."""
    need = NEEDS.get(key)
    return not need or int(levels.get(key, 0)) > 0 or int(levels.get(need[0], 0)) >= need[1]


def tier(level: int, key: str = "") -> int:
    """0 to 4: how many of the tiers 25, 50, 75 and 100 the level has reached (in % of its highest level, for an
    upgrade that stops before level 100)."""
    return sum(1 for t in TIER_LEVELS if level * MAX_LEVEL >= t * max_level(key))


def duos_found(levels: dict) -> set[str]:
    return {d[0] for d in DUOS if all(int(levels.get(key, 0)) >= level for key, level in d[7])}


def duos(levels: dict, lang: str) -> list[dict]:
    """The secret duos as the member may see them: the upgrades that reached their level, a hint once half is found,
    the name and the effect only when both are there. A duo with an upgrade still closed (NEEDS) is not in the list."""
    found, out = duos_found(levels), []
    for key, name_fr, name_en, what_fr, what_en, hint_fr, hint_en, pair in DUOS:
        if not all(is_open(k, levels) for k, _level in pair):
            continue
        have = [k for k, level in pair if int(levels.get(k, 0)) >= level]
        duo = {"have": have, "found": key in found}
        if duo["found"]:
            duo.update(key=key, name=tr(name_fr, name_en, lang), what=tr(what_fr, what_en, lang))
        elif have:
            duo["hint"] = tr(hint_fr, hint_en, lang)
        out.append(duo)
    return out


def longer(levels: dict, seconds: float) -> float:
    """How long a temporary effect of this many seconds lasts for the member."""
    return seconds * LONGER if "duo_time" in duos_found(levels) else seconds


def golden_seconds(levels: dict, now: datetime | None = None) -> float:
    """How long the boost of a golden snowflake lasts. Without now: the longest it may have been for the member, to
    count one already running (what came before it is never counted: catching it brings last_tick to its start)."""
    opened = int(levels.get(TREE_KEY, 0)) > TREE_GIFTS.index("longer_golden")
    return longer(levels, BOOST_SECONDS) * ((TREE_MORE if opened else 1.0) if now is None else tree_x(levels, "longer_golden", now))


def _clock(now: datetime) -> float:
    """Unix time of this moment (UTC, without its time zone)."""
    return (now - datetime(1970, 1, 1)).total_seconds()


def ball_left(levels: dict, now: datetime) -> float:
    """Seconds left of the ice ball, for who found its duo (0: not now)."""
    return max(0.0, longer(levels, BALL_SECONDS) - _clock(now) % BALL_EVERY) if "duo_ball" in duos_found(levels) else 0.0


def ball_seconds(levels: dict, since: datetime, until: datetime) -> float:
    """Seconds of the ice ball between these two moments."""
    if "duo_ball" not in duos_found(levels) or until <= since:
        return 0.0
    lasts = longer(levels, BALL_SECONDS)
    danced = [t // BALL_EVERY * lasts + min(lasts, t % BALL_EVERY) for t in (_clock(since), _clock(until))]
    return danced[1] - danced[0]


def halo_span(levels: dict) -> tuple[float, float]:
    """Start and end (Unix time) of the halo planned for the member (0, 0: duo not found)."""
    at = levels.get(HALO_AT)
    return (at, at + longer(levels, HALO_SECONDS)) if at and "duo_halo" in duos_found(levels) else (0.0, 0.0)


def halo_left(levels: dict, now: datetime) -> float:
    """Seconds left of the halo (0: not now)."""
    first, last = halo_span(levels)
    return last - _clock(now) if first <= _clock(now) < last else 0.0


def halo_rate(levels: dict) -> float:
    """What the upgrade with the halo makes a second: its share of the production, as its tooltip shows it."""
    return rates(levels)[1] - rates({**levels, levels.get(HALO_KEY, ""): 0})[1]


def _plan_halo(levels: dict, now: datetime) -> None:
    """The next halo, once the last one is over: its moment and its upgrade."""
    if "duo_halo" not in duos_found(levels) or _clock(now) < halo_span(levels)[1]:
        return
    levels[HALO_AT] = round(_clock(now) + random.uniform(*(HALO_EVERY if levels.get(HALO_AT) else HALO_FIRST)))
    levels[HALO_KEY] = random.choice([u[0] for u in UPGRADES if u[6] in ("auto", "auto_add") and int(levels.get(u[0], 0)) > 0])


def star_window(now: datetime) -> tuple[datetime, datetime]:
    """Start and end of the evening of the stars on this Paris day (UTC+1 during the event)."""
    paris = now + timedelta(hours=1)
    day = datetime(paris.year, paris.month, paris.day) - timedelta(hours=1)
    return day + timedelta(hours=STAR_HOURS[0]), day + timedelta(hours=STAR_HOURS[1])


def star_left(levels: dict, now: datetime) -> float:
    """Seconds left of the evening of the stars, for who found its duo (0: not now)."""
    first, last = star_window(now)
    return (last - now).total_seconds() if first <= now < last and "duo_stardust" in duos_found(levels) else 0.0


def added(key: str, level: int) -> float:
    """What an auto_add upgrade makes a second at this level: the sum of its levels, each one ADD_STEP times the one before."""
    return BY_KEY[key][8] * (ADD_STEP ** level - 1) / (ADD_STEP - 1) if level > 0 else 0.0


def rates(levels: dict) -> tuple[float, float]:
    """(snowflakes per click, snowflakes per second) for these upgrade levels."""
    per_click, per_second, click_mult, auto_mult, share = 1.0, 0.0, 1.0, 1.0, 0.0
    late = 0.0  # the auto_add upgrades: they raise the production alone, never the clicks
    click_rate = rated = 0.0  # rated: production Santa's gloves count
    unshared = 0.0  # production of the upgrades the frost gloves leave out
    for key, level in levels.items():
        u = BY_KEY.get(key)
        if not u or level <= 0:
            continue
        kind, value = u[6], u[8]
        boost = 2 ** (min(level, MAX_LEVEL) / TIER_STEP)  # x2 every 25 levels, a little at each level
        if kind == "click":
            per_click += value * level * boost
        elif kind == "auto":
            per_second += value * level * boost
            if key in NO_CLICK_SHARE:
                unshared += value * level * boost
            if key == CLICK_RATE_OF:
                rated = value * level * boost
        elif kind == "click_mult":
            click_mult *= value
        elif kind == "auto_mult":
            auto_mult *= value
        elif kind == "click_share":
            share += value
        elif kind == "click_rate":
            click_rate += value * level
        elif kind == "auto_add":
            late += added(key, level)
    if "duo_factory" in duos_found(levels):
        auto_mult *= 1 + FACTORY_BONUS
        late *= 1 + FACTORY_BONUS
    per_second *= auto_mult
    left = 1 - levels.get(PACT, 0) / 100
    return (per_click * click_mult + share * (per_second - unshared * auto_mult) + click_rate * rated * auto_mult) * left, (per_second + late) * left


def mark_state(level: int | None, signed, broken, forgiven=None) -> str:
    """State of a marked player: old (before the pact existed: set apart at the end only), naughty, signed, forgiven or broken."""
    return "broken" if broken else "forgiven" if signed and forgiven else "signed" if signed else "naughty" if level else "old"


def terms(level: int, malus: int | None) -> tuple[int, int]:
    """(share taken, production cut) of a pact, in percent: those of the level, unless the admin set another cut for this player."""
    take, usual = PACTS[level]
    return take, usual if malus is None else malus


def _mark(user_id: int) -> dict | None:
    """The mark of the player, as the page tells them. None: no mark, or an old one, which nobody is told about."""
    row = db.execute_sql("SELECT level, signed_at, broken_at, denied_at, seen, read_at, malus, forgiven_at FROM event_marks WHERE event_key = %s AND user_id = %s", (KEY, user_id)).fetchone()
    if not row or not row[0]:
        return None
    take, malus = terms(row[0], row[6])
    forgiven = mark_state(*row[:3], row[7]) == "forgiven"  # they keep the letter they signed, without the production cut
    return {"state": mark_state(*row[:3]), "forgiven": forgiven, "level": row[0], "take": take, "malus": 0 if forgiven else malus, "denied": bool(row[3]), "seen": row[4], "read": bool(row[5])}


def _letter(user_id: int, game: dict, now: datetime) -> dict | None:
    """The letter from Santa this player gets: about their mark, else the congratulations. None: too early, or a mark
    nobody was told about yet."""
    if not letters_out(now):
        return None
    if game["mark"]:
        return game["mark"]
    if not game["nice_until"] and (game["total"] < PARTICIPANT_MIN or db.execute_sql(
            "SELECT 1 FROM event_marks WHERE event_key = %s AND user_id = %s", (KEY, user_id)).fetchone()):
        return None
    return {"state": "nice", "read": bool(game["nice_until"]), "bonus": round(NICE_BONUS * 100), "hours": NICE_HOURS, "left": nice_left(game, now)}


def nice_left(game: dict, now: datetime) -> float:
    """Seconds left of the bonus of the congratulations (0: not opened yet, or over)."""
    return max(0.0, (min(end(), game["nice_until"]) - now).total_seconds()) if game.get("nice_until") else 0.0


def naughty(game: dict) -> bool:
    """Marked, and no pact running: nothing but coal in the golden snowflakes and the gifts."""
    return bool(game.get("mark")) and game["mark"]["state"] != "signed"


# ------------------------------------------------------------------------------------------- one member's game

_COLUMNS = "flakes, total, clicks, upgrades, last_tick, click_budget_at, total_at, golden_at, boost_until, play_seconds, boost_x, gift_at, snowball_at, click_until, bear_until, nice_until, honey_at, honey_open, honey_until, honey_x, honey_best, sled_at, sled_open, sled_until, sled_best, shine"
# Play time: the open page talks to the server at least every 30 seconds (more often when clicking), so a gap of
# at most PLAY_GAP_SECONDS between two requests is time spent playing; a longer one means the page was closed or hidden
PLAY_GAP_SECONDS = 45


def _load(user_id: int, now: datetime, lock: bool) -> dict:
    """The member's game (created on first visit), with the production since the last tick already added."""
    row = db.execute_sql(f"SELECT {_COLUMNS} FROM event_players WHERE event_key = %s AND user_id = %s{' FOR UPDATE' if lock else ''}",
                         (KEY, user_id)).fetchone()
    if row is None:
        first = max(min(now, end()), start())
        db.execute_sql("INSERT INTO event_players (event_key, user_id, last_tick, click_budget_at, total_at) VALUES (%s, %s, %s, %s, %s) "
                       "ON CONFLICT DO NOTHING", (KEY, user_id, first, first - timedelta(seconds=2), first))
        row = db.execute_sql(f"SELECT {_COLUMNS} FROM event_players WHERE event_key = %s AND user_id = %s{' FOR UPDATE' if lock else ''}",
                             (KEY, user_id)).fetchone()
    upgrades = row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")
    game = {"flakes": float(row[0]), "total": float(row[1]), "clicks": int(row[2]), "upgrades": upgrades,
            "last_tick": row[4], "click_budget_at": row[5], "total_at": row[6], "golden_at": row[7], "boost_until": row[8],
            "play_seconds": float(row[9] or 0), "boost_x": float(row[10] or BOOST), "gift_at": row[11], "snowball_at": row[12], "click_until": row[13],
            "bear_until": row[14], "nice_until": row[15], "honey_at": row[16], "honey_open": bool(row[17]), "honey_until": row[18],
            "honey_x": float(row[19] or 0), "honey_best": int(row[20] or 0),
            "sled_at": row[21], "sled_open": bool(row[22]), "sled_until": row[23], "sled_best": int(row[24] or 0),
            "shine": row[25] if isinstance(row[25], dict) or row[25] is None else json.loads(row[25]), "mark": _mark(user_id),
            "bells": _bells(), "id": user_id}
    # Production runs until now, never outside the event
    until = min(now, end())
    since = max(game["last_tick"], start())
    seconds = (until - since).total_seconds()
    game["elapsed"] = min(CLICK_BUDGET_SECONDS, max(0.0, seconds))
    game["played"] = 0.0  # seconds with the page open since the last visit
    if 0 < (until - game["last_tick"]).total_seconds() <= PLAY_GAP_SECONDS:
        game["played"] = (until - game["last_tick"]).total_seconds()
        game["play_seconds"] += game["played"]
    if seconds > 0:
        # Click budget of the member: more during a bonus, less what the bear clicks while it is awake
        extra = bonus_seconds(game, since, until) * (BONUS_CLICKS_PER_SECOND / MAX_CLICKS_PER_SECOND - 1)
        awake = max(0.0, (min(until, game["bear_until"]) - since).total_seconds()) if game["bear_until"] else 0.0
        game["click_budget_at"] += timedelta(seconds=awake * BEAR_CLICKS / MAX_CLICKS_PER_SECOND - extra)
        away = not game["played"]
        made = _made(game, since, until, away)
        more = _shared(game, since, until, away)
        # The fireworks of the sled and the lively village: a share more of everything, the bonuses above included, while they last. _GAINED does the same
        def whole(last: datetime) -> float:
            return sum(_made(game, since, last, away).values()) + _shared(game, since, last, away)
        if game["sled_until"]:
            more += SLED_BONUS * whole(min(until, game["sled_until"]))
        stop = min(until, game["last_tick"] + timedelta(seconds=LIVELY_SECONDS))
        if stop > max(since, lively_at()):
            more += LIVELY_BONUS * (whole(stop) - whole(min(stop, lively_at())))
        gained = sum(made.values()) + more
        habits.add(game, play=game["played"], **made)
        habits.add(game, made_bonus=more)
        if awake and away and "duo_snowball" in duos_found(upgrades):
            awake_to = min(until, game["bear_until"])
            game["snowball_at"] = max(game["snowball_at"] or awake_to, awake_to)  # not one more on coming back
        if gained > 0:
            game["flakes"] += gained
            game["total"] += gained
            game["total_at"] = until
            if seconds >= AWAY_MIN_SECONDS:
                game["away"] = {"seconds": seconds, "gained": gained}
    game["last_tick"] = max(game["last_tick"], until)
    # Next golden snowflake: planned on the first visit, and again once one was missed
    if game["golden_at"] is None or now > game["golden_at"] + timedelta(seconds=GOLDEN_WINDOW):
        wait = GOLDEN_FIRST if game["golden_at"] is None else GOLDEN_EVERY
        if game["golden_at"] and game["played"]:  # the page was open the whole time
            habits.missed(game, "golden")
        game["golden_at"] = now + timedelta(seconds=random.uniform(*wait) / tree_x(upgrades, "more_golden", now))
    if game["gift_at"] is None or now > game["gift_at"] + timedelta(seconds=GIFT_WINDOW):
        wait = GIFT_FIRST if game["gift_at"] is None else GIFT_RETRY
        if game["gift_at"] and game["played"]:
            habits.missed(game, "gift")
        game["gift_at"] = now + timedelta(seconds=random.uniform(*wait) / tree_x(upgrades, "more_gifts", now))
    _plan_halo(upgrades, now)
    game["letter"] = _letter(user_id, game, now)
    if party(now):
        _meet(user_id, game, now)
    return game


def _shared(game: dict, since: datetime, until: datetime, away: bool) -> float:
    """What the New Year, the clean treasures and the divine bells of all the players (each from the moment it was opened)
    added from since to until: a share of what the village made. _with_shared() does the same in the ranking."""
    feast = max(since, party_at())
    return ((PARTY_BONUS + SHINE_BONUS * shine_mean(game["shine"], feast, until)) * sum(_made(game, feast, until, away).values())
            + EVE_BONUS * sum(_made(game, max(since, eve_at()), until, away).values())
            + BELL_BONUS * bells_mean(game["bells"], since, until) * sum(_made(game, since, until, away).values()))


def _meet(user_id: int, game: dict, now: datetime) -> None:
    """Keep the treasures of the chest up to date: those of the first time have been waiting for a while, the next ones come spotless."""
    from app.events import chat  # it needs this module first
    codes = [e["code"] for e in chat.emoji_of(game["upgrades"]) if e["open"]] + (["letter"] if game["letter"] else []) + ([YEAR_LETTER] if game["upgrades"].get(YEAR_LETTER) else [])
    known, at = game["shine"], int(_clock(now))
    if known is None:
        game["shine"] = {c: int(at - (0.3 + 0.7 * zlib.crc32(f"{user_id}{c}".encode()) / 2 ** 32) * SHINE_DIRTY) for c in codes}
    else:
        game["shine"] = {c: known[c] if c in known else _soils_at(at) for c in codes}


def _bells() -> dict[int, float]:
    """Who opened their parcel, and when (seconds since 1970)."""
    return {int(u): _clock(at) for u, at in db.execute_sql("SELECT user_id, at FROM event_bells WHERE event_key = %s", (KEY,)).fetchall()}


def bells_mean(bells: dict[int, float], since: datetime, until: datetime) -> float:
    """How many bells rang on average from since to until. _bells_mean() does the same in the ranking."""
    first, last = _clock(since), _clock(until)
    return sum(max(0.0, last - max(at, first)) for at in bells.values()) / (last - first) if last > first else 0.0


def _soils_at(at: float) -> int:
    """When a treasure spotless at this moment starts to get dirty: the same chance every hour."""
    return int(at + random.expovariate(-math.log(1 - SHINE_CHANCE) / 3600))


def _dirt(since: float, at: float) -> float:
    """How dirty a treasure is, when it starts (or started) at since: 0 to 1."""
    return min(1.0, max(0.0, (at - since) / SHINE_DIRTY))


def shine_now(shine: dict | None, now: datetime) -> float:
    """How clean the treasures are together: 0 to 1."""
    at = _clock(now)
    return 1 - sum(_dirt(s, at) for s in shine.values()) / len(shine) if shine else 0.0


def shine_mean(shine: dict | None, since: datetime, until: datetime) -> float:
    """The same, on average from since to until. _shine_mean() does the same in the ranking."""
    first, last = _clock(since), _clock(until)
    if not shine or last <= first:
        return 0.0

    def clean_for(age: float) -> float:  # seconds of cleanliness, counted from the moment it starts to get dirty (before: age < 0)
        return age - max(0.0, min(age, SHINE_DIRTY)) ** 2 / (2 * SHINE_DIRTY) - max(0.0, age - SHINE_DIRTY)
    return sum(clean_for(last - s) - clean_for(first - s) for s in shine.values()) / len(shine) / (last - first)


def dirt_of(user_id: int) -> dict[str, float]:
    """The dirty treasures of the member: how dirty each one is. The others are spotless."""
    now = utc_now()
    rows = safe_rows("SELECT shine FROM event_players WHERE event_key = %s AND user_id = %s", (KEY, user_id)) if party(now) else []
    shine = (rows[0][0] if isinstance(rows[0][0], dict) else json.loads(rows[0][0] or "{}")) if rows else {}
    return {code: round(dirt, 3) for code, dirt in ((c, _dirt(s, _clock(now))) for c, s in shine.items()) if dirt > 0}


def clean(user_id: int, code: str, left: float) -> tuple[dict, str | None]:
    """The member rubbed a treasure: this much dirt is left on it (0: spotless), never more than before. (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if not party(now):
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        known = code in game["shine"]
        if known:
            dirt = _dirt(game["shine"][code], _clock(now))
            left = min(max(0.0, left), dirt)
            if left < dirt:  # a spotless one keeps its date
                game["shine"][code] = int(_clock(now) - left * SHINE_DIRTY) if left else _soils_at(_clock(now))
        _save(user_id, game)
    return _view(game, now), None if known else "none"


def _made(game: dict, since: datetime, until: datetime, away: bool) -> dict[str, float]:
    """Snowflakes the village made alone from since to until, by origin (the names of app/events/habits.py), before the
    fireworks of the sled and the New Year. away: the page was closed. _base() does the same in the ranking."""
    out = {"made_alone": 0.0, "made_golden": 0.0, "made_bonus": 0.0, "made_bear": 0.0}
    seconds = (until - since).total_seconds()
    if seconds <= 0:
        return out
    upgrades, rate = game["upgrades"], rates(game["upgrades"])[1]
    starry = dancing = haloed = 0.0  # seconds spent under the stars, during the ice ball and a halo: only with the page open
    if not away:
        if "duo_stardust" in duos_found(upgrades):
            first, last = star_window(since)
            starry = max(0.0, (min(until, last) - max(since, first)).total_seconds())
        dancing = ball_seconds(upgrades, since, until)
        first, last = halo_span(upgrades)
        haloed = max(0.0, min(_clock(until), last) - max(_clock(since), first))
    # During a boost, the production counts boost_x times (only the part of the time it covered)
    boosted = 0.0
    if game["boost_until"]:
        boosted = max(0.0, (min(until, game["boost_until"]) - max(since, game["boost_until"] - timedelta(seconds=golden_seconds(upgrades)))).total_seconds())
    niced = max(0.0, (min(until, game["nice_until"]) - since).total_seconds()) if game["nice_until"] else 0.0
    halo = halo_rate(upgrades) * haloed if haloed else 0.0
    out["made_alone"] = rate * seconds
    out["made_golden"] = rate * (game["boost_x"] - 1) * boosted
    out["made_bonus"] = rate * (STAR_BONUS * starry + BALL_BONUS * dancing + NICE_BONUS * niced) + halo
    out["made_bear"] = _honey_made(game, since, until, starry, dancing, niced, halo)
    awake = max(0.0, (min(until, game["bear_until"]) - since).total_seconds()) if game["bear_until"] else 0.0
    if awake:
        makes = bear_rate(upgrades)
        # Page closed: its giant snowballs too (page open, sync() throws them one by one)
        if away and "duo_snowball" in duos_found(upgrades):
            makes += rate * SNOWBALL_SHARE
        if game["boost_until"]:
            in_boost = (min(until, game["bear_until"], game["boost_until"]) - max(since, game["boost_until"] - timedelta(seconds=golden_seconds(upgrades)))).total_seconds()
            out["made_golden"] += makes * (game["boost_x"] - 1) * max(0.0, in_boost)
        out["made_bear"] += makes * awake
    return out


def _save(user_id: int, game: dict) -> None:
    # per_second is kept for the ranking: it adds what a member's village made since their last visit
    db.execute_sql("UPDATE event_players SET flakes = %s, total = %s, clicks = %s, upgrades = %s, last_tick = %s, "
                   "click_budget_at = %s, total_at = %s, per_second = %s, golden_at = %s, boost_until = %s, play_seconds = %s, "
                   "boost_x = %s, gift_at = %s, snowball_at = %s, click_until = %s, bear_until = %s, bear_rate = %s, nice_until = %s, "
                   "honey_at = %s, honey_open = %s, honey_until = %s, honey_x = %s, honey_best = %s, "
                   "sled_at = %s, sled_open = %s, sled_until = %s, sled_best = %s, shine = %s "
                   "WHERE event_key = %s AND user_id = %s",
                   (game["flakes"], game["total"], game["clicks"], json.dumps(game["upgrades"]), game["last_tick"],
                    game["click_budget_at"], game["total_at"], rates(game["upgrades"])[1], game["golden_at"],
                    game["boost_until"], game["play_seconds"], game["boost_x"], game["gift_at"], game["snowball_at"],
                    game["click_until"], game["bear_until"], bear_rate(game["upgrades"]), game["nice_until"],
                    game["honey_at"], game["honey_open"], game["honey_until"], game["honey_x"], game["honey_best"],
                    game["sled_at"], game["sled_open"], game["sled_until"], game["sled_best"],
                    None if game["shine"] is None else json.dumps(game["shine"]), KEY, user_id))
    habits.save(KEY, user_id, game, utc_now())


def boost_left(game: dict, now: datetime) -> float:
    """Seconds left of the golden snowflake boost (0: none)."""
    return max(0.0, (game["boost_until"] - now).total_seconds()) if game.get("boost_until") else 0.0


def boost_now(game: dict, now: datetime) -> float:
    return game["boost_x"] if boost_left(game, now) else 1.0


def clicks_left(game: dict, now: datetime) -> float:
    """Seconds left of the click multiplier of a gift (0: none)."""
    return max(0.0, (game["click_until"] - now).total_seconds()) if game.get("click_until") else 0.0


def bonus_seconds(game: dict, since: datetime, until: datetime) -> float:
    """Seconds from since to until with a golden snowflake or a click multiplier running (both at once count once)."""
    spans, levels = [], game.get("upgrades") or {}
    for end, lasts in ((game["boost_until"], golden_seconds(levels)), (game["click_until"], longer(levels, BOOST_SECONDS) + GIFT_SHOW)):
        if end:
            first, last = max(since, end - timedelta(seconds=lasts)), min(until, end)
            if last > first:
                spans.append((first, last))
    total = sum((last - first).total_seconds() for first, last in spans)
    if len(spans) == 2:
        total -= max(0.0, (min(spans[0][1], spans[1][1]) - max(spans[0][0], spans[1][0])).total_seconds())
    return total


def click_room(game: dict, now: datetime) -> int:
    """Clicks a second the member can add right now: the limit, less the bear's."""
    bonus = boost_left(game, now) or click_x(game, now) > 1
    return (BONUS_CLICKS_PER_SECOND if bonus else MAX_CLICKS_PER_SECOND) - (BEAR_CLICKS if bear_left(game, now) else 0)


def bear_rate(levels: dict) -> float:
    """Snowflakes a second the bear makes while it is awake (0: no bear)."""
    return BEAR_CLICKS * rates(levels)[0] if levels.get("bear") else 0.0


def bear_left(game: dict, now: datetime) -> float:
    """Seconds before the bear falls asleep (0: asleep, or no bear)."""
    return max(0.0, (game["bear_until"] - now).total_seconds()) if game.get("bear_until") else 0.0


def honey_worth(score: int) -> float:
    """Share of a second of production each click of the bear adds after a game with this score."""
    least, most = HONEY_X
    return least + (most - least) * min(1.0, score / HONEY_FULL)


def honey_left(game: dict, now: datetime) -> float:
    """Seconds left of the honey bonus (0: none)."""
    return max(0.0, (min(end(), game["honey_until"]) - now).total_seconds()) if game.get("honey_until") and game["honey_x"] else 0.0


def sled_left(game: dict, now: datetime) -> float:
    """Seconds left of the fireworks of the sled (0: none)."""
    return max(0.0, (min(end(), game["sled_until"]) - now).total_seconds()) if game.get("sled_until") else 0.0


def shared_x(game: dict, now: datetime) -> float:
    """What the bonuses that last count right now: the New Year, the clean treasures and the divine bells add up. The
    gifts of Santa count them too, but none of the short ones: the luck of the moment would weigh too much. As _SHARED_NOW."""
    return 1 + BELL_BONUS * len(game.get("bells") or ()) + (year_bonus(now) + SHINE_BONUS * shine_now(game.get("shine"), now) if party(now) else 0)


def party_x(game: dict, now: datetime) -> float:
    """What the village makes counts this many times right now: the bonuses that last, then the fireworks of the sled and the lively village on all of it."""
    return shared_x(game, now) * lit_x(game, now)


def lit_x(game: dict, now: datetime) -> float:
    """The bonuses on top of all the others: the fireworks of the sled and the lively village add up. As _PARTY_NOW."""
    return 1 + (SLED_BONUS if sled_left(game, now) else 0) + (LIVELY_BONUS if lively_left(game["last_tick"], now) else 0)


def _honey_made(game: dict, since: datetime, until: datetime, starry: float, dancing: float, niced: float, halo: float) -> float:
    """What the honey added to the clicks of the bear from since to until: a share of all the village made meanwhile, bonuses
    included (starry, dancing, niced: seconds of each; halo: snowflakes). _base() does the same with the page closed."""
    if not game["honey_until"] or not game["honey_x"] or game["honey_until"] <= since:
        return 0.0
    stop, levels = min(until, game["honey_until"]), game["upgrades"]
    seconds = (stop - since).total_seconds()
    boosted = 0.0
    if game["boost_until"]:
        boosted = max(0.0, (min(stop, game["boost_until"]) - max(since, game["boost_until"] - timedelta(seconds=golden_seconds(levels)))).total_seconds())
    part = seconds / (until - since).total_seconds()  # stars, ice ball and halo: only with the page open, a few seconds at a time
    worth = seconds + (game["boost_x"] - 1) * boosted + (STAR_BONUS * starry + BALL_BONUS * dancing) * part + NICE_BONUS * min(niced, seconds)
    return BEAR_CLICKS * game["honey_x"] * (rates(levels)[1] * worth + halo * part)


def click_x(game: dict, now: datetime) -> int:
    return next(g[2] for g in GIFTS if g[1] == "clicks") if clicks_left(game, now) else 1


def frenzy_worth(game: dict, now: datetime) -> float:
    """What each hand-made click brings on top while the click multiplier of a gift runs: a little of the production, so
    that it stays worth something in a big village. Like the gifts: the bonuses that last, none of the short ones."""
    return FRENZY_WORTH * rates(game["upgrades"])[1] * shared_x(game, now) if clicks_left(game, now) else 0.0


def _start_boost(game: dict, now: datetime, x: float) -> None:
    """Everything x this for BOOST_SECONDS. Over a boost still running: the stronger one is kept, for a full time."""
    game["boost_x"] = max(x, boost_now(game, now))
    game["boost_until"] = now + timedelta(seconds=golden_seconds(game.get("upgrades") or {}, now))


def _view(game: dict, now: datetime) -> dict:
    per_click, per_second = rates(game["upgrades"])
    boost, stars, ball = boost_left(game, now), star_left(game["upgrades"], now), ball_left(game["upgrades"], now)
    per_click *= boost_now(game, now)
    per_second *= boost_now(game, now) + (STAR_BONUS if stars else 0) + (BALL_BONUS if ball else 0) + (NICE_BONUS if nice_left(game, now) else 0)  # the bonuses add up
    halo = halo_left(game["upgrades"], now)
    if halo:
        per_second += halo_rate(game["upgrades"])
    per_second *= party_x(game, now)
    honey = per_second * BEAR_CLICKS * game["honey_x"] if honey_left(game, now) else 0.0  # what it adds to the clicks of the bear
    bear = bear_rate(game["upgrades"]) * boost_now(game, now) * party_x(game, now) + honey
    if bear_left(game, now):
        per_second += bear
    per_click = per_click * click_x(game, now) + frenzy_worth(game, now)
    lit = lit_x(game, now)
    plain = per_second / shared_x(game, now)  # what the clean treasures and the bells are a share of
    levels = {u[0]: int(game["upgrades"].get(u[0], 0)) for u in UPGRADES}
    return {
        "status": status(now),
        "flakes": game["flakes"],
        "total": game["total"],
        "clicks": game["clicks"],
        "per_click": per_click,
        "per_second": per_second if status(now) == "open" else 0,
        "levels": levels,
        "costs": {k: cost(k, lvl) for k, lvl in levels.items()},
        "end": end().isoformat() + "Z",
        # Seconds until the next golden snowflake falls (negative: it is falling now), and how long it stays
        "golden_in": (game["golden_at"] - now).total_seconds() if game.get("golden_at") else None,
        "golden_window": GOLDEN_WINDOW,
        "boost_left": boost,
        "boost_x": game["boost_x"],
        "clicks_left": clicks_left(game, now),
        "click_x": click_x(game, now),
        "click_worth": FRENZY_WORTH,
        "stars_left": stars,
        # The bear: what it makes a second awake (already in per_second), and before it falls asleep
        "bear": bear,
        "bear_left": bear_left(game, now),
        "click_room": click_room(game, now),
        # The honey rush: seconds before the next game (0: now), and the bonus running
        "honey": {"in": max(0.0, HONEY_EVERY - (now - game["honey_at"]).total_seconds()) if game.get("honey_at") else 0.0, "left": honey_left(game, now),
                  "percent": round(game["honey_x"] * 100, 4), "makes": honey, "best": game["honey_best"], "play": HONEY_PLAY, "every": HONEY_EVERY,
                  "lasts": longer(levels, HONEY_SECONDS), "from": HONEY_X[0] * 100, "to": HONEY_X[1] * 100, "full": HONEY_FULL, "emoji": bool(game["upgrades"].get(HONEY_EMOJI)), "free": eve(now)} if levels.get("bear") else None,
        # The New Year: its bonus on everything the village makes (None: not there yet), and the sled like the honey
        "party": round(year_bonus(now) * 100) if party(now) else None,
        "shine": {"percent": round(100 * SHINE_BONUS * shine_now(game.get("shine"), now), 2), "clean": round(100 * shine_now(game.get("shine"), now)),
                  "makes": plain * SHINE_BONUS * shine_now(game.get("shine"), now), "most": round(100 * SHINE_BONUS)} if party(now) else None,
        "sled": {"in": max(0.0, SLED_EVERY - (now - game["sled_at"]).total_seconds()) if game.get("sled_at") else 0.0, "left": sled_left(game, now),
                 "percent": round(SLED_BONUS * 100), "makes": per_second * SLED_BONUS / lit if sled_left(game, now) else 0.0, "best": game["sled_best"], "play": SLED_PLAY, "every": SLED_EVERY, "full": SLED_FULL,
                 "shot": longer(levels, SLED_SHOT), "emoji": bool(game["upgrades"].get(SLED_EMOJI)), "free": eve(now)} if party(now) else None,
        # The lively village: on as long as the page is open, then for these hours (None: not there yet)
        "lively": {"percent": round(LIVELY_BONUS * 100), "hours": LIVELY_SECONDS // 3600} if lively_left(game["last_tick"], now) else None,
        # The divine bells of all the players together, and the parcel of this one (None: not there yet)
        "bells": {"count": len(game["bells"]), "each": round(BELL_BONUS * 100), "percent": round(100 * BELL_BONUS * len(game["bells"])), "makes": plain * BELL_BONUS * len(game["bells"]),
                  "mine": game["id"] in game["bells"], "parcel": _parcel(game, now)} if bells_out(now) else None,
        # Before the next giant snowball (None: duo not found)
        "snowball_in": (max(0.0, SNOWBALL_EVERY - (now - game["snowball_at"]).total_seconds()) if game.get("snowball_at") else 0.0)
        if "duo_snowball" in duos_found(levels) else None,
        # The same for Santa's gift
        "gift_in": (game["gift_at"] - now).total_seconds() if game.get("gift_at") else None,
        "gift_window": GIFT_WINDOW,
        "bear_seconds": longer(levels, BEAR_SECONDS),
        "bonus_seconds": longer(levels, BOOST_SECONDS),
        # The ice ball: seconds left (0: not now), and before the next one (None: duo not found)
        "ball_left": ball,
        "ball_in": BALL_EVERY - _clock(now) % BALL_EVERY if "duo_ball" in duos_found(levels) else None,
        # The halo: its upgrade while it shines, seconds left, and before the next one (None: duo not found)
        "halo": game["upgrades"][HALO_KEY] if halo else None,
        "halo_left": halo,
        "halo_in": max(0.0, halo_span(game["upgrades"])[0] - _clock(now)) if halo_span(game["upgrades"])[1] else None,
        # The big tree of 25 December: gifts opened, and seconds before it goes away (None: not there)
        "tree": {"opened": min(len(TREE_GIFTS), int(game["upgrades"].get(TREE_KEY, 0))), "total": len(TREE_GIFTS), "left": tree_left(now)} if tree_left(now) else None,
        # Production bonus of the duos found: the page works out its figures with it
        "duo_mult": 1 + FACTORY_BONUS if "duo_factory" in duos_found(levels) else 1,
        # What the village made alone since the last visit (only after a long enough absence)
        "away": game.get("away"),
        # Marked by the admin of the game: the letter from Santa, and the pact in what the village makes
        "mark": game.get("letter"),
        # The letter of the last day, for everybody who played; read: it is in their chest
        "year_letter": {"read": bool(game["upgrades"].get(YEAR_LETTER))} if game["upgrades"].get(YEAR_LETTER) or (eve(now) and game["total"] >= PARTICIPANT_MIN) else None,
        "pact_x": 1 - game["upgrades"].get(PACT, 0) / 100,
        # Seconds spent with the game page open and shown
        "play_seconds": game["play_seconds"],
    }


def frozen(user_id: int, now: datetime | None = None) -> dict | None:
    """The member's game caught in the ice: as it was at the end, with the total of the final ranking. Only read:
    nothing moves any more, so the badges, the ranking and the recap always agree. None: never played.
    now: an earlier moment (preview of the end)."""
    at = min(now or utc_now(), end())
    row = db.execute_sql(_RANKED + "SELECT k.score, k.per_second, k.place, k.players, p.total, k.elf, k.owner FROM event_players p "
                         "LEFT JOIN ranked k ON k.user_id = p.user_id WHERE p.event_key = %(k)s AND p.user_id = %(u)s",
                         _params(at, u=user_id, final=True)).fetchone()
    if row is None:
        return None
    game = _load(user_id, at, lock=False)
    score = float(row[0] or 0)
    game["flakes"] = max(0.0, game["flakes"] + score - game["total"])
    game["total"] = score
    per_click = rates(game["upgrades"])[0]
    return {**_view(game, at), "status": "closed", "per_click": per_click, "per_second": float(row[1] or 0),
            "place": int(row[2]) if row[2] and not row[5] and not row[6] else None, "players": int(row[3] or 0), "elf": bool(row[5]), "owner": bool(row[6]),
            # No bonus, gift or snowball any more
            **dict.fromkeys(("golden_in", "gift_in", "snowball_in", "ball_in", "halo", "halo_in", "tree", "away", "party", "sled", "lively")),
            **dict.fromkeys(("boost_left", "clicks_left", "stars_left", "ball_left", "halo_left", "click_room"), 0)}


def state(user_id: int) -> dict:
    """The member's game as it is now (production since the last visit included)."""
    now = utc_now()
    if status(now) == "closed":
        return frozen(user_id, now) or {"status": "closed", "levels": {}}
    with db.atomic():
        game = _load(user_id, now, lock=True)
        _save(user_id, game)
    return _view(game, now)


def sync(user_id: int, clicks: int, mobile: bool | None = None, potato: bool | None = None, hand: dict | None = None) -> dict:
    """Clicks made since the last sync, within the click budget; returns the game. mobile, potato: how the page is
    played (None: not told). hand: how the clicks were made (app/events/habits.py)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id)
    clicks = max(0, min(int(clicks), MAX_CLICKS_PER_SYNC))
    with db.atomic():
        game = _load(user_id, now, lock=True)
        # Clicks made, for the figures of the event (those the bear made useless too), within what a hand or a tool can do
        made = max(0, min(clicks, int(game["elapsed"] * BONUS_CLICKS_PER_SECOND)))
        budget_from = max(game["click_budget_at"], now - timedelta(seconds=CLICK_BUDGET_SECONDS))
        available = (now - budget_from).total_seconds() * MAX_CLICKS_PER_SECOND
        accepted = max(0, min(clicks, int(available)))
        snowball = 0.0
        game["clicks"] += max(made, accepted)
        if accepted or made or bear_left(game, now):  # the bear throws the giant snowball too
            per_click, per_second = rates(game["upgrades"])
            if ("duo_snowball" in duos_found(game["upgrades"])
                    and (not game["snowball_at"] or now >= game["snowball_at"] + timedelta(seconds=SNOWBALL_EVERY))):
                snowball = per_second * SNOWBALL_SECONDS * boost_now(game, now) * party_x(game, now)
                game["snowball_at"] = now
            frenzy = accepted * frenzy_worth(game, now)
            gained = accepted * per_click * click_x(game, now) * boost_now(game, now) + frenzy + snowball
            plain = accepted * per_click
            habits.add(game, made_clicks=plain, made_gifts=plain * (click_x(game, now) - 1) + frenzy, made_bonus=snowball,
                       made_golden=plain * click_x(game, now) * (boost_now(game, now) - 1))
            game["flakes"] += gained
            game["total"] += gained
            game["total_at"] = now
        game["click_budget_at"] = now - timedelta(seconds=(available - accepted) / MAX_CLICKS_PER_SECOND)
        if not click_room(game, now):
            game["click_budget_at"] = now  # what a bonus left unused is not kept
        habits.hand(game, hand)
        if mobile is not None:
            device = ON_MOBILE if mobile else ON_PC
            game["upgrades"][device] = round(game["upgrades"].get(device, 0) + game["played"], 1)
        if potato is not None:
            game["upgrades"][POTATO] = int(potato)
        _save(user_id, game)
    view = _view(game, now)
    view["accepted"] = accepted
    view["snowball"] = snowball
    return view


def buy(user_id: int, key: str, amount: int | str = 1, told: dict | None = None) -> tuple[dict, str | None]:
    """Buy levels of an upgrade: amount 1 or 10 (all of them must be affordable, fewer only when level 100 comes
    first), or "max" (as many as the snowflakes pay for). told: how the page says it was bought (app/events/habits.py).
    (game, None) or (game, error: closed / unknown / owned / locked / price)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    if key not in BY_KEY:
        return state(user_id), "unknown"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        level = int(game["upgrades"].get(key, 0))
        error = None
        if cost(key, level) is None:
            error = "owned"
        elif not is_open(key, game["upgrades"]):
            error = "locked"
        elif amount == "max":
            bought = 0
            while (price := cost(key, level + bought)) is not None and game["flakes"] >= price:
                game["flakes"] -= price
                bought += 1
            error = None if bought else "price"
            level += bought
        else:
            prices = [p for p in (cost(key, level + i) for i in range(max(1, min(int(amount), MAX_LEVEL)))) if p is not None]
            if game["flakes"] < sum(prices):
                error = "price"
            else:
                game["flakes"] -= sum(prices)
                level += len(prices)
        if error == "price":
            habits.add(game, refused=1)
        if not error:
            habits.bought(game, key, level - int(game["upgrades"].get(key, 0)), told)
            game["upgrades"][key] = level
            if key == "bear":
                game["bear_until"] = now + timedelta(seconds=longer(game["upgrades"], BEAR_SECONDS))
                game["click_budget_at"] = now
        _save(user_id, game)
    return _view(game, now), error


def wake_bear(user_id: int) -> tuple[dict, str | None]:
    """Wake the bear up, or keep it awake: 8 hours from now, never added up. (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        owned = bool(game["upgrades"].get("bear"))
        if owned:
            game["bear_until"] = now + timedelta(seconds=longer(game["upgrades"], BEAR_SECONDS))
            game["click_budget_at"] = now
        _save(user_id, game)
    return _view(game, now), (None if owned else "none")


def honey_start(user_id: int) -> tuple[dict, str | None]:
    """The bear leaves for the hive: the hour starts now. (game, None) or (game, error: closed / none / early)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        error = "none" if not game["upgrades"].get("bear") else "early" if game["honey_at"] and (now - game["honey_at"]).total_seconds() < HONEY_EVERY else None
        if not error:
            game["honey_at"], game["honey_open"] = now, True
        _save(user_id, game)
    return _view(game, now), error


def honey_end(user_id: int, score: int) -> tuple[dict, str | None]:
    """The bear is back with its pot: its clicks are worth more for a while, and the smell wakes the bear up. Who was marked
    by the admin brings tar back: nothing. The answer has the pot in "honey_won". (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        lasted = (now - game["honey_at"]).total_seconds() if game["honey_open"] else 0.0
        won = None
        if game["honey_open"]:
            game["honey_open"] = False
            if lasted <= HONEY_LATE:
                whole = lasted >= HONEY_PLAY - 1  # the clocks of the page and of the server
                score = max(0, min(score, HONEY_MOST)) if whole else 0
                tar = naughty(game)
                x = 0.0 if tar else honey_worth(score)
                won = {"score": score, "percent": round(x * 100, 4), "tar": tar, "whole": whole, "record": whole and score > game["honey_best"]}
                habits.honey(game, score, whole)
                won["emoji"] = not game["upgrades"].get(HONEY_EMOJI)  # just won
                game["upgrades"][HONEY_EMOJI] = 1
                game["honey_best"] = max(game["honey_best"], score)
                if x:
                    game["honey_x"], game["honey_until"] = x, now + timedelta(seconds=longer(game["upgrades"], HONEY_SECONDS))
                    game["bear_until"] = now + timedelta(seconds=longer(game["upgrades"], BEAR_SECONDS))
                    game["click_budget_at"] = now
        _save(user_id, game)
    return {**_view(game, now), "honey_won": won}, (None if won else "none")


def sled_start(user_id: int) -> tuple[dict, str | None]:
    """The sled leaves: the 75 minutes start now. (game, None) or (game, error: closed / early)."""
    now = utc_now()
    if not party(now):
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        error = "early" if game["sled_at"] and (now - game["sled_at"]).total_seconds() < SLED_EVERY else None
        if not error:
            game["sled_at"], game["sled_open"] = now, True
        _save(user_id, game)
    return _view(game, now), error


def sled_end(user_id: int, score: int) -> tuple[dict, str | None]:
    """The sled is back with its fireworks, fired one by one from now on. Stopped before the end: none. Who was marked by the
    admin brings wet ones back: nothing. The answer has them in "sled_won". (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if not party(now):
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        won = None
        if game["sled_open"]:
            game["sled_open"] = False
            lasted = (now - game["sled_at"]).total_seconds()
            if lasted <= SLED_LATE:
                whole = lasted >= SLED_PLAY - 1  # the clocks of the page and of the server
                score = max(0, min(score, SLED_MOST)) if whole else 0
                wet = naughty(game)
                won = {"score": score, "fired": 0 if wet else min(score, SLED_FULL), "wet": wet, "whole": whole, "record": score > game["sled_best"]}
                habits.sled(game, score, whole)
                won["emoji"] = not game["upgrades"].get(SLED_EMOJI)  # just won
                game["upgrades"][SLED_EMOJI] = 1
                game["sled_best"] = max(game["sled_best"], score)
                if won["fired"]:
                    game["sled_until"] = now + timedelta(seconds=longer(game["upgrades"], won["fired"] * SLED_SHOT))
        _save(user_id, game)
    return {**_view(game, now), "sled_won": won}, (None if won else "none")


FREE_GAMES = {"honey": (HONEY_PLAY, HONEY_LATE, HONEY_MOST), "sled": (SLED_PLAY, SLED_LATE, SLED_MOST)}


def free_game(kind: str, user_id: int, score: int | None = None) -> dict:
    """The last day, a small game (honey, sled) for the record only: no wait and no bonus, the usual one stays as it is. Without score
    it starts, with it it ends. {"error": closed / none / None}, and "free_won" at the end. Written apart (event_*.free)."""
    now = utc_now()
    if not eve(now):
        return {"error": "closed"}
    play, late, most = FREE_GAMES[kind]
    with db.atomic():
        row = db.execute_sql(f"SELECT free_kind, free_at, {kind}_best, COALESCE((upgrades->>'bear')::float8, 0) > 0 FROM event_players "
                             "WHERE event_key = %s AND user_id = %s FOR UPDATE", (KEY, user_id)).fetchone()
        if not row or (kind == "honey" and not row[3]):
            return {"error": "none"}
        if score is None:
            db.execute_sql("UPDATE event_players SET free_kind = %s, free_at = %s WHERE event_key = %s AND user_id = %s", (kind, now, KEY, user_id))
            return {"error": None}
        db.execute_sql("UPDATE event_players SET free_kind = NULL, free_at = NULL WHERE event_key = %s AND user_id = %s", (KEY, user_id))
        lasted, best = (now - row[1]).total_seconds() if row[0] == kind else late + 1, int(row[2] or 0)
        if lasted > late:
            return {"error": "none"}
        whole = lasted >= play - 1  # the clocks of the page and of the server
        score = max(0, min(score, most)) if whole else 0
        if whole:
            db.execute_sql(f"INSERT INTO event_{kind} (event_key, user_id, at, score, whole, free) VALUES (%s, %s, %s, %s, TRUE, TRUE)", (KEY, user_id, now, score))
        if score > best:
            db.execute_sql(f"UPDATE event_players SET {kind}_best = %s WHERE event_key = %s AND user_id = %s", (score, KEY, user_id))
    return {"error": None, "free_won": {"score": score, "whole": whole, "record": score > best, "best": max(best, score)}}


def _parcel(game: dict, now: datetime) -> bool:
    """A parcel from Santa waits for this player."""
    return bells_out(now) and status(now) == "open" and game["id"] not in game["bells"] and game["play_seconds"] >= BELL_AFTER


def open_parcel(user_id: int) -> tuple[dict, str | None]:
    """The player opens their parcel: the bell inside rings for everybody from now on. (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        error = None if _parcel(game, now) else "none"
        if not error:
            db.execute_sql("INSERT INTO event_bells (event_key, user_id, at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (KEY, user_id, now))
            game["bells"][user_id] = _clock(now)
            game["upgrades"][BELL_EMOJI] = 1
        _save(user_id, game)
    return _view(game, now), error


def read_year_letter(user_id: int) -> tuple[dict, str | None]:
    """The player opens the letter of the last day: one more treasure in their chest. (game, None) or (game, error: closed / none)."""
    now = utc_now()
    if not eve(now):
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        error = None if game["total"] >= PARTICIPANT_MIN else "none"
        if not error and not game["upgrades"].get(YEAR_LETTER):
            game["upgrades"][YEAR_LETTER] = 1
            _meet(user_id, game, now)
        _save(user_id, game)
    return _view(game, now), error


def bells(user_id: int | None = None) -> list[dict]:
    """The bells in the order the parcels were opened: whose, and when. me: the one of the member."""
    rows = safe_rows("SELECT k.user_id, " + NAME + ", k.at FROM event_bells k " + JOIN_NAMES + " WHERE k.event_key = %s ORDER BY k.at, k.user_id", (KEY,))
    return [{"name": r[1] or str(r[0]), "at": r[3].isoformat() + "Z", "me": r[0] == user_id} for r in rows]


GAMES_TOP = 10  # best scores shown in the windows of the small games


def honey_top(user_id: int | None) -> list[dict]:
    return _best_scores("honey", user_id)


def sled_top(user_id: int | None) -> list[dict]:
    return _best_scores("sled", user_id)


def _best_scores(kind: str, user_id: int | None) -> list[dict]:
    """The best score of each player at a small game (honey, sled), the biggest first (then who got it first): the first GAMES_TOP, and the member's line when
    further down. Naughty elves are left out. owner: the admin of the game, who has a place here: knowing the bonuses is no help."""
    rows = safe_rows(
        f"WITH k AS (SELECT p.user_id, p.{kind}_best AS best, p.user_id = %(owner)s AS owner, "
        f"(SELECT MIN(h.at) FROM event_{kind} h WHERE h.event_key = p.event_key AND h.user_id = p.user_id AND h.score >= p.{kind}_best) AS since "
        "FROM event_players p LEFT JOIN event_marks m ON m.event_key = p.event_key AND m.user_id = p.user_id "
        f"WHERE p.event_key = %(k)s AND p.{kind}_best > 0 AND (m.level IS NULL OR (m.signed_at IS NOT NULL AND m.broken_at IS NULL))), "
        "r AS (SELECT k.*, ROW_NUMBER() OVER (ORDER BY best DESC, since NULLS LAST, user_id) AS place FROM k) "
        "SELECT k.user_id, " + NAME + ", k.best, k.owner, k.place FROM r k " + JOIN_NAMES + " "
        "WHERE k.place <= %(limit)s OR k.user_id = %(u)s ORDER BY k.place",
        _params(limit=GAMES_TOP, u=user_id or 0))
    return [{"rank": int(place), "name": name or str(uid), "avatar": avatar, "best": int(best),
             **({"owner": True} if owner else {}), **({"me": True} if uid == user_id else {})} for uid, name, avatar, best, owner, place in rows]


def aces() -> dict[str, dict]:
    """The best player of each small game, who earns its badge: same order as its Top 10 (_best_scores), the admin of the game left
    out like in the ranking. {kind: {user_id, score, at: when it was made, lead: points over the next player, None when alone}}."""
    out = {}
    for kind in ("honey", "sled"):
        rows = safe_rows(
            f"SELECT p.user_id, p.{kind}_best, (SELECT MIN(h.at) FROM event_{kind} h WHERE h.event_key = p.event_key AND h.user_id = p.user_id "
            f"AND h.score >= p.{kind}_best) AS since FROM event_players p LEFT JOIN event_marks m ON m.event_key = p.event_key AND m.user_id = p.user_id "
            f"WHERE p.event_key = %(k)s AND p.{kind}_best > 0 AND p.total >= %(least)s AND p.user_id <> %(owner)s "
            f"AND (m.level IS NULL OR (m.signed_at IS NOT NULL AND m.broken_at IS NULL)) ORDER BY p.{kind}_best DESC, since NULLS LAST, p.user_id LIMIT 2",
            _params(least=PARTICIPANT_MIN))
        if rows:
            user_id, score, since = rows[0]
            out[kind] = {"user_id": int(user_id), "score": int(score), "at": since.isoformat() if since else None,
                         "lead": int(score - rows[1][1]) if len(rows) > 1 else None}
    return out


def golden(user_id: int, told: dict | None = None) -> tuple[dict, str | None]:
    """Catch the golden snowflake: everything x3 (x5 with the magic forest) for a minute. (game, None) or (game, error: closed / early)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    with db.atomic():
        game = _load(user_id, now, lock=True)
        falling = game["golden_at"] <= now <= game["golden_at"] + timedelta(seconds=GOLDEN_WINDOW)
        if falling:
            habits.caught(game, "golden", game["golden_at"], now, told)
            if not naughty(game):
                _start_boost(game, now, FOREST_BOOST if "duo_forest" in duos_found(game["upgrades"]) else BOOST)
            game["golden_at"] = now + timedelta(seconds=random.uniform(*GOLDEN_EVERY) / tree_x(game["upgrades"], "more_golden", now))
        _save(user_id, game)
    return {**_view(game, now), "coal": falling and naughty(game)}, (None if falling else "early")


def _share_gift(user_id: int, minutes: float, now: datetime) -> int:
    """Give every other player online these minutes of their own production, with their bonuses that last, and say it in the chat; how many got it."""
    from app.events import chat
    with db.atomic():
        # Always locked in the same order: two shared gifts at once never wait for each other
        rows = db.execute_sql("SELECT p.user_id, p.per_second * " + _SHARED_NOW + " FROM event_players p WHERE p.event_key = %(k)s AND p.user_id <> %(u)s AND p.last_tick >= %(seen)s "
                              "AND p.per_second > 0 AND NOT EXISTS (SELECT 1 FROM event_marks m WHERE m.event_key = p.event_key AND m.user_id = p.user_id "
                              "AND m.level IS NOT NULL AND (m.signed_at IS NULL OR m.broken_at IS NOT NULL)) ORDER BY p.user_id FOR UPDATE OF p",
                              _params(now, u=user_id, seen=now - timedelta(seconds=ONLINE_SECONDS))).fetchall()
        for other, rate in rows:
            db.execute_sql("UPDATE event_players SET flakes = flakes + %(n)s, total = total + %(n)s, total_at = %(now)s "
                           "WHERE event_key = %(k)s AND user_id = %(u)s", {"n": float(rate) * minutes * 60, "now": now, "k": KEY, "u": other})
            habits.save(KEY, other, {"notes": {"made_gifts": float(rate) * minutes * 60}}, now)
        chat.say_shared(user_id, now)
    return len(rows)


def _roll_gift(game: dict, now: datetime) -> dict:
    """Draw what a gift holds and give it: {kind, value, gained}."""
    _chance, kind, value = random.choices(GIFTS, weights=[g[0] for g in GIFTS])[0]
    if kind == "emoji" and game["upgrades"].get(RARE_EMOJI):
        kind, value = "minutes", GIFT_AGAIN
    gift = {"kind": kind, "value": value, "gained": 0.0}
    if kind == "emoji":
        game["upgrades"][RARE_EMOJI] = 1
    elif kind == "clicks":
        game["click_until"] = now + timedelta(seconds=longer(game["upgrades"], BOOST_SECONDS) + GIFT_SHOW)
    else:
        gift["gained"] = max(rates(game["upgrades"])) * shared_x(game, now) * value * 60  # a village just started: its clicks
        game["flakes"] += gift["gained"]
        game["total"] += gift["gained"]
        game["total_at"] = now
    return gift


def open_gift(user_id: int, told: dict | None = None) -> tuple[dict, str | None]:
    """Open the gift Santa dropped. (game with "gift": {kind, value, gained}, None) or (game, error: closed / early)."""
    now = utc_now()
    if status(now) != "open":
        return state(user_id), "closed"
    gift = None
    with db.atomic():
        game = _load(user_id, now, lock=True)
        if game["gift_at"] <= now:  # past its window, _load has already planned the next one
            habits.caught(game, "gift", game["gift_at"], now, told)
            gift = {"kind": "coal", "value": 0, "gained": 0.0} if naughty(game) else _roll_gift(game, now)
            habits.add(game, made_gifts=gift["gained"])
            often = STAR_GIFTS if "duo_star" in duos_found(game["upgrades"]) else 1
            game["gift_at"] = now + timedelta(seconds=random.uniform(*GIFT_EVERY) / often / tree_x(game["upgrades"], "more_gifts", now))
        _save(user_id, game)
    if gift and gift["kind"] == "shared":
        gift["players"] = _share_gift(user_id, gift["value"], now)
    view = _view(game, now)
    view["gift"] = gift
    return view, (None if gift else "early")


def open_tree(user_id: int) -> tuple[dict, str | None]:
    """Open the next gift at the foot of the big tree. (game with "gift": {kind, value, number}, None) or
    (game, error: closed / empty)."""
    now = utc_now()
    if not tree_left(now):
        return state(user_id), "closed"
    gift = None
    with db.atomic():
        game = _load(user_id, now, lock=True)
        number = int(game["upgrades"].get(TREE_KEY, 0)) + 1
        if number <= len(TREE_GIFTS):
            game["upgrades"][TREE_KEY] = number
            kind = TREE_GIFTS[number - 1]
            gift = {"kind": kind, "value": 0, "gained": 0.0, "number": number}
            if kind in TREE_EMOJI:
                game["upgrades"][kind] = 1
            elif kind == "longer_golden":
                gift["value"] = golden_seconds(game["upgrades"], now)
            else:
                # More often from now on: the one already planned comes sooner too
                at = "gift_at" if kind == "more_gifts" else "golden_at"
                if game[at] > now:
                    game[at] = now + (game[at] - now) / TREE_MORE
        _save(user_id, game)
    view = _view(game, now)
    view["gift"] = gift
    return view, (None if gift else "empty")




# ------------------------------------------------------------------------------------------- ranking and badges

# Live total of a player: what was saved plus what the village made since the last visit (the page may be closed)
# Name and avatar of a player: the bot's member record, else the Discord account of their site login (a player the
# bot never met on a server has no member record, hence no profile page)
NAME = "COALESCE(u.username, a.username, ''), COALESCE(u.avatar, a.avatar)"
HAS_PROFILE = "u.user_id IS NOT NULL"
JOIN_NAMES = "LEFT JOIN users u ON u.user_id = k.user_id LEFT JOIN web_accounts a ON a.user_id = k.user_id"
# Bonuses of the congratulations from Santa and of the honey since then, as long as they last, and right now
# (the honey is a share of the production, congratulations included)
_NICE_END, _HONEY_END, _BEAR_END, _SLED_END = (f"COALESCE(p.{column}_until, %(start)s)" for column in ("nice", "honey", "bear", "sled"))


def _found(duo: str) -> str:
    """Condition: the player found this duo. duos_found() does the same."""
    return "".join(f" AND COALESCE((p.upgrades->>'{key}')::float8, 0) >= {level}" for key, level in next(d[7] for d in DUOS if d[0] == duo))


def _since(*ends: str, after: str = "%(start)s") -> str:
    """Seconds since the last visit (and after this moment) until the first of these ends."""
    return f"GREATEST(0, EXTRACT(EPOCH FROM (LEAST({', '.join(('%(until)s', *ends))}) - GREATEST(p.last_tick, %(start)s, {after})))::float8)"


# The evening of the stars (duo): right now, for who found it and has the page open (%(stars)s: seen since then, NULL outside its hours)
_STARS_NOW = f"CASE WHEN p.last_tick >= %(stars)s{_found('duo_stardust')} THEN {STAR_BONUS!r}::float8 ELSE 0 END"
_EXTRA_NOW = (f"(1 + CASE WHEN p.nice_until > %(until)s THEN {NICE_BONUS!r}::float8 ELSE 0 END + {_STARS_NOW}) "
              f"* (1 + CASE WHEN p.honey_until > %(until)s THEN {BEAR_CLICKS} * p.honey_x ELSE 0 END)")
# The giant snowballs the bear throws with the page closed (duo_snowball), as a rate
_BALLS = ("CASE WHEN EXTRACT(EPOCH FROM (%(until)s - p.last_tick)) > " + str(PLAY_GAP_SECONDS)
          + _found("duo_snowball")
          + f" THEN p.per_second * {SNOWBALL_SHARE!r}::float8 ELSE 0 END")


def _base(*ends: str, **after) -> str:
    """What the village made alone in this time, bear included as long as it was awake. _made() does the same."""
    return (f"(p.per_second * ({_since(*ends, **after)} + {NICE_BONUS!r}::float8 * {_since(_NICE_END, *ends, **after)} + {BEAR_CLICKS} * p.honey_x * "
            f"({_since(_HONEY_END, *ends, **after)} + {NICE_BONUS!r}::float8 * {_since(_NICE_END, _HONEY_END, *ends, **after)})) "
            f"+ (p.bear_rate + {_BALLS}) * {_since(_BEAR_END, *ends, **after)})")


_FEAST, _NOW = (f"EXTRACT(EPOCH FROM {moment})::float8" for moment in ("GREATEST(p.last_tick, %(start)s, %(party)s)", "%(until)s"))


def _clean_for(age: str) -> str:
    return f"({age} - POWER(GREATEST(0, LEAST({age}, {SHINE_DIRTY})), 2) / {2 * SHINE_DIRTY} - GREATEST(0, {age} - {SHINE_DIRTY}))"


_EACH = "FROM (SELECT value::float8 AS v FROM jsonb_each_text(p.shine)) t"



def _shine_mean(*ends: str) -> str:
    """How clean the treasures were on average (0 to 1) since the last visit, until the first of these ends. As shine_mean()."""
    last = f"EXTRACT(EPOCH FROM LEAST({', '.join(('%(until)s', *ends))}))::float8"
    return (f"CASE WHEN {last} > {_FEAST} THEN COALESCE((SELECT AVG({_clean_for(f'({last} - v)')} - {_clean_for(f'({_FEAST} - v)')}) {_EACH}), 0) "
            f"/ ({last} - {_FEAST}) ELSE 0 END")


# And right now, as shine_now()
_SHINE_NOW = f"COALESCE((SELECT AVG(1 - LEAST(1, GREATEST(0, ({_NOW} - v) / {SHINE_DIRTY}))) {_EACH}), 0)"

_SINCE = "GREATEST(p.last_tick, %(start)s)"


def _bells_mean(*ends: str) -> str:
    """The divine bells rung on average since the last visit, until the first of these ends. As bells_mean()."""
    last = f"LEAST({', '.join(('%(until)s', *ends))})"
    return (f"CASE WHEN {last} > {_SINCE} THEN COALESCE((SELECT SUM(GREATEST(0, EXTRACT(EPOCH FROM ({last} - GREATEST(b.at, {_SINCE}))))) FROM event_bells b WHERE b.event_key = %(k)s), 0)::float8 "
            f"/ EXTRACT(EPOCH FROM ({last} - {_SINCE}))::float8 ELSE 0 END")


def _with_shared(*ends: str) -> str:
    """What the village made alone in this time, with the New Year, the clean treasures and the divine bells. As _shared()."""
    return (f"(({PARTY_BONUS!r}::float8 + %(shine)s::float8 * {_shine_mean(*ends)}) * {_base(*ends, after='%(party)s')} "
            f"+ {EVE_BONUS!r}::float8 * {_base(*ends, after='%(eve)s')} "
            f"+ (1 + {BELL_BONUS!r}::float8 * {_bells_mean(*ends)}) * {_base(*ends)})")


# Everything since the last visit: the fireworks of the sled count a share more of all of it while they last
# (and the lively village the same, from its start to some hours after the last visit)
_LIVELY_END = f"p.last_tick + INTERVAL '{LIVELY_SECONDS} seconds'"
_GAINED = (f"({_with_shared()} + {SLED_BONUS!r}::float8 * {_with_shared(_SLED_END)} + CASE WHEN LEAST(%(until)s, {_LIVELY_END}) > GREATEST({_SINCE}, %(lively)s) THEN {LIVELY_BONUS!r}::float8 * "
           f"({_with_shared(_LIVELY_END)} - CASE WHEN {_SINCE} < %(lively)s THEN {_with_shared(_LIVELY_END, '%(lively)s')} ELSE 0 END) ELSE 0 END)")
_SHARED_NOW = (f"(1 + {BELL_BONUS!r}::float8 * (SELECT COUNT(*) FROM event_bells b WHERE b.event_key = %(k)s) + CASE WHEN %(until)s >= %(party)s THEN {PARTY_BONUS!r}::float8 + %(shine)s::float8 * {_SHINE_NOW} ELSE 0 END"
               f" + CASE WHEN %(until)s >= %(eve)s THEN {EVE_BONUS!r}::float8 ELSE 0 END)")
_PARTY_NOW = (f"({_SHARED_NOW} * (1 + CASE WHEN p.sled_until > %(until)s THEN {SLED_BONUS!r}::float8 ELSE 0 END "
              f"+ CASE WHEN %(until)s >= %(lively)s AND {_LIVELY_END} > %(until)s THEN {LIVELY_BONUS!r}::float8 ELSE 0 END))")
_BEAR_NOW = "CASE WHEN p.bear_until > %(until)s THEN p.bear_rate ELSE 0 END"  # without the snowballs: the same figure page open or closed
_RANKED = ("WITH r AS (SELECT p.user_id, p.total + " + _GAINED + " AS score, (p.per_second * " + _EXTRA_NOW + " + " + _BEAR_NOW + ") * " + _PARTY_NOW + " AS per_second, p.total_at, p.last_tick, "
           # Marked by the admin (app/events/elves.py), without a pact: out of the places, ranked among themselves (own). The
           # marks made before the pact existed only count once the event is over
           "COALESCE((m.level IS NOT NULL OR %(final)s) AND (m.signed_at IS NULL OR m.broken_at IS NOT NULL) AND m.user_id IS NOT NULL, FALSE) AS elf, "
           "COALESCE(m.signed_at IS NOT NULL AND m.broken_at IS NULL AND m.forgiven_at IS NULL, FALSE) AS pact, p.user_id = %(owner)s AS owner FROM event_players p "
           "LEFT JOIN event_marks m ON m.event_key = p.event_key AND m.user_id = p.user_id WHERE p.event_key = %(k)s), "
           "fair AS (SELECT r.*, ROW_NUMBER() OVER (PARTITION BY elf, owner, pact ORDER BY score DESC, total_at ASC, user_id ASC) AS clean "
           "FROM r WHERE score > 0), "
           # The podium is kept for who never cheated; from the next place on, only the score counts. The admin of the game made
           # it (they know every bonus in advance): out of the places, numbered after the others so that nobody loses one
           "ranked AS (SELECT fair.*, ROW_NUMBER() OVER (ORDER BY elf, owner, pact OR clean > " + str(PODIUM) + ", score DESC, total_at ASC, user_id ASC) AS place, "
           "ROW_NUMBER() OVER (PARTITION BY elf ORDER BY score DESC, total_at ASC, user_id ASC) AS own, "
           "COUNT(*) OVER () AS players FROM fair) ")
# What Santa took with the pacts: still counted in the shared goal
_TAKEN = "(SELECT COALESCE(SUM(taken), 0) FROM event_marks WHERE event_key = %(k)s)"


def on_podium(place: int, pact: bool) -> bool:
    """A place of the top 10 that earns its badge (with too few players, the podium could hold who may not be there)."""
    return place <= TOP and not (pact and place <= PODIUM)


def taken() -> float:
    rows = safe_rows("SELECT " + _TAKEN, {"k": KEY})
    return float(rows[0][0]) if rows else 0.0


def _params(now: datetime | None = None, **extra) -> dict:
    """final: the players marked before the pact existed are set apart too (once the event is over; the preview asks for it)."""
    now = now or utc_now()
    first, last = star_window(now)
    stars = now - timedelta(seconds=ONLINE_SECONDS) if first <= now < last and now < end() and not extra.get("final") else None
    return {"k": KEY, "stars": stars, "owner": int(Config.GAME_ADMIN_USER_ID or 0), "start": start(), "party": party_at(), "eve": eve_at(), "lively": lively_at(), "shine": SHINE_BONUS, "until": max(start(), min(now, end())), "final": now >= end(), **extra}


NEAR = 2  # players shown just above and below the member, outside the top
# A player is online while their game page is open and shown: it syncs every 30 seconds (and every few seconds
# when clicking), and each sync moves last_tick to now
ONLINE_SECONDS = 75


def _tags(elf: bool, pact: bool, owner: bool) -> dict:
    """What sets a line of the ranking apart (only what is true)."""
    return {key: True for key, on in (("elf", elf), ("pact", pact and not elf), ("owner", owner and not elf)) if on}


GROUPS = ("all", "nice", "naughty")
_IN_GROUP = "(%(group)s = 'all' OR elf = (%(group)s = 'naughty'))"


def standings(user_id: int | None = None, limit: int = 10, page: int = 1, final: bool | None = None, group: str = "all") -> dict:
    """Ranking on the snowflakes collected during the event (spending never costs places), production of closed pages
    included: the best players (top), the member and the NEAR players above and below them when they are further down
    (around), how many play. rate is the live production per second, so the page can keep counting between two
    refreshes. online: the player has the game open right now; online_count: how many players do. The play time stays
    private: only the member's own game gives it (_view). page: the lines (page - 1) x limit + 1 to page x limit in
    top; the near players only come with the first page. elf: marked (final: as once the event is over): rank is then
    their place among the marked players, never one of the ranking. pact: in the ranking, off the podium.
    owner: the admin of the game, shown where their snowflakes put them, without a place (rank 0).
    group: nice, naughty, or all: the nice ones in the order of their places, the naughty ones among them where their
    snowflakes would put them. pos: the line in this list; count: its lines, counts: those of each group."""
    page = max(1, int(page or 1))
    rows = safe_rows(
        _RANKED + ", shown AS (SELECT g.*, ROW_NUMBER() OVER (ORDER BY floor DESC, elf, owner, place) AS pos "
        "FROM (SELECT ranked.*, MIN(score) OVER (PARTITION BY elf, owner ORDER BY place) AS floor FROM ranked WHERE " + _IN_GROUP + ") g) "
        "SELECT k.user_id, " + NAME + ", k.score, k.per_second, CASE WHEN k.elf THEN k.own WHEN k.owner THEN 0 ELSE k.place END, n.players, "
        "k.last_tick >= %(seen)s, n.online, " + HAS_PROFILE + ", n.mine, k.elf, k.pact, k.owner, k.pos, n.naughty "
        "FROM (SELECT COUNT(*) AS players, COUNT(*) FILTER (WHERE elf) AS naughty, (SELECT place FROM ranked WHERE user_id = %(u)s AND NOT elf AND NOT owner) AS mine, "
        "(SELECT pos FROM shown WHERE user_id = %(u)s) AS line, "
        "COUNT(*) FILTER (WHERE last_tick >= %(seen)s) AS online FROM ranked) n "
        "LEFT JOIN shown k ON k.pos BETWEEN %(skip)s + 1 AND %(skip)s + %(limit)s "
        "OR (%(first)s AND k.pos BETWEEN n.line - %(near)s AND n.line + %(near)s) "
        "" + JOIN_NAMES + " ORDER BY k.pos",
        _params(group=group, limit=limit, u=user_id or 0, near=NEAR, seen=utc_now() - timedelta(seconds=ONLINE_SECONDS),
                skip=(page - 1) * limit, first=page == 1, **({} if final is None else {"final": final})))
    live = status() == "open"
    skip = (page - 1) * limit
    lines = [{"rank": int(r[5]), "user_id": str(r[0]), "name": r[1] or str(r[0]), "avatar": r[2], "total": float(r[3]),
              "rate": float(r[4]) if live else 0.0, "online": bool(live and r[7]), "profile": bool(r[9]), "pos": int(r[14]), **_tags(*r[11:14])} for r in rows if r[0] is not None]
    players, naughty = (int(rows[0][6]), int(rows[0][15])) if rows else (0, 0)
    counts = {"all": players, "nice": players - naughty, "naughty": naughty}
    me = next((line for line in lines if user_id and line["user_id"] == str(user_id)), None)
    mine = rows[0][10] if rows else None  # the member's place, even when their line is on another page
    in_page = lambda line: skip < line["pos"] <= skip + limit  # noqa: E731
    return {"top": [line for line in lines if in_page(line)], "around": [line for line in lines if not in_page(line)],
            "me": me, "place": int(mine) if mine else None, "players": players, "page": page, "group": group, "count": counts[group], "counts": counts,
            "online": int(rows[0][8] or 0) if rows and live else 0}


def producers(user_id: int | None = None, limit: int = 10, page: int = 1, group: str = "all") -> dict:
    """Who makes the most snowflakes per second right now (live event only): the best producers, and the member's own
    line when further down. Same line shape as standings(), rank being the place by production, the marked
    players apart (group: as there)."""
    page = max(1, int(page or 1))
    if status() != "open":
        return {"top": [], "around": [], "count": 0}
    rows = safe_rows(
        _RANKED + "SELECT k.user_id, " + NAME + ", k.score, k.per_second, CASE WHEN k.owner AND NOT k.elf THEN 0 ELSE k.rank END, k.last_tick >= %(seen)s, " + HAS_PROFILE + ", k.producing, k.elf, k.pact, k.owner, k.by_rate "
        "FROM (SELECT ranked.*, ROW_NUMBER() OVER (ORDER BY per_second DESC, score DESC, user_id ASC) AS by_rate, "
        "ROW_NUMBER() OVER (PARTITION BY elf, owner ORDER BY per_second DESC, score DESC, user_id ASC) AS rank, "
        "COUNT(*) OVER () AS producing "
        "FROM ranked WHERE per_second > 0 AND " + _IN_GROUP + ") k " + JOIN_NAMES + " "
        "WHERE k.by_rate BETWEEN %(skip)s + 1 AND %(skip)s + %(limit)s OR (%(first)s AND k.user_id = %(u)s) ORDER BY k.by_rate",
        _params(group=group, limit=limit, u=user_id or 0, seen=utc_now() - timedelta(seconds=ONLINE_SECONDS),
                skip=(page - 1) * limit, first=page == 1))
    skip = (page - 1) * limit
    lines = [{"rank": int(r[5]), "user_id": str(r[0]), "name": r[1] or str(r[0]), "avatar": r[2], "total": float(r[3]),
              "rate": float(r[4]), "online": bool(r[6]), "profile": bool(r[7]), "pos": int(r[12]), **_tags(*r[9:12])} for r in rows]
    return {"top": [line for line in lines if skip < line["pos"] <= skip + limit],
            "around": [line for line in lines if not skip < line["pos"] <= skip + limit], "count": int(rows[0][8]) if rows else 0}


def making(user_ids: set[int]) -> dict[str, dict]:
    """What the rate of these players is made of, for the ranking (live event only): village and bear before what the letter
    from Santa changes, percent and bonus: that change (nice elves: more, pact: less, letter not read yet: -100), stars: what
    the evening of the stars adds (None: not now), party: the percent of the New Year, the clean treasures and the divine bells,
    and what they add to all that (bonus), honey: its percent per click of the bear, and all it brings, these bonuses included;
    sled and fires: the percent of the fireworks, and what they add to everything before them; lively: the same for the lively village. rate: the sum, the figure of the ranking. click: one click; clicks: what their own clicks made a second over the last 10 to 20
    minutes, without the short bonuses (None with the bear awake: it takes the whole click limit)."""
    now = utc_now()
    if status(now) != "open" or not user_ids:
        return {}
    out, ringing, starry = {}, BELL_BONUS * len(_bells()), _params(now)["stars"]
    for user_id, held, nice_until, bear_until, clicks, clicks_then, then, honey_until, honey_x, sled_until, shine, seen in safe_rows(
            "SELECT p.user_id, p.upgrades, p.nice_until, p.bear_until, p.clicks, s.clicks, s.at, p.honey_until, p.honey_x, p.sled_until, p.shine, p.last_tick FROM event_players p "
            "LEFT JOIN LATERAL (SELECT clicks, at FROM event_snapshots WHERE event_key = p.event_key AND user_id = p.user_id "
            "AND at BETWEEN %s AND %s ORDER BY at DESC LIMIT 1) s ON TRUE WHERE p.event_key = %s AND p.user_id = ANY(%s)",
            (now - timedelta(minutes=2 * SNAPSHOT_MINUTES + 5), now - timedelta(minutes=SNAPSHOT_MINUTES), KEY, list(user_ids))):
        levels = held if isinstance(held, dict) else json.loads(held or "{}")
        cut = levels.pop(PACT, 0)
        click, village = rates(levels)
        bear = bear_rate(levels) if bear_until and bear_until > now else 0.0
        left = 1 - cut / 100
        nice = NICE_BONUS if nice_until and nice_until > now else 0.0
        honey = honey_x if honey_until and honey_until > now else 0.0
        stars = STAR_BONUS if starry and seen >= starry and "duo_stardust" in duos_found(levels) else 0.0
        plain = village * left * (1 + nice + stars) + bear * left
        tidy = SHINE_BONUS * shine_now(shine if isinstance(shine, dict) else json.loads(shine or "{}"), now) if party(now) else 0.0
        year, fires = year_bonus(now), SLED_BONUS if sled_until and sled_until > now else 0.0
        shared = 1 + year + tidy + ringing
        more = village * left * (1 + nice + stars) * BEAR_CLICKS * honey * shared
        lively = LIVELY_BONUS if lively_left(seen, now) else 0.0
        rate = (plain * shared + more) * (1 + fires + lively)  # as _RANKED
        owner = {"owner": True} if user_id == int(Config.GAME_ADMIN_USER_ID or 0) else {}  # told in the tooltip: out of the places
        out[str(user_id)] = {**owner, "village": village, "bear": bear, "percent": -cut if cut else round(nice * 100), "bonus": village * left * (1 + nice) + bear * left - village - bear, "rate": rate,
                             "stars": {"percent": round(stars * 100), "bonus": village * left * stars} if stars else None,
                             "party": {"year": round(year * 100), "shine": round(tidy * 100, 2), "sled": round(fires * 100), "bells": round(ringing * 100), "fires": rate * fires / (1 + fires + lively), "bonus": plain * (shared - 1)} if (year or fires or ringing) and rate else None,
                             "lively": {"percent": round(lively * 100), "bonus": rate * lively / (1 + fires + lively)} if lively and rate else None,
                             "honey": {"percent": round(honey * 100, 4), "bonus": more} if more else None,
                             "click": click * left, "clicks": None if bear else min(MAX_CLICKS_PER_SECOND, max(0, clicks - clicks_then) / (now - then).total_seconds()) * click * left if then else 0.0}
    return out


def goal_steps() -> tuple[float, ...]:
    """What each step of the shared goal asks for."""
    return COMMUNITY_GOAL, COMMUNITY_GOAL_2, COMMUNITY_GOAL_3, COMMUNITY_GOAL_4


def steps_reached(total: float) -> int:
    return sum(total >= goal for goal in goal_steps())


def community() -> dict:
    """Shared goal: snowflakes collected by all the players together (live), and how fast it grows."""
    rows = safe_rows(_RANKED + "SELECT COALESCE(SUM(score), 0) + " + _TAKEN + ", COALESCE(SUM(per_second), 0) FROM ranked", _params())
    total, rate = (float(rows[0][0]), float(rows[0][1])) if rows else (0.0, 0.0)
    reached, goals = steps_reached(total), goal_steps()
    step = min(reached + 1, len(goals))
    return {"total": total, "rate": rate if status() == "open" else 0.0, "step": step,
            "reached": reached, "goal": goals[step - 1]}


def ranking(limit: int = 10) -> list[dict]:
    """Best players, by live total, then who got there first."""
    return standings(None, limit)["top"]


def rank_of(user_id: int) -> tuple[int | None, int]:
    """(place of the member or None, number of players with at least one snowflake)."""
    view = standings(user_id, 0)
    return view["place"], view["players"]


SETTLE_SECONDS = 10  # after the end: the last requests are written before the final figures are read


def settled(now: datetime | None = None) -> bool:
    """The event is over and its figures are final."""
    return (now or utc_now()) >= end() + timedelta(seconds=SETTLE_SECONDS)


def _keep_facts(final: dict, together: float) -> None:
    """Written with the badges of each player: what their tooltip tells about their game (app/events/badges.py)."""
    rows = db.execute_sql(_RANKED + "SELECT r.user_id, r.score, r.place, r.own, r.elf, r.owner, r.players, e.created_at, e.clicks, e.play_seconds, "
                          "LEAD(r.score) OVER (ORDER BY r.place) FROM ranked r JOIN event_players e ON e.event_key = %(k)s AND e.user_id = r.user_id ORDER BY r.place", final).fetchall()
    # Each step of the shared goal: when it was reached, as told by the snapshots (nothing for a step older than them),
    # and the first one that was not (the players knew it)
    seen = db.execute_sql("SELECT s.at, SUM(s.score) + (SELECT COALESCE(SUM(taken), 0) FROM event_marks m WHERE m.event_key = %(k)s AND m.signed_at <= s.at) "
                          "FROM event_snapshots s WHERE s.event_key = %(k)s GROUP BY s.at ORDER BY s.at", final).fetchall()
    steps = []
    for goal in goal_steps():
        first = next((n for n, (_at, total) in enumerate(seen) if total >= goal), None)
        steps.append({"goal": goal, "done": together >= goal, "at": seen[first][0].isoformat() if first and together >= goal else None})
        if together < goal:
            break
    for user_id, score, place, own, elf, owner, players, since, clicks, play, after in rows:
        facts = {"since": since.isoformat(), "place": None if owner else own if elf else place, "players": players, "clicks": clicks, "play": play, "elf": bool(elf),
                 "share": score / together if together else 0, "steps": steps}
        if place == 1 and after and not elf and not owner:
            facts["lead"] = score / after - 1
        db.execute_sql("UPDATE event_badges SET facts = %s WHERE event_key = %s AND user_id = %s", (json.dumps(facts), KEY, user_id))


def caught() -> set[int]:
    """Every player marked one day, whatever came next (pact signed, forgiven, still naughty): the mechanical badge instead of the participant one."""
    return {int(r[0]) for r in safe_rows("SELECT user_id FROM event_marks WHERE event_key = %s", (KEY,))}


def badge_plan() -> dict:
    """Who earns which badge, without writing anything: award() hands out exactly this, and the admin page shows it. rows: (user_id, badge,
    rank, total); players: everybody with a snowflake, in the order of the ranking; together: the total of all. Before the end: as if it ended now."""
    final = _params(min(utc_now(), end()))
    players = [{"id": int(r[0]), "score": float(r[1]), "place": int(r[2]), "own": int(r[3]), "elf": bool(r[4]), "pact": bool(r[5]), "owner": bool(r[6])}
               for r in db.execute_sql(_RANKED + "SELECT user_id, score, place, own, elf, pact, owner FROM ranked ORDER BY place", final).fetchall()]
    together = float(sum(p["score"] for p in players)) + taken()
    step, rows, mechanical = steps_reached(together), [], caught()
    in_ranking = [p for p in players if p["score"] >= PARTICIPANT_MIN]
    for p in in_ranking:
        names = ["elf" if p["id"] in mechanical else "participant"]
        # Shared goal reached by everyone together: a badge for every participant, a better one at each step, instead of the one before
        if step:
            names.append("together" + (str(step) if step > 1 else ""))
        rows += [(p["id"], name, None, p["score"]) for name in names]
    for place, p in enumerate([p for p in in_ranking if not p["elf"] and not p["owner"]][:TOP], start=1):
        if on_podium(place, p["pact"]):
            rows.append((p["id"], f"top{place}", place, p["score"]))
    rows += [(ace["user_id"], kind, 1, ace["score"]) for kind, ace in aces().items()]
    return {"rows": rows, "players": players, "together": together}


def award(again: bool = False) -> bool:
    """Hand out the badges once the event is over, when the admin of the game asks for it (admin page, "Badges"):
    they check the marked players first. Safe to run again: nothing is given twice. again: work them out once more, after
    a change of the marks (the figures no longer move, so only the badges of the ranking may differ)."""
    if status() != "closed":
        return False
    with db.atomic():
        db.execute_sql("SELECT pg_advisory_xact_lock(727031986443)")  # one worker at a time
        done = db.execute_sql("SELECT 1 FROM event_badges WHERE event_key = %s LIMIT 1", (KEY,)).fetchone()
        if done and not again:
            return True
        db.execute_sql("DELETE FROM event_badges WHERE event_key = %s", (KEY,))
        # Final totals: what each village made until the end counts, even if the page was never opened again
        plan = badge_plan()
        for row in plan["rows"]:
            db.execute_sql("INSERT INTO event_badges (event_key, user_id, badge, rank, total) VALUES (%s, %s, %s, %s, %s)", (KEY, *row))
        _keep_facts(_params(end()), plan["together"])
        for kind, ace in aces().items():
            db.execute_sql("UPDATE event_badges SET facts = %s WHERE event_key = %s AND user_id = %s AND badge = %s",
                           (json.dumps({"at": ace["at"], "lead": ace["lead"]}), KEY, ace["user_id"], kind))
    log.info("Christmas event badges handed out: %d", len(plan["rows"]))
    return True


# Timeline at the end of the event: a snapshot of every ranked player every SNAPSHOT_MINUTES (migration 0006)
SNAPSHOT_MINUTES = 10


def snapshot_slot(now: datetime) -> datetime:
    """Start of the snapshot slot of this moment (every worker gets the same one)."""
    return now.replace(minute=now.minute - now.minute % SNAPSHOT_MINUTES, second=0, microsecond=0)


def snapshot(now: datetime | None = None) -> int:
    """Write the snapshot of the current slot, figures brought to this moment. Just after the end, the last one is
    written at the exact end, with the final figures. Several workers may try: the first one writes it. Rows written
    (0: already done, or not during the event)."""
    now = now or utc_now()
    if now < start() or now > end() + timedelta(minutes=2 * SNAPSHOT_MINUTES):
        return 0
    at = snapshot_slot(now) if now <= end() else end()
    params = _params(now, at=at)
    cur = db.execute_sql(
        _RANKED + "INSERT INTO event_snapshots (event_key, at, user_id, score, flakes, per_second, clicks, upgrades) "
        "SELECT %(k)s, %(at)s, k.user_id, k.score, p.flakes + " + _GAINED + ", k.per_second, p.clicks, p.upgrades "
        "FROM ranked k JOIN event_players p ON p.event_key = %(k)s AND p.user_id = k.user_id "
        "ON CONFLICT DO NOTHING", params)
    return cur.rowcount or 0


def init_christmas(app) -> None:
    """Background job: the snapshots of the timeline (every worker checks, one does it)."""
    if not app.config.get("TESTING"):
        start_periodic("christmas-snapshot", 60, snapshot, first_delay=20)
        from app.events.elves import tell_old  # it imports this module
        start_periodic("christmas-letters", 15, tell_old, first_delay=3)


# ------------------------------------------------------------------------------------------- the hourglass sprite

# Style of the hourglass: "frost" (icy caps, icicles), "candy" (candy cane frame) or "royal" (golden caps, star)
HOURGLASS_STYLE = "frost"
SPRITE_COLORS = {"b": ("#9fd3ff", 0.2), "g": "#9fd3ff", "h": "#f4f8ff", "s": "#eef6ff", "S": "#c9dcf2", "I": "#bfe3ff",
                 "i": "#7ebef0", "W": "#f4f8ff", "C": "#9fe7ff", "L": "#ffffff", "R": "#e5483a", "r": "#a8322a",
                 "G": "#2fae62", "Y": "#f5c542", "y": "#c99a2e", "F": "#fff2be"}


def _glass(grid: list, w: int, top: int, neck: int, bottom: int, widest: int) -> None:
    """Curved glass bulbs, a light streak on the left, snow in the top bulb, a mound at the bottom."""
    cx = w // 2
    for y in range(top, bottom + 1):
        t = min(1.0, abs(y - neck) / ((neck - top) if y <= neck else (bottom - neck)))  # 1 at the caps, 0 at the neck
        half = max(1, round(1 + (widest - 1) * (1 - (1 - t) ** 1.8) ** 0.55))
        for x in range(cx - half, cx + half + 1):
            grid[y][x] = "b"
        grid[y][cx - half] = grid[y][cx + half] = "g"
        if half > 3 and y % 3:
            grid[y][cx - half + 1] = "h"
        if top + 4 <= y < neck - 1:
            for x in range(cx - half + 2, cx + half - 1):
                grid[y][x] = "s"
        if y > bottom - 7:
            mound = min((y - (bottom - 7)) * 2, half - 1)
            for x in range(cx - mound, cx + mound + 1):
                grid[y][x] = "S" if x == cx - mound else "s"
    for y in range(neck - 1, bottom - 6):
        grid[y][cx] = "s"


def _sprite_rows(style: str | None = None) -> list[str]:
    """25 x 36 pixel hourglass in the chosen style."""
    style = style or HOURGLASS_STYLE
    w, h = 25, 36
    g = [["." for _ in range(w)] for _ in range(h)]
    cx = w // 2
    if style == "candy":
        _glass(g, w, 5, 18, 31, 9)
        for x in range(1, w - 1):
            for y in (3, 4, 32, 33):
                g[y][x] = "R" if (x + y) % 4 < 2 else "W"
        for y in range(5, 32):
            for x in (1, w - 2):
                g[y][x] = "R" if y % 4 < 2 else "W"
        for x, y in [(cx - 3, 1), (cx - 2, 1), (cx - 3, 2), (cx - 2, 2), (cx - 1, 2), (cx + 1, 2), (cx + 2, 1), (cx + 3, 1),
                     (cx + 2, 2), (cx + 3, 2), (cx - 1, 0), (cx + 1, 0)]:
            g[y][x] = "G"
        g[2][cx] = "Y"
        for x in range(2, w - 2):
            g[34][x] = "r"
    elif style == "royal":
        _glass(g, w, 6, 18, 31, 10)
        for x in range(2, w - 2):
            g[4][x], g[5][x], g[32][x], g[33][x], g[34][x] = "Y", "y", "Y", "Y", "y"
        for x, top_gem, bottom_gem in [(5, "R", "G"), (12, "G", "R"), (19, "R", "G")]:
            g[4][x], g[33][x] = top_gem, bottom_gem
        for x, y in [(cx, 0), (cx - 1, 1), (cx, 1), (cx + 1, 1), (cx - 2, 2), (cx - 1, 2), (cx + 1, 2), (cx + 2, 2), (cx - 1, 3), (cx + 1, 3)]:
            g[y][x] = "Y"
        g[2][cx] = "F"
    else:  # frost
        _glass(g, w, 6, 18, 31, 10)
        for x in range(1, w - 1):
            g[4][x], g[5][x], g[32][x], g[33][x], g[34][x] = "I", "i", "I", "i", "I"
        for x in range(3, w - 3):
            g[3][x] = "W"
        for x in range(6, w - 6):
            g[2][x] = "W"
        for x in (2, 5, 9, 15, 19, 22):  # icicles under the top cap
            if g[6][x] == ".":
                g[6][x] = "i"
            if x in (5, 19) and g[7][x] == ".":
                g[7][x] = "i"
        for dx, dy in [(0, 0), (0, -1), (0, 1), (-1, 0), (1, 0)]:
            g[1 + dy][cx + dx] = "L" if (dx, dy) == (0, 0) else "C"
    return ["".join(r) for r in g]


def sprite_svg(cell: int = 12) -> str:
    rows = _sprite_rows()
    paths = []
    for ch, color in SPRITE_COLORS.items():
        d = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(rows) for x, c in enumerate(row) if c == ch)
        if d:
            color, opacity = color if isinstance(color, tuple) else (color, None)
            paths.append(f'<path d="{d}" fill="{color}"{f" fill-opacity=\"{opacity}\"" if opacity else ""}/>')
    w, h = len(rows[0]), len(rows)
    return (f'<svg class="xm-sprite" width="{w * cell}" height="{h * cell}" viewBox="0 0 {w} {h}" shape-rendering="crispEdges" '
            f'aria-hidden="true">{"".join(paths)}</svg>')
