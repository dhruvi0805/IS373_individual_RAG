import unittest

from mood_search import analyze, eligible_for_mood, preference_notices


class MoodSearchTests(unittest.TestCase):
    def test_mixed_intent_and_negation(self):
        mood = analyze("Hungry and bored, don’t want coffee")
        self.assertEqual(mood["intents"], {"food"})
        self.assertIn("playful", mood["inferred"])
        self.assertEqual(mood["excluded"], {"coffee"})
        self.assertTrue(eligible_for_mood({"traits": ["food", "meal"]}, mood))
        self.assertFalse(eligible_for_mood({"traits": ["food", "meal", "coffee"]}, mood))

    def test_figurative_or_negated_hunger(self):
        self.assertFalse(analyze("Starving for creative ideas")["intents"])
        mood = analyze("Not hungry, just bored")
        self.assertFalse(mood["intents"])
        self.assertIn("playful", mood["inferred"])

    def test_recent_mood_and_exact_food_type(self):
        self.assertEqual(analyze("Hungry, need lunch")["intents"], {"meal"})
        mood = analyze("I used to be tired, but now I’m energized")
        self.assertIn("active", mood["inferred"])
        self.assertNotIn("low_effort", mood["inferred"])

    def test_hard_filters_require_catalog_metadata(self):
        mood = analyze("Indoors only and must be seated")
        self.assertEqual(mood["required"], {"indoor", "seated"})
        self.assertFalse(eligible_for_mood({"traits": ["indoor"]}, mood))
        self.assertTrue(eligible_for_mood({"traits": ["indoor", "seated"]}, mood))
        self.assertIn("indoor", analyze("Maybe indoors")["inferred"])
        self.assertFalse(analyze("Maybe indoors")["required"])

    def test_cues_suggest_limits_without_changing_them(self):
        mood = analyze("No money and only 10 minutes")
        self.assertEqual(len(preference_notices(mood, 30, 10, None)), 2)
        self.assertEqual(preference_notices(mood, 10, 0, 1), [])


if __name__ == "__main__":
    unittest.main()
