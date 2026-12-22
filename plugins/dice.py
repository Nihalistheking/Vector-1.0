"""An example plug-in. Say "roll three dice", or copy this file and change it into your own."""
import random

from vector.plugins import ability


@ability("Rolls dice and adds them up", looks_only=True, count="How many dice", sides="How many sides each one has")
def roll_dice(count: int, sides: int = 6) -> str:
    if not (1 <= count <= 50 and 2 <= sides <= 1000):
        return "That's more dice than I can hold."
    rolled = [random.randint(1, sides) for _ in range(count)]
    return f"Rolled {', '.join(map(str, rolled))}, which makes {sum(rolled)}."
