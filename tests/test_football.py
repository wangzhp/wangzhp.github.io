import unittest
from football_engine.analyzer.poisson import predict
from football_engine.analyzer.predictor import analyze, _market_probabilities, _provider_odds
from football_engine.sources.api_football import _team_form, _head_to_head
from football_engine.sources.official import _normalize_sporttery, _normalize_sporttery_results, _odds_for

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

    def test_market_source_precedence_is_consistent(self):
        match = {
            "odds": {},
            "features": {
                "sina_odds": {"home": 2.0, "draw": 3.0, "away": 4.0, "source": "sina_jczq"},
                "market_odds": [{"market": "Match Winner", "bookmaker": "Book",
                    "values": [{"value": "Home", "odd": "1.8"}, {"value": "Draw", "odd": "3.4"}, {"value": "Away", "odd": "4.5"}]}]
            }
        }
        result = analyze(match)
        self.assertEqual(result["market_probabilities"]["source"], "sina_jczq")

    def test_missing_data_low_confidence(self):
        p = analyze({})
        self.assertEqual(p["confidence"], "low")
        self.assertTrue(p["risk_notes"])

    def test_official_sporttery_payload_parser(self):
        payload = {"success": True, "value": {"matchInfoList": [{
            "subMatchList": [{
                "matchId": 998877, "matchNumStr": "周二001", "leagueAllName": "测试联赛",
                "matchDate": "2026-12-30", "matchTime": "20:00:00",
                "homeTeamAllName": "主队", "awayTeamAllName": "客队",
                "homeTeamId": 101, "awayTeamId": 202, "matchStatus": "Selling",
                "had": {"h": "2.10", "d": "3.20", "a": "3.40"},
                "hhad": {"h": "3.10", "d": "3.20", "a": "2.10", "goalLineValue": "-1"},
                "crs": {"s01s00": "7.00"}, "ttg": {"s2": "3.50"}, "hafu": {"hh": "2.50"}
            }]
        }]}}
        rows = _normalize_sporttery(payload)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "OPEN")
        self.assertEqual(rows[0]["match_no"], "周二001")
        self.assertEqual(rows[0]["odds"]["home"], 2.1)
        self.assertEqual(rows[0]["handicap"], -1)
        self.assertIn("crs", rows[0]["official_markets"])

    def test_official_settled_result_payload(self):
        payload = {"value": {"matchResultList": [
            {"matchNumStr": "周二001", "homeScore": "2", "awayScore": "1"},
            {"matchNumStr": "周二002", "homeScore": "", "awayScore": ""}
        ]}}
        results = _normalize_sporttery_results(payload)
        self.assertEqual(results["周二001"]["home"], 2)
        self.assertEqual(results["周二001"]["away"], 1)
        self.assertTrue(results["周二001"]["verified"])
        self.assertNotIn("周二002", results)

    def test_official_unified_payload_without_pool_code_schema(self):
        payload = {"success": True, "value": {"matchInfoList": [{
            "businessDate": "2026-12-30",
            "subMatchList": [{
                "matchNumStr": "周三001", "leagueAbbName": "测试联赛",
                "matchDate": "2026-12-30", "matchTime": "20:00:00",
                "homeTeamAbbName": "主队", "awayTeamAbbName": "客队",
                "showSellStatus": "1",
                "had": {"h": "2.10", "d": "3.20", "a": "3.40"},
                "hhad": {"goalLine": "-1", "h": "3.10", "d": "3.20", "a": "2.10"},
                "crs": {}, "ttg": {"s2": "3.50"}, "hafu": {}
            }]
        }]}}
        rows = _normalize_sporttery(payload)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "2026-12-30_周三001")
        self.assertEqual(rows[0]["home_team"], "主队")
        self.assertEqual(rows[0]["status"], "OPEN")
        self.assertEqual(rows[0]["odds"]["away"], 3.4)

    def test_official_odds_trend_parser(self):
        market = _odds_for({"h": "2.10", "hf": "1", "d": "3.20", "df": "0", "a": "3.40", "af": "-1", "updateTime": "12:30:00"})
        self.assertEqual(market["trends"], {"h": "up", "d": "flat", "a": "down"})
        self.assertEqual(market["h"], 2.1)

    def test_head_to_head_from_recent_fixtures(self):
        fixtures = [{"fixture": {"id": 9, "date": "2026-12-01"}, "teams": {
            "home": {"id": 10, "name": "A"}, "away": {"id": 20, "name": "B"}},
            "goals": {"home": 2, "away": 1}}]
        rows = _head_to_head(fixtures, 10, 20)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["current_teams_result"], "W")

    def test_recent_form_parser(self):
        fixtures = [{"fixture": {"date": "2026-12-01"}, "teams": {"home": {"id": 10, "name": "A"}, "away": {"id": 20, "name": "B"}}, "goals": {"home": 2, "away": 1}}]
        form = _team_form(fixtures, 10)
        self.assertEqual(form["last5"], "W")
        self.assertEqual(form["goals_for_avg"], 2)

if __name__ == "__main__":
    unittest.main()
