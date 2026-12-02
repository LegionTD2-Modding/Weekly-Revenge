"""The challenge's attackers, how far the player strays from the AI, and the result line, apart so
they can be tested without the game."""
import math


def attackers(wave_unit, wave_count, mercenaries):
    """The unit types that attack, in the order they come: the wave's, then the mercenaries the
    winner received."""
    return [wave_unit] * wave_count + list(mercenaries)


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


def result(week, winner, leak_percent, ordered, strayed):
    """The line shown at the end: a win is any leak. Fewer units ordered and less deviation (seconds
    in control, weighted by how far each strayed from the AI) rank higher; a bigger leak ranks
    higher."""
    outcome = "WIN" if leak_percent > 0 else "LOSS"
    return (f"Weekly Revenge {week} vs {winner}: {outcome}, {ordered} unit{'s' if ordered != 1 else ''} ordered, "
            f"deviation {strayed:.1f}, leak {leak_percent:.0f}%")


# The doodads that cover the lane's spawn, by the words in their path: the 2v2 map's
# `DoodadsV2/Props/Cave_1` and `DoodadsV1/_CAVE1`, and the ivy over its mouth
# (`DoodadsV2/Props/Vines_1`), for lane 1.
COVER_WORDS = ("cave", "vines")


def covers_spawn(path):
    """Whether a doodad at this path is part of the cave over the spawn or the ivy over its mouth,
    which hide the wave as it comes."""
    low = path.lower()
    return any(word in low for word in COVER_WORDS)
