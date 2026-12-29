import unittest
from football_engine.analyzer.market import fuse_probabilities, expected_value
from football_engine.analyzer.decision import build_decision
from football_engine.sources.sina import SinaClient

class MarketFusionTests(unittest.TestCase):
    def test_fusion_normalizes_and_uses_configured_weights(self):
        result = fuse_probabilities(
            {"home": 0.5, "draw": 0.25, "away": 0.25},
            {"home": 0.2, "draw": 0.3, "away": 0.5},
            0.6
        )
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0)
        self.assertAlmostEqual(result["probabilities"]["home"], 0.32)
        self.assertEqual(result["weights"], {"model": 0.4, "market": 0.6})

    def test_missing_market_falls_back_to_model(self):
        result = fuse_probabilities({"home": 0.5, "draw": 0.3, "away": 0.2}, None, 0.7)
        self.assertFalse(result["market_available"])
        self.assertEqual(result["weights"], {"model": 1.0, "market": 0.0})

    def test_expected_value(self):
        self.assertAlmostEqual(expected_value(0.5, 2.2), 0.1)
        self.assertIsNone(expected_value(0.5, 1.0))

    def test_decision_keeps_shadow_mode_and_zero_stake(self):
        match = {"odds": {"home": 2.0, "draw": 3.2, "away": 4.0, "source": "test"}, "features": {}}
        prediction = {"home_win": 0.5, "draw": 0.25, "away_win": 0.25,
                      "market_probabilities": {"home": 0.4, "draw": 0.3, "away": 0.3},
                      "confidence": "medium"}
        result = build_decision(match, prediction)
        self.assertEqual(result["mode"], "shadow")
        self.assertEqual(result["stake"], 0)
        self.assertAlmostEqual(sum(result["final_probabilities"].values()), 1.0)
        self.assertIn("expected_value", result)

    def test_sina_match_requires_exact_match_number_or_team_pair(self):
        rows = [
            {"matchNo": "周二001", "team1": "主队", "team2": "客队"},
            {"matchNo": "周二002", "team1": "主队", "team2": "另一客队"},
        ]
        match = {"match_no": "周二001", "home_team": "主队", "away_team": "客队"}
        self.assertEqual(SinaClient._find(rows, match)["matchNo"], "周二001")
        mismatch = {"match_no": "周三001", "home_team": "主队", "away_team": "不同客队"}
        self.assertIsNone(SinaClient._find(rows, mismatch))

    def test_no_market_is_explicitly_flagged(self):
        result = build_decision({}, {"home_win": 0.5, "draw": 0.3, "away_win": 0.2,
                                     "confidence": "low", "market_probabilities": None})
        codes = {x["code"] for x in result["risk_flags"]}
        self.assertIn("NO_MARKET_BASELINE", codes)
        self.assertIn("LOW_DATA_CONFIDENCE", codes)

if __name__ == "__main__":
    unittest.main()
