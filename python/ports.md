# Python: ports

## A loop whose cost grows faster than its input goes to the compiled language the project already builds, not to PyPy

**Applies:** general · **Caught by:** one unit of the largest input the code is meant for, timed before the language is chosen · **Recorded cases:** 1

Python suits glue, analysis and work whose cost stays small. Some computations grow faster than
their input: every pair of origins and destinations, a search from every origin. When such a
computation runs over an input that later rules will grow (a simulation's own output), and the
project already builds Rust or another compiled language, write it there from the first line.
PyPy, a process pool and memoising buy a constant factor. The next rule spends it, and the port
comes anyway, now with a Python reference it has to match.

## A float result another program must reproduce names its interpreter and its order: CPython 3.12+ compensates `sum()`, PyPy does not

**Applies:** python · **Seen on:** CPython 3.14.9 (Arch `python` 3.14.9-1), PyPy 8.0.1 (Python 3.12.15) · **Caught by:** the block below, run on both interpreters · **Recorded cases:** 1

Since 3.12, CPython's `sum()` of floats is compensated (Neumaier); PyPy adds left to right. The
same code gives different floats on the two. A result that a port, another interpreter or a
regression file must reproduce byte for byte therefore names the interpreter that made it, and
the order of every sum. A sum over a dict runs in its insertion order. Where the order matters,
write it out: `math.fsum` for an exact sum, `functools.reduce(operator.add, xs, 0.0)` for left
to right on every interpreter. Whether a printed value is an int or a float is part of the
output too: `1800` against `1800.000`.

```python
import functools
import math
import operator
import sys

xs = [1e16, 1.0, -1e16]
left_to_right = functools.reduce(operator.add, xs, 0.0)   # PyPy's sum() on every interpreter
assert left_to_right == 0.0
assert math.fsum(xs) == 1.0                                 # exact, on every interpreter
if sys.implementation.name == "cpython" and sys.version_info >= (3, 12):
    assert sum(xs) == 1.0                                   # compensated (Neumaier)
if sys.implementation.name == "pypy":
    assert sum(xs) == 0.0                                   # left to right

totals = {"b": 1.0, "a": 1e16}
totals["c"] = -1e16
# a sum over a dict runs in insertion order: b, a, c here, not the keys' sorted order
assert functools.reduce(operator.add, totals.values(), 0.0) == 0.0
assert functools.reduce(operator.add, (totals[k] for k in ("a", "b", "c")), 0.0) == 0.0
assert functools.reduce(operator.add, (totals[k] for k in ("a", "c", "b")), 0.0) == 1.0
```
