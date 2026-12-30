import unittest

from football_engine.analyzer.poisson import predict, score_matrix


class DixonColesTests(unittest.TestCase):
    def test_score_matrix_is_normalized(self):
        matrix = score_matrix(1.45, 1.10)
        self.assertAlmostEqual(sum(sum(row) for row in matrix), 1.0, places=10)
        self.assertTrue(all(value >= 0 for row in matrix for value in row))

    def test_zero_rho_recovers_independent_poisson(self):
        matrix = score_matrix(1.45, 1.10, rho=0.0)
        # Finite score grids are renormalized; independence is preserved by
        # the rank-one 2x2 submatrix determinant being zero.
        self.assertAlmostEqual(matrix[0][0] * matrix[1][1],
                               matrix[0][1] * matrix[1][0], places=12)

    def test_dixon_coles_changes_low_score_relative_mass(self):
        home, away, rho = 1.45, 1.10, -0.08
        independent = score_matrix(home, away, rho=0.0)
        corrected = score_matrix(home, away, rho=rho)
        ratio_independent = independent[0][1] / independent[1][0]
        ratio_corrected = corrected[0][1] / corrected[1][0]
        expected = (1 + home * rho) / (1 + away * rho)
        self.assertAlmostEqual(ratio_corrected / ratio_independent, expected, places=8)

    def test_outcome_probabilities_sum_to_one(self):
        result = predict(1.45, 1.10)
        self.assertAlmostEqual(result["home_win"] + result["draw"] + result["away_win"], 1.0, places=10)
        self.assertEqual(result["score_model"], "dixon_coles")


if __name__ == "__main__":
    unittest.main()
