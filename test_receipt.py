import json
import unittest
from unittest.mock import patch

import app


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.card = {
            "id": "ACT-01",
            "title": "Paper collage",
            "passage": "Cut and arrange old magazines on scrap paper.",
            "receipt_context": {
                "hands_on": "Arrange images by hand.",
                "low_effort": "Start with scrap paper and old magazines.",
            },
        }

    @patch.object(app, "model_request")
    def test_only_matching_notes_are_sent_and_displayed(self, model):
        model.return_value = {"response": '{"answer":"Try arranging magazine images by hand."}'}
        receipt = app.generate_receipt("I want something hands-on", self.card, ["hands_on"])
        request = model.call_args.args[1]
        sent = json.loads(request["prompt"].split("\n", 1)[1])
        self.assertEqual(receipt["evidence"], {"passage": sent["passage"], "notes": sent["notes"]})
        self.assertEqual([note["trait"] for note in sent["notes"]], ["hands_on"])
        self.assertEqual(receipt["citation"]["url"], "/source/ACT-01")

    @patch.object(app, "model_request")
    def test_passage_only_and_one_retry(self, model):
        model.side_effect = [
            {"response": '{"answer":""}'},
            {"response": '{"answer":"Try making a collage with scrap paper."}'},
        ]
        receipt = app.generate_receipt("Something to do", self.card, ["outdoor"])
        self.assertEqual(receipt["evidence"]["notes"], [])
        self.assertEqual(model.call_count, 2)

    @patch.object(app, "model_request", return_value={"response": "unstructured text"})
    def test_failed_retry_leaves_no_generated_answer(self, model):
        with self.assertRaisesRegex(ValueError, "Invalid receipt response"):
            app.generate_receipt("Something to do", self.card)
        self.assertEqual(model.call_count, 2)


if __name__ == "__main__":
    unittest.main()
