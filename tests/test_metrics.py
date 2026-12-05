import datetime as dt, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import metrics, classify


def o(s):
    return dt.date.fromisoformat(s).toordinal()


class T(unittest.TestCase):
    def test_dividend_reinvested(self):
        days = [o("2025-01-02"), o("2025-01-03")]
        self.assertAlmostEqual(metrics.total_return_index(days, [10, 9.5], {days[1]: 0.5})[1], 10)

    def test_returns(self):
        days = list(range(o("2023-12-29"), o("2025-12-31") + 1))
        idx = [100 * 1.1 ** ((d - days[0]) / 365) for d in days]
        m = metrics.compute(days, idx)
        self.assertAlmostEqual(m["y1"], 10, delta=0.1)
        self.assertNotIn("y3", m)
        self.assertIn("2024", m["cal"])

    def test_short_history(self):
        self.assertNotIn("y1", metrics.compute([o("2025-01-02"), o("2025-02-03")], [10, 11]))

    def test_month_end(self):
        self.assertEqual(metrics.months_back(o("2025-03-31"), 1), o("2025-02-28"))

    def test_tags(self):
        self.assertNotIn("Gold", classify.tags("Goldman Sachs Fund")[1])
        self.assertIn("Technology", classify.tags("กองทุนเปิดเทคโนโลยี")[1])
        self.assertIn("India", classify.tags("K India Equity")[0])


if __name__ == "__main__":
    unittest.main()
