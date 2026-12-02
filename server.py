"""Server scope: the local server runs the mode. The winner's wave comes down the lane in slow
motion, the player's orders steer it, a restart plays it again with the orders kept, and any
leak wins."""
from proleak import log, modes

from .plan import PLAYER, Plan, fighter_key, target_of
from .score import deviation

# The build phase waits for the player's start.
WAIT_SECONDS = 3600
# The legion the player is given: they build nothing, so the game's legion window does not ask.
LEGION = "element_builder_unit_id"
# The controls of the bottom bar closed to the player, past building and the barracks.
LOCKED = ("town", "king_upgrades", "rerolls", "selling")
LOCK_REASON = "The winner's build holds the lane"
# How often an ordered unit's orders are weighed against its AI's.
WEIGH_MS = 100
# The wave comes at this speed, until it is all on the lane and SLOW_AFTER_MS of game time more.
SLOW = 0.25
SLOW_AFTER_MS = 1000
# A restart plays out the run's end this fast.
FAST = 8.0
# After a wave ends the server makes the fighters again; a run starts once they stand.
FIGHTERS_BACK_MS = 3000

# The winner's wave and mercenaries, as the wave of the player's lane.
attacking = []
plan = Plan()
# phase: waiting (for the first start), running, restarting, lost (the wave was cleared), over.
run = {"phase": "waiting", "began": 0, "units": [], "fighters": {}, "ready_at": 0}
# Each ordered unit's last order, the deviation so far, and its timer while a unit follows an order.
orders = {}
strayed = {"total": 0.0, "told": 0.0}
weighing = {"timer": None}


@modes.on("game.started")
def nothing_to_pick_or_buy(ev):
    player = ev.game.player(PLAYER)
    player.pick_legion(LEGION)
    for control in LOCKED:
        player.lock(control, LOCK_REASON)


# The client scope's messages: the winner's build, Start, Restart or Reset, and orders.
@modes.heard("winner")
def winner(ev):
    ev.game.load_build(ev.data["build"])
    attacking[:] = ev.data["attackers"]
    plan.clear()
    strayed.update(total=0.0, told=0.0)
    run.update(phase="waiting", ready_at=0)
    weighing["timer"] = None
    ev.game.tell(PLAYER, "ready", {})
    log.info(f"REVENGE winner's build loaded, {len(attacking)} attackers wait for the start")


@modes.heard("start")
def start(ev):
    if run["phase"] == "waiting":
        begin(ev.game)


@modes.heard("restart")
@modes.heard("reset")
def again(ev):
    if run["phase"] in ("waiting", "running", "lost"):
        restart(ev.game, reset=ev.message == "reset")


@modes.heard("move")
@modes.heard("attack")
def ordered(ev):
    if run["phase"] == "running":
        order_units(ev.game, ev.message, ev.data)


@modes.on("unit.spawned", lane=PLAYER)
def spawned(ev):
    """The wave of the player's lane is the winner's attack, each unit known by the place it came
    in. With the first, the fighters are known by their build spots; once all are on the lane, the
    slow motion lasts a second more."""
    if ev.type not in attacking:
        return
    if run["phase"] == "restarting":
        ev.unit.kill()
        return
    if not run["units"]:
        run["fighters"] = {u.id: fighter_key(u.type, u.x, u.z) for u in ev.game.units(owner=PLAYER) if u.is_fighter}
    run["units"].append(ev.unit.id)
    if len(run["units"]) == len(attacking):
        game = ev.game
        game.after(SLOW_AFTER_MS, lambda: full_speed(game))
        log.info(f"REVENGE {len(attacking)} attackers on the lane")


@modes.on("wave.leaked", lane=PLAYER)
@modes.on("lane.leaked", lane=PLAYER)
def broke_through(ev):
    won(ev.game, ev.percent)


@modes.on("lane.cleared", lane=PLAYER)
def held(ev):
    if run["phase"] != "running":
        return
    run["phase"] = "lost"
    ev.game.speed = None
    ev.game.tell(PLAYER, "fell", {})
    log.info("REVENGE the wave was cleared: restart to try again")


@modes.on("wave.ended")
def wave_over(ev):
    run["ready_at"] = ev.game.tick + FIGHTERS_BACK_MS
    if run["phase"] == "restarting":
        game = ev.game
        game.after(FIGHTERS_BACK_MS, lambda: begin(game))


def begin(game):
    """A run: the wave comes now, slowly, and the kept orders are given again at their times."""
    run.update(phase="running", began=game.tick, units=[], fighters={})
    orders.clear()
    game.speed = SLOW
    game.start_wave()
    for at, attacker, order in plan.replay():
        game.after(max(at, 1), lambda a=attacker, o=order: give(game, a, o))
    game.tell(PLAYER, "running", {"kept": len(plan)})
    log.info(f"REVENGE run begins, {len(plan)} orders kept")


def full_speed(game):
    if run["phase"] == "running":
        game.speed = None


def won(game, percent):
    """The run is won: the player hears the leak's size, and the game ends."""
    if run["phase"] != "running":
        return
    run["phase"] = "over"
    game.tell(PLAYER, "won", {"percent": percent})
    log.info(f"REVENGE the attackers broke through with {percent:.0f}% of the wave: won")
    game.end(won=True)


def restart(game, reset):
    """The run ends at once and the wave comes again; a reset forgets the orders first."""
    if reset:
        plan.clear()
    if run["phase"] == "running":
        run["phase"] = "restarting"
        game.speed = FAST
        for unit_id in run["units"]:
            unit = game.unit(unit_id)
            if unit is not None:
                unit.controlled = False
                unit.kill()
    elif run["phase"] in ("waiting", "lost"):
        run["phase"] = "restarting"
        game.after(max(run["ready_at"] - game.tick, 1), lambda: begin(game))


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
    if weighing["timer"] is None:
        weighing["timer"] = game.every(WEIGH_MS, lambda: weigh(game))


@modes.on("unit.order_done")
def order_finished(ev):
    """Nothing left to do: its own AI takes the unit again until the next order."""
    if orders.pop(ev.unit.id, None) is not None:
        ev.unit.controlled = False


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
    # The player hears it as it grows, at most every tenth of a point.
    if strayed["total"] - strayed["told"] >= 0.1:
        strayed["told"] = strayed["total"]
        game.tell(PLAYER, "deviation", {"total": strayed["total"]})
