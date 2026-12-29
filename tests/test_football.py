import unittest
from football_engine.analyzer.poisson import predict
from football_engine.analyzer.predictor import analyze, _market_probabilities, _provider_odds
from football_engine.sources.api_football import _team_form

class ProbabilityTests(unittest.TestCase):
    def test_outcomes_sum_to_one(self):
        p = predict(1.45, 1.1)
        self.assertAlmostEqual(p["home_win"] + p["draw"] + p["away_win"], 1.0, places=8)

    def test_scores_exist(self):
        self.assertEqual(len(predict(1.4, 1.0)["top_scores"]), 5)

    def test_extended_markets(self):
        p = analyze({"handicap": -1, "features": {"home_goal_expectation": 1.7, "away_goal_expectation": 1.0, "features_verified": True}})
        self.assertAlmostEqual(sum(p["handicap_1x2"].values()), 1.0, places=6)
        self.assertAlmostEqual(p["over_under_25"]["over"] + p["over_under_25"]["under"], 1.0, places=6)
        self.assertTrue(p["half_full"])
        self.assertIn("H/H", p["half_full"])

    def test_odds_remove_overround(self):
        p = _market_probabilities({"home": 2.0, "draw": 3.0, "away": 4.0})
        self.assertAlmostEqual(sum(p[k] for k in ("home", "draw", "away")), 1.0, places=8)
        self.assertGreater(p["overround"], 0)

    def test_provider_odds_mapping(self):
        odds = _provider_odds([{"bookmaker": "Test", "market": "Match Winner", "values": [
            {"value": "Home", "odd": "2.1"}, {"value": "Draw", "odd": "3.2"}, {"value": "Away", "odd": "3.5"}]}])
        self.assertEqual(odds["home"], 2.1)
        self.assertEqual(odds["source"], "Test")

    def test_missing_data_low_confidence(self):
        p = analyze({})
        self.assertEqual(p["confidence"], "low")
        self.assertTrue(p["risk_notes"])

    def test_recent_form_parser(self):
        fixtures = [{"fixture": {"date": "2026-12-01"}, "teams": {"home": {"id": 10, "name": "A"}, "away": {"id": 20, "name": "B"}}, "goals": {"home": 2, "away": 1}}]
        form = _team_form(fixtures, 10)
        self.assertEqual(form["last5"], "W")
        self.assertEqual(form["goals_for_avg"], 2)

if __name__ == "__main__":
    unittest.main()
