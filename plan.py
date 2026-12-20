"""The player's orders of a run, kept for the next one, apart so they can be tested without the
game. Units get new ids each run, so an order names its attacker by the place it came in (0 for
the first unit of the wave) and its target by the fighter's type and build spot."""

# The player's slot: their lane is the one attacked, and the server tells them how the run goes.
PLAYER = 1


def seat_lanes(players, bots):
    """The player on the attacked lane, or None unless the lobby is one player and no bot."""
    return {PLAYER: players[0]} if len(players) == 1 and not bots else None


def fighter_key(unit_type, x, z):
    """A fighter as the next run knows it again: its type and its build spot, to the half square."""
    return (unit_type, round(x * 2) / 2, round(z * 2) / 2)


class Plan:
    """Orders by the time they were given, in server ms since the run began."""

    def __init__(self):
        self.orders = []

    def move(self, at, attacker, x, z):
        self.orders.append((at, attacker, ("move", float(x), float(z))))

    def attack(self, at, attacker, target):
        """`target` is a fighter_key."""
        self.orders.append((at, attacker, ("attack", target)))

    def clear(self):
        self.orders.clear()

    def copy(self):
        """The orders as they stand, for `load` to bring back."""
        return list(self.orders)

    def load(self, orders):
        """`orders` as `copy` gave them, or as JSON gave them back (lists in place of tuples)."""
        self.orders = [(at, attacker, order_from(order)) for at, attacker, order in orders]

    def ordered(self):
        """How many attackers the orders steer."""
        return len({attacker for _, attacker, _ in self.orders})

    def __len__(self):
        return len(self.orders)

    def replay(self):
        """The orders in the order they were given: `(at, attacker, order)`."""
        return sorted(self.orders, key=lambda o: o[0])


def target_of(order, fighters):
    """The unit id an order of the plan aims at in this run: for an attack, the fighter with its
    key in `fighters` (id to key), None when that fighter is not there."""
    kind, *rest = order
    if kind != "attack":
        return None
    return next((unit for unit, key in fighters.items() if key == rest[0]), None)


def order_from(order):
    """An order as the plan keeps it, from its JSON form."""
    kind, *rest = order
    if kind == "attack":
        return ("attack", tuple(rest[0]))
    return ("move", float(rest[0]), float(rest[1]))


def challenge_of(winner):
    """A weekly challenge as the store knows it: its winner and the time of their game."""
    return f"{winner.get('playFabId', '')}@{winner.get('timestamp', '')}"


def kept_best(saved, challenge):
    """The best score and orders the player saved, `{"score", "orders"}`, when they are this
    challenge's; None when nothing is saved or it is another week's."""
    if not isinstance(saved, dict) or saved.get("challenge") != challenge:
        return None
    return {"score": int(saved.get("score", 0)), "orders": saved.get("orders") or []}
