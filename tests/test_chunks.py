from codebase_qa.chunks import by_function, by_size

SOURCE = '''import os
from typing import overload

LIMIT = 3


@overload
def load(x: int) -> int: ...
def load(x):
    """Load it."""
    return os.path.join(str(x), clean(x))


class Box(dict):
    """A box."""

    size = 1

    def put(self, x):
        def inner():
            return x

        self.check(x)
        return inner

    colour = "red"

    @property
    def full(self):
        return len(self) > LIMIT


if LIMIT:
    LIMIT = 4
'''


def test_each_function_and_class_head_is_one_piece():
    found = {(c.symbol, c.start, c.end) for c in by_function("a.py", SOURCE)}
    assert found == {
        ("<module>", 1, 4),
        ("load", 9, 11),
        ("Box", 14, 18),
        ("Box.put", 19, 24),
        ("Box", 26, 26),
        ("Box.full", 28, 30),
        ("<module>", 33, 34),
    }


def test_text_and_line_numbers_agree():
    lines = SOURCE.splitlines()
    for cut in (by_function, by_size):
        for c in cut("a.py", SOURCE):
            assert c.text == "\n".join(lines[c.start - 1 : c.end])


def test_calls_are_recorded_by_name():
    calls = {c.symbol: c.calls for c in by_function("a.py", SOURCE) if c.symbol != "Box"}
    assert calls["load"] == {"join", "str", "clean"}
    assert calls["Box.put"] == {"check"}


def test_fixed_pieces_cover_every_line_and_overlap():
    source = "\n".join(f"line_{i} = {i}" for i in range(400))
    pieces = by_size("a.py", source)
    covered = {n for p in pieces for n in range(p.start, p.end + 1)}
    assert covered == set(range(1, 401))
    assert all(b.start <= a.end for a, b in zip(pieces, pieces[1:], strict=False))
    assert max(len(p.text) for p in pieces) <= 1000


def test_a_very_long_line_does_not_stop_the_cut():
    assert [(p.start, p.end) for p in by_size("a.py", "a\n" + "x" * 5000 + "\nb")][-1][1] == 3
