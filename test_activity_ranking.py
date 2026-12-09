import unittest
from unittest.mock import patch

from activity_ranking import generate_explanations, recommend, select_matches
from activity_retrieval import embedding_query


def activity(activity_id, similarity, cost=0, minutes=10, environment="indoor"):
    return {
        "activity_id": activity_id, "similarity": similarity, "max_cost": cost,
        "duration_max": minutes, "environment": environment, "description": "A catalog activity.",
    }


class ActivityRankingTests(unittest.TestCase):
    def test_query_aliases_preserve_context(self):
        self.assertEqual(embedding_query("Boba at Akhihi", ["with friends"]), "bubble tea at Akihi\nwith friends")
        self.assertEqual(embedding_query("skating", []), "roller skating")

    @patch("activity_ranking.model_request")
    def test_generation_rejects_unsupported_text(self, request):
        candidate = dict(activity("ACT-195", .8), name="Bubble Tea at Akihi", benefits=["refreshment"])
        request.return_value = {"message": {"content": '{"ACT-195":"Free bubble tea."}'}}
        self.assertEqual(generate_explanations("boba", (), [candidate]), ({}, "catalog_fallback"))

    def test_low_scores_remain_eligible_and_order_is_stable(self):
        candidates = [activity("ACT-109", .60), activity("ACT-108", .599999),
                      activity("ACT-107", .95), activity("ACT-106", .95)]
        picks, count = select_matches(candidates, {"budget": None, "available_time": None})
        self.assertEqual(count, 4)
        self.assertEqual([pick["activity_id"] for pick in picks], ["ACT-106", "ACT-107", "ACT-109", "ACT-108"])

    def test_hard_limits_and_maximum_of_twelve(self):
        candidates = [activity(f"ACT-{100 + i}", .80) for i in range(20)]
        candidates += [activity("ACT-120", .99, cost=1), activity("ACT-121", .99, minutes=11),
                       activity("ACT-122", .99, environment="outdoor")]
        picks, count = select_matches(candidates, {"budget": 0, "available_time": 10, "environment": "indoor"})
        self.assertEqual(count, 20)
        self.assertEqual(len(picks), 12)
        self.assertTrue(all(pick["activity_id"] < "ACT-120" for pick in picks))

    @patch("activity_ranking.retrieve_candidates")
    def test_empty_pool_and_context(self, retrieve):
        retrieve.return_value = {"requirements": {"budget": None, "available_time": None}, "candidates": []}
        result = recommend("Something similar", context=["I would like to go skating"])
        retrieve.assert_called_once_with("Something similar", limit=None, context=["I would like to go skating"])
        self.assertEqual(result["recommendations"], [])
        self.assertTrue(result["reason"])


if __name__ == "__main__":
    unittest.main()
