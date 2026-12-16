import unittest
import multiplicity_select99 as select


class MultiplicitySelectTests(unittest.TestCase):
    def metrics(self, choice, free, replay=1.0, code=10, dialogue=10):
        return {"choice": {"correct_both": choice, "total": 240},
                "free": {"correct": free, "total": 48, "groups": {"code": code, "dialogue": dialogue}},
                "replay_loss": replay}

    def test_summary_uses_composite_score(self):
        summary = select.summary(self.metrics(120, 24))
        self.assertEqual(summary["paired"], 120)
        self.assertEqual(summary["free"], 24)
        self.assertEqual(summary["free_groups"], {"code": 10, "dialogue": 10})
        self.assertEqual(summary["replay_loss"], 1.0)
        self.assertEqual(summary["composite"], 1.0)

    def test_choose_requires_complete_matrix_and_development_gain(self):
        base = self.metrics(100, 20)
        rows = {
            "control": dict(status="verified", selected_step=400, parameters=100, metrics=self.metrics(120, 24, replay=1.1)),
            "depth": dict(status="verified", selected_step=400, parameters=120, metrics=self.metrics(140, 26, replay=1.1, code=11, dialogue=11)),
            "compose": dict(status="verified", selected_step=400, parameters=110, metrics=self.metrics(120, 24, replay=1.1)),
        }
        self.assertEqual(select.choose(rows, base), ("depth", "development_only"))
        partial = dict(rows)
        partial.pop("compose")
        self.assertEqual(select.choose(partial, base), ("parent", "incomplete_matrix"))
        no_gain = {arm: dict(row, metrics=dict(base)) for arm, row in rows.items()}
        self.assertEqual(select.choose(no_gain, base), ("parent", "no_development_gain"))


if __name__ == '__main__':
    unittest.main()
