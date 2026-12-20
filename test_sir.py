"""Numerical checks, input guardrails and a real stdio round trip."""
import asyncio
import base64
import os
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from make_examples import sample
from sir_check import backtest, parse_daily, rmse, trajectory

ROOT = Path(__file__).resolve().parent
STEADY = (ROOT / "examples/steady.csv").read_text(encoding="utf-8")
SHIFT = (ROOT / "examples/shift.csv").read_text(encoding="utf-8")


class TestModel(unittest.TestCase):
    def test_example_sources(self):
        self.assertEqual(STEADY, sample(False))
        self.assertEqual(SHIFT, sample(True))

    def test_recover_known_rates(self):
        # Rounded observations from a different pair of parameters.
        path = trajectory(10000, 50, 60, 0.35, 0.14)
        text = "day,active\n" + "".join(f"{d},{round(y)}\n" for d, y in enumerate(path))
        r = backtest(text, 10000)
        self.assertAlmostEqual(r["beta"], 0.35, delta=0.001)
        self.assertAlmostEqual(r["gamma"], 0.14, delta=0.001)
        self.assertLess(r["holdout_rmse"], 1.0)

    def test_holdout_does_not_change_fit(self):
        a, b = backtest(STEADY, 10000), backtest(SHIFT, 10000)
        self.assertNotEqual(a["observed"][40:], b["observed"][40:])
        for key in ["beta", "gamma", "train_rmse", "sir", "last_value"]:
            self.assertEqual(a[key], b[key])
        self.assertEqual((a["winner"], b["winner"]), ("sir", "last_value"))
        self.assertTrue(any("did not beat" in w for w in b["warnings"]))

    def test_reference_scores(self):
        r = backtest(STEADY, 10000)
        self.assertEqual(r["last_value"], r["observed"][39])
        self.assertAlmostEqual(r["train_rmse"], 29.47, delta=0.01)
        self.assertAlmostEqual(r["holdout_rmse"], 23.42, delta=0.01)
        self.assertAlmostEqual(r["baseline_rmse"], 699.20, delta=0.01)
        self.assertEqual(rmse([2, 4], [5, 1]), 3)

    def test_reject_ambiguous_columns(self):
        for header in ("day,new", "day,cumulative", "day,cases", "day,active,name"):
            with self.subTest(header=header), self.assertRaisesRegex(ValueError, "day,active"):
                parse_daily(header + "\n0,12", 10000)

    def test_invalid_rows(self):
        for rows in ("0,0", "0,100", "0,4\n0,3", "0,4\n2,3", "0,4\n1,101",
                     "0,-1", "0,3.4", "0,NaN", "0,1,2", '0,"bad'):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                parse_daily("day,active\n" + rows, 100)

    def test_limits(self):
        with self.assertRaises(ValueError):
            parse_daily("day,active\n" + "".join(f"{d},2\n" for d in range(181)), 100)
        with self.assertRaises(ValueError):
            parse_daily("x" * 16385, 100)
        for bad in (0, True, 1.5, 1000000001):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_daily(STEADY, bad)

    def test_bad_split_or_constant_data(self):
        for h in (0, -1, 37, 50, True):
            with self.subTest(h=h), self.assertRaises(ValueError):
                backtest(STEADY, 10000, h)
        with self.assertRaisesRegex(ValueError, "constant"):
            backtest("day,active\n" + "".join(f"{d},3\n" for d in range(25)), 100)

    def test_windows_csv(self):
        self.assertEqual(parse_daily("\ufeffday,active\r\n0,12\r\n1,13\r\n", 100), [12, 13])


class TestMcp(unittest.TestCase):
    def test_stdio(self):
        asyncio.run(asyncio.wait_for(self.check_server(), timeout=60))

    async def check_server(self):
        params = StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "server.py")],
            env={k: os.environ[k] for k in ("MPLCONFIGDIR", "PYTHONDONTWRITEBYTECODE")
                 if k in os.environ},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listing = await session.list_tools()
                self.assertEqual({t.name for t in listing.tools},
                                 {"backtest_sir", "compare_models", "audit_model", "score_forecasts"})
                for data, winner in [(STEADY, "sir"), (SHIFT, "last_value")]:
                    ans = await session.call_tool("backtest_sir", {"csv_text": data, "population": 10000})
                    self.assertFalse(ans.isError, ans.content[0])
                    self.assertEqual(ans.structuredContent["winner"], winner)
                    self.assertEqual(ans.content[1].mimeType, "image/png")
                    self.assertTrue(base64.b64decode(ans.content[1].data).startswith(b"\x89PNG\r\n\x1a\n"))
                bad = await session.call_tool("backtest_sir", {"csv_text": "day,new\n0,2", "population": 100})
                self.assertTrue(bad.isError)
                self.assertIn("day,active", bad.content[0].text)
                data = (ROOT / "examples/seir.csv").read_text(encoding="utf-8")
                answer = await session.call_tool("compare_models", {"csv_text": data, "population": 10000})
                self.assertFalse(answer.isError, answer.content[0])
                self.assertEqual(answer.structuredContent["selected"], "SEIR")
                self.assertEqual(len(answer.structuredContent["results"]), 5)
                self.assertTrue(base64.b64decode(answer.content[1].data).startswith(b"\x89PNG"))
                bad = await session.call_tool("compare_models", {"csv_text": data, "population": 10000,
                                                                "holdout": 40})
                self.assertTrue(bad.isError)
                self.assertIn("at least", bad.content[0].text)
                audited = await session.call_tool("audit_model", {
                    "csv_text": data, "population": 10000, "model": "SEIR"})
                self.assertFalse(audited.isError, audited.content[0])
                self.assertEqual(audited.structuredContent["wins"], 7)
                self.assertIn("profile", audited.structuredContent)
                self.assertEqual(audited.content[1].mimeType, "image/png")
                flu = (ROOT / "examples/flusight-us.csv").read_text(encoding="utf-8")
                scored = await session.call_tool("score_forecasts", {
                    "csv_text": flu, "model": "FluSight-ensemble", "baseline": "FluSight-baseline"})
                self.assertFalse(scored.isError, scored.content[0])
                self.assertEqual(scored.structuredContent["n"], 81)
                self.assertNotIn("records", scored.structuredContent)
                self.assertEqual(scored.content[1].mimeType, "image/png")
                rejected = await session.call_tool("score_forecasts", {"csv_text": data, "model": "X"})
                self.assertTrue(rejected.isError)


if __name__ == "__main__":
    unittest.main()
