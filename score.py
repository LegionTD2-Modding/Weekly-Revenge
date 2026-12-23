"""The challenge's attackers, its score, how far the player strays from the AI, and what the
player reads, apart so they can be tested without the game."""
import datetime
import math

MIMIC = "mimic_unit_id"


def attackers(wave_unit, wave_count, mercenaries):
    """The unit types that attack, in the order they come: the wave's, then the mercenaries the
    winner received as they walk (`arrivals`)."""
    return [wave_unit] * wave_count + arrivals(mercenaries)


def arrivals(mercenaries):
    """The mercenaries hired, as they come down the lane. A Mimic hired while another waits
    unmerged merges into it, as the barracks merges them: two make one Giga Mimic."""
    walking = []
    waiting = False
    for merc in mercenaries:
        if merc == MIMIC and waiting:
            waiting = False
            continue
        waiting = waiting or merc == MIMIC
        walking.append(merc)
    return walking


def score_of(leak_percent):
    """A run's score: the share of the wave still walking when it leaked (the mercenaries count on
    top of the wave, so it can pass 100), and 0 when the build held. The winner's score is theirs."""
    return max(0, round(leak_percent))


def verdict(score, goal, best):
    """How a run's score reads against the goal and the player's best before it, as the weekly
    challenge tells it: "short" (the goal stands), "beat" (the goal falls for the first time),
    "record" (a new best past the goal) or "behind" (past the goal, short of the best)."""
    if score <= goal:
        return "short"
    if score <= best:
        return "behind"
    return "beat" if best <= goal else "record"


def celebration(score, goal, best):
    """What the screen shows for a run: "first" when the goal falls for the first time, "record" for
    any other new best, None for the rest."""
    if score <= best:
        return None
    return "first" if verdict(score, goal, best) == "beat" else "record"


# The game's own images for each verdict.
IMAGES = {"short": "icons/Leaked.png", "beat": "icons/LeakedThem.png", "record": "icons/LeakedThem.png", "behind": "icons/LeakedThem.png"}

# The weekly challenge's colours: its chat lines, the names and numbers they pick out, a score
# short of the goal, and a score past it.
BLUE = "#60cbdd"
GOLD = "#ffe991"
YELLOW = "#ffff00"
GREEN = "#8ff110"


# What the player reads comes as parts, `(text, colour)`, a colour of None keeping the line's own.

def plain(parts):
    """The parts' text, without their colours."""
    return "".join(text for text, _ in parts)


def message(kind, score, goal, best, winner):
    """The parts of the line shown after a run, in the weekly challenge's words and colours."""
    name = (winner, GOLD)
    if kind == "short":
        return [("Oh no! Your score of ", None), (str(score), YELLOW), (f" did not beat the goal of {goal} set by ", None), name, (".", None)]
    if kind == "beat":
        return [("Congratulations! Your score of ", None), (str(score), GREEN), (f" beat the goal of {goal} set by ", None), name, (".", None)]
    if kind == "record":
        return [(f"Congratulations! You set a new personal record with a score of {score}!", None)]
    return [(f"Your score of {score} beat ", None), name, (", but didn't beat your earlier score of ", None), (str(best), GREEN), (".", None)]


def run_line(leak_percent, ordered, strayed):
    """The chat line after a run: what leaked, the score, the units ordered and the deviation."""
    score = score_of(leak_percent)
    how = (f"Your attackers leaked with {leak_percent:.0f}% of the wave still walking, giving you a score of {score}."
           if leak_percent > 0 else "The winner's build held the whole wave, giving you a score of 0.")
    return f"{how} {ordered} unit{'s' if ordered != 1 else ''} ordered, deviation {strayed:.1f}."


def welcome(winner, wave_number):
    """The parts of the chat's welcome, as the weekly challenge's: who won, when, and the score to
    beat."""
    goal = score_of(winner.get("leakPercent", 0))
    played = played_on(winner.get("timestamp", ""))
    when = [(" on ", None), (played, GOLD)] if played else []
    advice = ("Their wave and the mercenaries they received are yours: if your attack leaks more, you beat them. "
              "Select attackers, then right-click the ground to send them there or a fighter to attack it. Your "
              "orders come again on the next try. Your best score and its orders stay until the next weekly challenge.")
    return ([("Welcome to Weekly Revenge! This build won last week's weekly challenge for ", None),
             (winner.get("displayName", "???"), GOLD), (f", a {winner.get('rating', 0)} player", None)] + when
            + [(". It let ", None), (f"{goal}%", GOLD), (f" of wave {wave_number} through, giving them a score of ", None),
               (str(goal), GOLD), (". " + advice, None)])


def played_on(timestamp):
    """A challenge's date as the game writes it, "Thursday, 03 December 2026"; empty when the
    timestamp is not a date."""
    try:
        return datetime.date.fromisoformat(str(timestamp)[:10]).strftime("%A, %d %B %Y")
    except ValueError:
        return ""


def deviation(order, choice, x, z):
    """How far one moment of an ordered unit strays from what its AI would do, from 0 to 1.

    `order` is the player's last order: `("attack", unit_id)`, `("move", x, z)`, or None (it
    stands). `choice` is the AI's: `(target_id or None, x, z)`, or None when it would do nothing.
    `(x, z)` is where the unit stands. Attacking the AI's target is 0, another target 1; moving
    counts the angle between the two directions, 180 degrees being 1; standing while the AI would
    act is 1, and acting while it would stand is 1 too."""
    if choice is None:
        return 0.0 if order is None else 1.0
    if order is None:
        return 1.0
    target, cx, cz = choice
    if order[0] == "attack":
        return 0.0 if target is not None and order[1] == target else 1.0
    ax, az = cx - x, cz - z
    px, pz = order[1] - x, order[2] - z
    if math.hypot(ax, az) == 0 or math.hypot(px, pz) == 0:
        return 0.0 if math.hypot(ax, az) == math.hypot(px, pz) else 1.0
    cosine = (ax * px + az * pz) / (math.hypot(ax, az) * math.hypot(px, pz))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine)))) / 180.0


# The doodads that cover the lane's spawn, by the words in their path: the 2v2 map's
# `DoodadsV2/Props/Cave_1` and `DoodadsV1/_CAVE1`, and the ivy over its mouth
# (`DoodadsV2/Props/Vines_1`), for lane 1.
COVER_WORDS = ("cave", "vines")


def covers_spawn(path):
    """Whether a doodad at this path is part of the cave over the spawn or the ivy over its mouth,
    which hide the wave as it comes."""
    low = path.lower()
    return any(word in low for word in COVER_WORDS)


def outermost(paths):
    """The paths with none of the others above them: hiding a doodad hides what it holds."""
    kept = set(paths)
    return [p for p in paths if not any(p.startswith(other + "/") for other in kept if other != p)]


def panel(winner, goal, best):
    """The Objectives panel's lines: what to do, how a try scores, and the two scores in the weekly
    challenge's words."""
    return [f"Lead the wave {winner} faced through their build. Leak more than their {goal}% to beat them.",
            ("Select attackers, then right-click a fighter to attack it or the ground to walk there. "
             "Each try gives your orders again."),
            "A leak scores the share of the wave still walking, the mercenaries on top. A held wave scores 0.",
            f"Your Best Score: {best}", f"{winner}'s Score: {goal}"]
