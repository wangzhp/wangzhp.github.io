import unittest

from football_engine.analyzer.poisson import predict, score_matrix


class DixonColesTests(unittest.TestCase):
    def test_score_matrix_is_normalized(self):
        matrix = score_matrix(1.45, 1.10)
        self.assertAlmostEqual(sum(sum(row) for row in matrix), 1.0, places=10)
        self.assertTrue(all(value >= 0 for row in matrix for value in row))

    def test_zero_rho_recovers_independent_poisson(self):
        matrix = score_matrix(1.45, 1.10, rho=0.0)
        self.assertAlmostEqual(matrix[0][0], __import__("math").exp(-1.45) * __import__("math").exp(-1.10), places=10)

    def test_dixon_coles_changes_only_low_score_cells_before_normalization(self):
        import math
        home, away, rho = 1.45, 1.10, -0.08
        independent = score_matrix(home, away, rho=0.0)
        corrected = score_matrix(home, away, rho=rho)
        # The 2:2 cell is unchanged by tau; differences there are only the
        # common normalization factor, while relative low-score ratios move.
        ratio_independent = independent[0][1] / independent[1][0]
        ratio_corrected = corrected[0][1] / corrected[1][0]
        expected = (1 + home * rho) / (1 + away * rho)
        self.assertAlmostEqual(ratio_corrected / ratio_independent, expected, places=8)
        self.assertTrue(math.isfinite(corrected[0][0]))

    def test_outcome_probabilities_sum_to_one(self):
        result = predict(1.45, 1.10)
        self.assertAlmostEqual(result["home_win"] + result["draw"] + result["away_win"], 1.0, places=10)
        self.assertEqual(result["score_model"], "dixon_coles")


if __name__ == "__main__":
    unittest.main()
