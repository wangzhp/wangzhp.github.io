import unittest
from football_engine.analyzer.poisson import predict
from football_engine.analyzer.predictor import analyze

class ProbabilityTests(unittest.TestCase):
    def test_outcomes_sum_to_one(self):
        p = predict(1.45, 1.1)
        self.assertAlmostEqual(p["home_win"] + p["draw"] + p["away_win"], 1.0, places=8)
    def test_scores_exist(self):
        self.assertEqual(len(predict(1.4, 1.0)["top_scores"]), 5)
    def test_extended_markets(self):
        p = analyze({"handicap": -1, "features": {"home_xg": 1.7, "away_xg": 1.0, "features_verified": True}})
        self.assertAlmostEqual(sum(p["handicap_1x2"].values()), 1.0, places=6)
        self.assertAlmostEqual(p["over_under_25"]["over"] + p["over_under_25"]["under"], 1.0, places=6)
        self.assertTrue(p["half_full"])
    def test_missing_data_low_confidence(self):
        p = analyze({})
        self.assertEqual(p["confidence"], "low")
        self.assertTrue(p["risk_notes"])

if __name__ == "__main__":
    unittest.main()
