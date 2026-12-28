from fractions import Fraction
from random import Random
import unittest

from evaluate import evaluate


def ratio(q):
    return {"num": q.numerator, "den": q.denominator}


class ArithmeticTests(unittest.TestCase):
    def test_nix_against_fractions(self):
        rng = Random(712)

        def raw():
            return {"num": rng.randint(-9000, 9000), "den": rng.randint(1, 960)}

        cases = [dict(x=raw(), y=raw()) for _ in range(512)]
        out = evaluate("tests/arithmetic.nix", cases)
        for pair, result in zip(cases, out["calculations"], strict=True):
            x, y = [Fraction(v["num"], v["den"]) for v in (pair["x"], pair["y"])]
            self.assertEqual(result, dict(sum=ratio(x+y), product=ratio(x*y), less=x < y))
        self.assertEqual(out["last"], ratio(Fraction(11999, 3)))
        self.assertEqual(out["length"], ratio(Fraction(4000)))
