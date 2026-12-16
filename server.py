"""Server scope: the local server runs the mode. The winner's wave comes down the lane with the
mercenaries they received, hired at the barracks as the weekly challenge hires them. The game slows
down from the first attacker and pauses once all are on the lane: the player's orders given then
wait and play out as the game resumes. A leak scores the share of the wave still walking, as
the weekly challenge scores a leak; 2 s later the wave is reset for another try, with the orders
kept. A held wave scores 0. The game never ends: the player tries again for a better score."""
from proleak import log, modes

from .plan import PLAYER, Plan, fighter_key, target_of
from .score import arrivals, deviation, score_of

# The build phase waits for the player's start.
WAIT_SECONDS = 3600
# The legion the player is given: they build nothing, so the game's legion window does not ask.
LEGION = "element_builder_unit_id"
# The controls of the bottom bar closed to the player, past building and the barracks.
LOCKED = ("town", "king_upgrades", "rerolls", "selling")
LOCK_REASON = "The winner's build holds the lane"
# How often an ordered unit's orders are weighed against its AI's.
WEIGH_MS = 100
# The game runs at this speed from the first attacker until the last is on the lane.
SLOW = 0.25
# A leak is scored at once and the wave reset this long after, as in the weekly challenge.
RESET_AFTER_LEAK_MS = 2000
# A reset plays out the run's end this fast.
FAST = 8.0
# After a wave ends the server makes the fighters again; the next run waits until they stand.
FIGHTERS_BACK_MS = 3000

# The winner's attackers in the order they are known by (the wave's, then the mercenaries), the
# wave's own units (the wave of the player's lane) and the mercenaries hired at each start.
attacking = []
wave_units = []
hired = []
plan = Plan()
# phase: waiting (for a start), running, scored (a leak, the reset to come), resetting.
run = {"phase": "waiting", "began": 0, "units": [], "fighters": {}, "wave_ended": False}
# The player's best score at this challenge and the orders that made it (the client keeps them
# between games); the goal to beat.
best = {"score": 0, "orders": None, "goal": 0}
# Each ordered unit's last order, the deviation this run, and its timer while a unit follows an order.
orders = {}
strayed = {"total": 0.0}
weighing = {"timer": None}


@modes.on("game.started")
def nothing_to_pick_or_buy(ev):
    player = ev.game.player(PLAYER)
    player.pick_legion(LEGION)
    for control in LOCKED:
        player.lock(control, LOCK_REASON)


# The client scope's messages: the winner's build, the panel's buttons, and orders.
@modes.heard("winner")
def winner(ev):
    ev.game.load_build(ev.data["build"])
    attacking[:] = ev.data["attackers"]
    hired[:] = ev.data.get("mercenaries", [])
    wave_units[:] = attacking[:len(attacking) - len(arrivals(hired))]
    plan.clear()
    best.update(score=0, orders=None, goal=int(ev.data["goal"]))
    kept = ev.data.get("best")
    if kept:
        restored = Plan()
        restored.load(kept["orders"])
        best.update(score=int(kept["score"]), orders=restored.copy())
    run.update(phase="waiting")
    weighing["timer"] = None
    tell_state(ev.game)
    log.info(f"REVENGE winner's build loaded, {len(attacking)} attackers wait for the start, goal {best['goal']}")


@modes.heard("start")
def start(ev):
    if run["phase"] == "waiting":
        begin(ev.game)


@modes.heard("reset")
def reset_wave(ev):
    """The wave is reset without a score, as the weekly challenge's Reset wave does."""
    if run["phase"] == "running":
        reset(ev.game)
        log.info("REVENGE wave reset without a score")


@modes.heard("forget")
def forget(ev):
    if run["phase"] == "waiting":
        plan.clear()
        tell_state(ev.game)


@modes.heard("load_best")
def load_best(ev):
    if run["phase"] == "waiting" and best["orders"] is not None:
        plan.load(best["orders"])
        tell_state(ev.game)


@modes.heard("move")
@modes.heard("attack")
def ordered(ev):
    if run["phase"] == "running":
        order_units(ev.game, ev.message, ev.data)


@modes.on("unit.spawned", lane=PLAYER)
def spawned(ev):
    """The winner's attack, each unit known by the place it came in. With the first, the fighters
    are known by their build spots and the game slows down. Once all are on the lane the game
    pauses at its own speed: the orders the player gives then play out as it resumes."""
    if ev.type not in attacking:
        return
    if run["phase"] == "resetting":
        ev.unit.kill()
        return
    game = ev.game
    if not run["units"]:
        run["fighters"] = {u.id: fighter_key(u.type, u.x, u.z) for u in game.units(owner=PLAYER) if u.is_fighter}
        game.speed = SLOW
    run["units"].append(ev.unit.id)
    if len(run["units"]) == len(attacking):
        game.speed = None
        tell_state(game, "paused")
        game.pause()
        # A paused game runs no timer: this one comes as the player resumes.
        game.after(1, lambda: resumed(game))
        log.info(f"REVENGE {len(attacking)} attackers on the lane, paused")


def resumed(game):
    if run["phase"] == "running":
        tell_state(game)


@modes.on("wave.leaked", lane=PLAYER)
@modes.on("lane.leaked", lane=PLAYER)
def broke_through(ev):
    if run["phase"] != "running":
        return
    scored(ev.game, ev.percent)
    game = ev.game
    game.after(RESET_AFTER_LEAK_MS, lambda: reset(game))


@modes.on("lane.cleared", lane=PLAYER)
def held(ev):
    if run["phase"] == "running":
        scored(ev.game, 0.0)
        run["phase"] = "resetting"
        if run["wave_ended"]:
            back_soon(ev.game)


@modes.on("wave.ended")
def wave_over(ev):
    run["wave_ended"] = True
    if run["phase"] == "resetting":
        back_soon(ev.game)


def back_soon(game):
    """The fighters stand again a moment after a wave ends: then the next run may start."""
    game.after(FIGHTERS_BACK_MS, lambda: waiting(game))


def begin(game):
    """A run: the winner's mercenaries are hired, the wave comes now, and the kept orders are given
    again at their times."""
    run.update(phase="running", began=game.tick, units=[], fighters={}, wave_ended=False)
    orders.clear()
    strayed["total"] = 0.0
    game.speed = None
    player = game.player(PLAYER)
    for merc in hired:
        player.hire(merc)
    game.start_wave()
    for at, attacker, order in plan.replay():
        game.after(max(at, 1), lambda a=attacker, o=order: give(game, a, o))
    tell_state(game)
    log.info(f"REVENGE run begins, {len(plan)} orders kept")


def scored(game, percent):
    """The run is scored against the goal and the best so far; a new best keeps its orders."""
    run["phase"] = "scored"
    game.speed = None
    score = score_of(percent)
    before = best["score"]
    if score > before:
        best.update(score=score, orders=plan.copy())
        game.tell(PLAYER, "best", {"score": score, "orders": plan.copy()})
    game.tell(PLAYER, "scored", {"percent": percent, "score": score, "goal": best["goal"], "best": before,
                                 "ordered": plan.ordered(), "deviation": strayed["total"]})
    log.info(f"REVENGE run scored {score} against the goal of {best['goal']} (best before {before})")


def reset(game):
    """The run ends at once: the attackers still walking fall, with what they made (a Sludge's
    blobs), and the wave waits for a start."""
    if run["phase"] not in ("running", "scored"):
        return
    run["phase"] = "resetting"
    game.speed = FAST
    for unit_id in run["units"]:
        unit = game.unit(unit_id)
        if unit is not None:
            unit.controlled = False
            unit.kill()
    for unit in game.units(lane=PLAYER):
        if unit.owner != PLAYER and not unit.is_fighter and "king" not in unit.type:
            unit.kill()
    orders.clear()
    tell_state(game)
    if run["wave_ended"]:
        back_soon(game)


def waiting(game):
    if run["phase"] == "resetting":
        run["phase"] = "waiting"
        game.speed = None
        tell_state(game)


def tell_state(game, phase=None):
    """The client's panel follows the run: its phase (or "paused", a running one the game holds),
    the orders kept, and whether a best's are."""
    game.tell(PLAYER, "state", {"phase": phase or run["phase"], "kept": len(plan), "best": best["score"],
                                "best_orders": best["orders"] is not None and best["orders"] != plan.orders})


def order_units(game, kind, sent):
    """The player's order for the attackers selected, given and kept for the next run."""
    at = game.tick - run["began"]
    target = None
    if kind == "attack":
        target = game.unit(sent["target"])
        if target is None or not target.is_fighter:
            return
    for unit_id in sent["units"]:
        if unit_id not in run["units"]:
            continue
        unit = game.unit(unit_id)
        if unit is None:
            continue
        place = run["units"].index(unit_id)
        if kind == "move":
            command(game, unit, ("move", float(sent["x"]), float(sent["z"])))
            plan.move(at, place, sent["x"], sent["z"])
        else:
            command(game, unit, ("attack", target.id))
            key = run["fighters"].get(target.id) or fighter_key(target.type, target.x, target.z)
            plan.attack(at, place, key)


def give(game, attacker, order):
    """One kept order, to the unit that came in that place this run."""
    if run["phase"] != "running" or attacker >= len(run["units"]):
        return
    unit = game.unit(run["units"][attacker])
    if unit is None:
        return
    if order[0] == "move":
        command(game, unit, order)
        return
    target = target_of(order, run["fighters"])
    if target is not None and game.unit(target) is not None:
        command(game, unit, ("attack", target))


def command(game, unit, order):
    """The unit leaves its AI and follows the order."""
    unit.controlled = True
    if order[0] == "move":
        unit.order_move(order[1], order[2])
    else:
        unit.order_attack(game.unit(order[1]))
    orders[unit.id] = order
    game.tell(PLAYER, "aim", {"unit": unit.id, "order": list(order)})
    if weighing["timer"] is None:
        weighing["timer"] = game.every(WEIGH_MS, lambda: weigh(game))


@modes.on("unit.order_done")
def order_finished(ev):
    """Nothing left to do: its own AI takes the unit again until the next order."""
    if orders.pop(ev.unit.id, None) is not None:
        ev.unit.controlled = False
        ev.game.tell(PLAYER, "aim", {"unit": ev.unit.id, "order": None})


def weigh(game):
    """Each tenth of a second a unit follows an order: how far the order strays from its AI's
    choice. The score is a sum over time, so it needs the timer."""
    for unit_id, order in list(orders.items()):
        attacker = game.unit(unit_id)
        if attacker is None:
            orders.pop(unit_id, None)
            continue
        choice = attacker.ai_choice
        ai = None if choice is None else (None if choice["target"] is None else choice["target"].id, choice["x"], choice["z"])
        strayed["total"] += WEIGH_MS / 1000 * deviation(order, ai, attacker.x, attacker.z)
    if not orders:
        game.cancel(weighing["timer"])
        weighing["timer"] = None
