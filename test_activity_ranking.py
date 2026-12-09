import unittest
from unittest.mock import patch

from activity_ranking import explain, explanation_facts, rank_candidates, recommend


def activity(activity_id, similarity, cost=0, minutes=10):
    return {
        "activity_id": activity_id, "name": activity_id, "similarity": similarity,
        "min_cost": cost, "max_cost": cost, "duration_min": minutes, "duration_max": minutes,
        "benefits": ["accomplishment"], "suitable_goals": ["finish a project"],
        "suitable_moods": ["Creative"], "energy_level": "low", "social_level": "solo",
    }


def needs(budget=None, time=None):
    return {"budget": budget, "available_time": time, "desired_benefits": ["accomplishment"],
            "goals": [], "mood": [], "energy": None, "social_preference": None}


class ActivityRankingTests(unittest.TestCase):
    def test_hard_limits_use_range_maximum_and_allow_free(self):
        paid = dict(activity("ACT-01", .99, cost=1), min_cost=0)
        long = dict(activity("ACT-02", .98, minutes=11), duration_min=5)
        free = activity("ACT-03", .50)
        picks, eligible = rank_candidates([paid, long, free], needs(budget=0, time=10))
        self.assertEqual((eligible, [pick["activity_id"] for pick in picks]), (1, ["ACT-03"]))

    def test_rank_breaks_score_ties_by_id(self):
        picks, eligible = rank_candidates(
            [activity("ACT-09", .50), activity("ACT-07", .50), activity("ACT-08", .50)],
            needs(),
        )
        self.assertEqual((eligible, [pick["activity_id"] for pick in picks]), (3, ["ACT-07", "ACT-08"]))

    def test_feedback_reranks_without_relaxing_limits(self):
        candidates = [activity("ACT-01", .9, cost=5), activity("ACT-02", .7),
                      activity("ACT-03", .68)]
        picks, eligible = rank_candidates(
            candidates, needs(budget=0), feedback={"ACT-01": "helpful", "ACT-02": "not_for_me"},
        )
        self.assertEqual((eligible, [pick["activity_id"] for pick in picks]), (2, ["ACT-03", "ACT-02"]))

    def test_indoor_request_excludes_an_outdoor_candidate(self):
        picks, eligible = rank_candidates(
            [dict(activity("ACT-01", .95), environment="outdoor"),
             dict(activity("ACT-02", .60), environment="indoor")],
            dict(needs(), environment="indoor"),
        )
        self.assertEqual((eligible, [pick["activity_id"] for pick in picks]), (1, ["ACT-02"]))

    @patch("activity_ranking.model_request")
    def test_explanation_includes_requested_benefit(self, model):
        model.return_value = {"message": {"content": '{"ACT-03":["energy","social"]}'}}
        picks, mode = explain([activity("ACT-03", .50)], needs())
        self.assertEqual(mode, "ollama")
        self.assertEqual(picks[0]["explanation_facts"], ["benefit_0", "energy"])
        self.assertIn("accomplishment", picks[0]["explanation"])

    @patch("activity_ranking.model_request")
    @patch("activity_ranking.retrieve_candidates")
    def test_zero_eligible_skips_explanation_and_one_uses_grounded_fallback(self, retrieve, model):
        candidate = activity("ACT-03", .50)
        retrieve.return_value = {"requirements": needs(time=9), "candidates": [candidate]}
        empty = recommend("I have 9 minutes.")
        self.assertEqual(empty["recommendations"], [])
        self.assertIn("No eligible", empty["reason"])
        model.assert_not_called()

        request_needs = needs(time=10)
        retrieve.return_value = {"requirements": request_needs, "candidates": [candidate]}
        model.return_value = {"message": {"content": '{"ACT-03":["invented_fact"]}'}}
        result = recommend("I have 10 minutes.")
        self.assertEqual(result["explanation_mode"], "catalog_fallback")
        self.assertIn("Only one", result["reason"])
        pick, = result["recommendations"]
        self.assertEqual(pick["explanation"], explanation_facts(candidate, request_needs)["benefit_0"])


if __name__ == "__main__":
    unittest.main()
