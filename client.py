"""Client scope: the player's computer. A right click orders the selected attackers, so it pings
nothing while the run plays."""
import datetime

from proleak import assets, camera, chat, data, errors, game, log, modes, on, ui, world
from proleak import input as keys

from .plan import PLAYER
from .score import attackers, covers_spawn, result

HEADER = "Weekly Revenge"
# How far around the wave's spawn the cave over it and the ivy at its mouth are looked for, in map
# units: the lane's own stand within 4.5 of it, the next lane's some 20 away.
CAVE_RADIUS = 4.5

state = {"winner": None, "ordered": set(), "deviation": 0.0, "playing": False}
# The run's buttons under the pause button, by the phase the server says the run is in.
BUTTONS = {"start": [("Start", "start")], "running": [("Restart", "restart"), ("Reset", "reset")]}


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
    state.update(winner=None, ordered=set(), deviation=0.0, playing=False)
    show(None)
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
    show(None)
    clear_cave(PLAYER)
    modes.tell("winner", {"build": build, "attackers": attackers(wave.unit.id, wave.count, winner.get("mercenariesReceived", []))})
    # The lane seen the other way round, the spawn at the bottom of the screen: the game's own
    # inverted camera, its panning turned with it.
    camera.invert()
    ui.toast(f"{winner['displayName']} held wave {wave.number} with this build. Their wave and mercenaries are "
             "yours: press Start, select attackers, right-click the ground to send them there or a fighter "
             "to attack it. Restart plays the wave again with your orders; Reset forgets them.",
             header=HEADER, seconds=15)


# What the server says of the run: ready, running, held by the build, won, and the deviation.
@modes.told("ready")
def ready(ev):
    show("start")


@modes.told("running")
def running(ev):
    show("running")
    kept = ev.data["kept"]
    if kept:
        ui.toast(f"The wave comes again with your {kept} orders.", header=HEADER)


@modes.told("fell")
def fell(ev):
    ui.toast("The winner's build held. Restart to try again with your orders, or Reset to start over.",
             header=HEADER, seconds=8)


@modes.told("won")
def won(ev):
    if state["playing"]:
        say_result(ev.data["percent"])
        finish()


@modes.told("deviation")
def deviation(ev):
    state["deviation"] = ev.data["total"]


# A right-click orders the selected attackers: on one of the player's fighters, to attack it; on
# the ground, to walk there.
@keys.click(button=1, on="unit")
def attack(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen and ev.unit.is_mine:
        modes.tell("attack", {"units": chosen, "target": ev.unit.id})
        state["ordered"].update(chosen)


@keys.click(button=1, on="ground")
def move(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen:
        modes.tell("move", {"units": chosen, "x": ev.world_x, "z": ev.world_z})
        state["ordered"].update(chosen)


def selected_attackers():
    """The ids of the selected units that attack: the wave's (no player owns them), never a king."""
    return [u.id for u in world.selected() if u.owner is None and u.kind != "king"]


def clear_cave(slot):
    """Hides the cave the wave comes out of (its arch and the rocks round it) and the ivy over its
    mouth, so the attackers show as they come."""
    spawn = world.region(f"Spawn{slot}")
    if spawn is None or spawn.centre is None:
        return
    cave = [d for d in assets.doodads(near=spawn.centre, radius=CAVE_RADIUS) if covers_spawn(d.path)]
    for doodad in cave:
        doodad.hide()
    log.info(f"REVENGE cave over the spawn: hid {sorted(d.path for d in cave)}")


def show(phase):
    """The run's buttons for the phase (None: none). The game's Ready button hides while they show,
    and the fighter buttons while the run plays: the player builds nothing."""
    ui.top_buttons([(label, lambda what=what: pressed(what)) for label, what in BUTTONS.get(phase, [])])
    hidden = []
    if state["playing"]:
        hidden.append("fighter_buttons")
    if phase:
        hidden.append("ready_button")
    ui.hide_hud(*hidden)


def say_result(percent):
    week = datetime.date.today().strftime("%G-W%V")
    line = result(week, state["winner"]["displayName"], percent, len(state["ordered"]), state["deviation"])
    ui.toast(line, header=HEADER, seconds=15)
    chat.say(line)


@game.on_end
def finish():
    """The run is over: the buttons go, and the bottom bar and right clicks are the game's again."""
    state["playing"] = False
    show(None)
    ui.right_click_pings(True)
