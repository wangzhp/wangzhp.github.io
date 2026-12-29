import unittest
from football_engine.analyzer.poisson import predict

class ProbabilityTests(unittest.TestCase):
    def test_outcomes_sum_to_one(self):
        p = predict(1.45, 1.1)
        self.assertAlmostEqual(p["home_win"] + p["draw"] + p["away_win"], 1.0, places=8)
    def test_scores_exist(self):
        self.assertEqual(len(predict(1.4, 1.0)["top_scores"]), 5)

if __name__ == "__main__":
    unittest.main()
