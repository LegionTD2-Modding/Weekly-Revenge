"""Client scope: the player's computer. The game's Ready button starts a try and resumes it once
the attackers are all on the lane, the game's Objectives panel shows what to do, the scores and the
run's other buttons, as in the weekly challenge, and a right click orders the selected attackers,
so it pings nothing while the run plays. A line on the ground runs from each selected attacker to
where it goes."""
from proleak import (
    actions,
    assets,
    camera,
    chat,
    data,
    errors,
    game,
    log,
    modes,
    on,
    store,
    timers,
    ui,
    world,
)
from proleak import input as keys

from .plan import PLAYER, challenge_of, kept_best
from .score import (
    BLUE,
    IMAGES,
    attackers,
    celebration,
    covers_spawn,
    message,
    outermost,
    panel,
    run_line,
    score_of,
    verdict,
    welcome,
)

HEADER = "Weekly Revenge"
# How far around the wave's spawn the cave over it and the ivy at its mouth are looked for, in map
# units: the lane's own stand within 4.5 of it, the next lane's some 20 away.
CAVE_RADIUS = 4.5
RESULT_SECONDS = 20
READY_TEXT = "Press Ready to send the wave."
RESUME_TEXT = "Give your orders, then press Ready to play them."
# How often the lines from the selected attackers are laid again, in seconds, and their colours:
# to the unit an attacker's own AI attacks, to the fighter it was ordered to attack, to the point
# it was sent to.
AIM_SECONDS = 0.1
AIM_COLORS = {"target": "#ffcc00", "attack": "#ff4040", "move": "#40ff60"}
# The HUD parts hidden through a run: the fighter buttons, and the sends' icons over the cave (they
# face the game's own camera, upside down from the run's).
HIDDEN = ("fighter_buttons", "lane_mercenaries")

state = {"winner": None, "playing": False, "phase": None}
# Each ordered attacker's order as the server last gave it, or as the player gave it while the game
# is paused (the server hears it as the game resumes): ("attack", unit) or ("move", x, z).
aims = {}
# The lines laid on the ground, by attacker: (its end, the line).
lines = {}
# The player's best score at the weekly challenge and its orders, kept across games until the next
# challenge: {"challenge", "score", "orders"}.
bests = store.table("best")


def on_load(ctx):
    ui.screen_button("weekly_challenge", "Weekly Revenge: beat last week's winner", from_weekly_screen)


def from_weekly_screen():
    try:
        modes.play("revenge")
    except errors.ModeError as e:
        ui.toast(str(e), header=HEADER)


def pressed(what):
    if state["playing"]:
        modes.tell(what, {})


@on("game.started")
def started(ev):
    state.update(winner=None, playing=False)
    playing = modes.playing("revenge")
    ui.right_click_pings(not playing)
    if not playing:
        return
    winner = game.weekly_winner()
    if winner is None:
        ui.toast("The game has not sent last week's winner yet: open the weekly challenge screen first.", header=HEADER)
        return
    build = winner["towerBuild"]
    wave = data.wave(int(build.get("Wave", 1)))
    if wave is None or wave.unit is None:
        return
    state.update(winner=winner, playing=True)
    # The server waits for the winner, so it goes first.
    mercenaries = winner.get("mercenariesReceived", [])
    modes.tell("winner", {"build": build, "goal": score_of(winner.get("leakPercent", 0)),
                          "attackers": attackers(wave.unit.id, wave.count, mercenaries), "mercenaries": list(mercenaries),
                          "best": kept_best(bests.get("this_week"), challenge_of(winner))})
    ui.hide_hud("ready_button", *HIDDEN)
    chat.say(marked(welcome(winner, wave.number)), color=BLUE)


@on("game.started")
def dress_lane(ev):
    """The lane seen the other way round, the spawn at the bottom of the screen (the game's own
    inverted camera, its panning turned with it), and the cave over the spawn cleared. It runs on
    its own, so its cost never holds the start back."""
    if not modes.playing("revenge"):
        return
    camera.invert()
    clear_cave(PLAYER)


@modes.told("state")
def run_state(ev):
    """The panel as the weekly challenge's: what to do, the player's best, the winner's score, and
    the buttons the run's phase allows. A try waits on the game's Ready button."""
    if not state["playing"]:
        return
    winner = state["winner"]
    items = panel(winner["displayName"], score_of(winner.get("leakPercent", 0)), ev.data["best"])
    phase = ev.data["phase"]
    state["phase"] = phase
    waiting = phase == "waiting"
    paused = phase == "paused"
    if waiting:
        aims.clear()
        ui.ready_button(lambda: pressed("start"), text=READY_TEXT)
    elif paused:
        ui.ready_button(actions.toggle_pause, text=RESUME_TEXT)
    else:
        ui.ready_button(None)
    ui.hide_hud(*(HIDDEN if waiting or paused else ("ready_button",) + HIDDEN))
    if waiting:
        if ev.data["best_orders"]:
            items.append(("Load my best orders", lambda: pressed("load_best")))
        if ev.data["kept"]:
            items.append(("Forget my orders", lambda: pressed("forget")))
    elif phase in ("running", "paused"):
        items.append(("Reset wave", lambda: pressed("reset")))
    ui.objectives(items)


@modes.told("scored")
def scored(ev):
    """A run's score against the goal: whether it beats it, and never an end. The next try waits."""
    if not state["playing"]:
        return
    d = ev.data
    chat.say(run_line(d["percent"], d["ordered"], d["deviation"]), color=BLUE)
    kind = verdict(d["score"], d["goal"], d["best"])
    ui.toast(marked(message(kind, d["score"], d["goal"], d["best"], state["winner"]["displayName"])),
             seconds=RESULT_SECONDS, image=IMAGES[kind])
    celebrate(celebration(d["score"], d["goal"], d["best"]), d["score"], d["goal"])


def celebrate(what, score, goal):
    winner = state["winner"]["displayName"]
    if what == "first":
        ui.image_popup("revenge.png", title=HEADER, header=f"You beat {winner}!",
                       text=f"Your score: {score}. Their score: {goal}.")
    elif what == "record":
        ui.announce(f"NEW RECORD: {score}", top="win-top.png")


@modes.told("best")
def new_best(ev):
    """A new best score: kept with its orders until the next weekly challenge."""
    if state["playing"]:
        bests.set("this_week", {"challenge": challenge_of(state["winner"]), "score": ev.data["score"],
                                "orders": ev.data["orders"]})


def marked(parts):
    """A line's parts in the game's colour markup."""
    return "".join(chat.colored(text, color) if color else text for text, color in parts)


# A right-click orders the selected attackers: on one of the player's fighters, to attack it; on
# the ground, to walk there.
@keys.click(button=1, on="unit")
def attack(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen and ev.unit.is_mine:
        modes.tell("attack", {"units": chosen, "target": ev.unit.id})
        if state["phase"] == "paused":
            aims.update((unit, ("attack", ev.unit.id)) for unit in chosen)


@keys.click(button=1, on="ground")
def move(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen:
        modes.tell("move", {"units": chosen, "x": ev.world_x, "z": ev.world_z})
        if state["phase"] == "paused":
            aims.update((unit, ("move", ev.world_x, ev.world_z)) for unit in chosen)


@modes.told("aim")
def aimed(ev):
    """The server gave an attacker an order, or the attacker finished it."""
    order = ev.data["order"]
    if order is None:
        aims.pop(ev.data["unit"], None)
    else:
        aims[ev.data["unit"]] = tuple(order)


@timers.every(AIM_SECONDS)
def aim_lines():
    """A line from each selected attacker to where it goes: its order's fighter or point, else the
    unit its own AI attacks."""
    chosen = set(selected_attackers()) if state["playing"] and state["phase"] in ("running", "paused") else set()
    for unit in [u for u in lines if u not in chosen]:
        lines.pop(unit)[1].remove()
    for unit in chosen:
        order = aims.get(unit)
        if order is None:
            kind, end = "target", "target"
        elif order[0] == "attack":
            kind, end = "attack", int(order[1])
        else:
            kind, end = "move", (float(order[1]), float(order[2]))
        # A line follows its ends: it is laid again only when the end changes.
        if unit not in lines or lines[unit][0] != end:
            lines[unit] = (end, ui.ground_line(f"aim{unit}", unit, end, color=AIM_COLORS[kind]))


def selected_attackers():
    """The ids of the selected units that attack: the wave's (no player owns them), never a king."""
    return [u.id for u in world.selected() if u.owner is None and u.kind != "king"]


def clear_cave(slot):
    """Hides the cave the wave comes out of (its arch and the rocks round it) and the ivy over its
    mouth, so the attackers show as they come."""
    spawn = world.region(f"Spawn{slot}")
    if spawn is None or spawn.centre is None:
        return
    cave = {d.path: d for d in assets.doodads(near=spawn.centre, radius=CAVE_RADIUS) if covers_spawn(d.path)}
    hidden = outermost(sorted(cave))
    for path in hidden:
        cave[path].hide()
    log.info(f"REVENGE cave over the spawn: hid {hidden}")


@game.on_end
def finish():
    """The game is over: the panel goes, and the bottom bar and right clicks are the game's again."""
    state["playing"] = False
    aims.clear()
    for _, line in lines.values():
        line.remove()
    lines.clear()
    ui.objectives([])
    ui.ready_button(None)
    ui.hide_hud()
    ui.right_click_pings(True)
