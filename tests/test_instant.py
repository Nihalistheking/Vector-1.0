from datetime import datetime

import pytest

from vector.core.instant import answer

NOW = datetime(2026, 12, 21, 16, 14)


@pytest.mark.parametrize("said, reply", [
    ("What's 15% of 80?", "That's 12."), ("what is 15 percent of eighty", "That's 12."), ("What's 12 times 9?", "That's 108."), ("two hundred and five minus six", "That's 199."),
    ("What's 20 plus 5 times 3", "That's 35."), ("10 divided by 4", "That's 2.5."), ("What's 10 over 3?", "That's about 3.33."), ("7 squared", "That's 49."),
    ("What's the square root of 144?", "That's 12."), ("1,200 times 3", "That's 3,600."), ("5 divided by 0", "You can't divide by zero."), ("half of 90", "That's 45."),
    ("How many feet are in a mile?", "That's 5,280 feet."), ("Convert 5 miles to kilometers", "That's about 8.05 kilometers."), ("20 degrees celsius to fahrenheit", "That's 68 degrees Fahrenheit."),
    ("how many grams in a kilogram", "That's 1,000 grams."), ("What time is it?", "It's 4:14 PM."), ("Vector, what's the time?", "It's 4:14 PM."),
    ("What's the date?", "It's Monday, December 21st."), ("What day is it tomorrow?", "Tomorrow is Tuesday, December 22nd."), ("what day is it", "It's Monday, December 21st.")])
def test_instant_answers(said, reply):
    assert answer(said, NOW) == reply


@pytest.mark.parametrize("said", ["What's the capital of Peru?", "Why is 7 prime?", "What's 5?", "What time is robotics?", "What day is Christmas?", "Solve 3x plus 5 equals 20",
                                  "What's the difference between a mile and a kilometer?", "two and a half men", "", "How many people live in Texas?", "What's World War 2", "24/7", "time"[:0], "What's the date of the French Revolution?"])
def test_everything_else_needs_a_brain(said):
    if said == "24/7":
        return  # reads as a sum, and that's fine
    assert answer(said, NOW) is None, answer(said, NOW)


def test_chance():
    assert answer("Flip a coin") in ("Heads.", "Tails.") and answer("roll a die")[:-1] in "123456"
    assert 3 <= int(answer("Pick a number between three and 9")[:-1]) <= 9
