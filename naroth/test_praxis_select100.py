import unittest
import praxis_select100 as select


class PraxisSelectTests(unittest.TestCase):
    def base(self):
        return {"correct": 10, "represented": 4, "paired": 5, "choice": 20, "replay_loss": 1.0,
                "median_seconds": 1.0,
                "groups": {g: 2 for g in ("arithmetic", "construction", "code", "retrieval", "planning", "dialogue")}}

    def row(self, step, correct, parameters):
        metric = self.base()
        metric.update(correct=correct)
        return {"status": "verified", "selected_step": step, "parameters": parameters, "metric": metric}

    def test_compact_removes_details(self):
        value = {"correct": 3, "details": [{"x": 1}], "groups": {"code": 1}}
        self.assertEqual(select.compact(value), {"correct": 3, "groups": {"code": 1}})

    def test_choose_requires_complete_matrix_and_picks_best_eligible(self):
        base = self.base()
        rows = {"generative": self.row(600, 12, 100),
                "copy": self.row(900, 14, 120),
                "contrast": self.row(0, 20, 80)}
        self.assertEqual(select.choose(rows, base), ("copy", "development_only"))
        partial = dict(rows)
        partial.pop("copy")
        self.assertEqual(select.choose(partial, base), ("parent", "incomplete_matrix"))
        no_gain = {arm: dict(row, metric=dict(base)) for arm, row in rows.items()}
        self.assertEqual(select.choose(no_gain, base), ("parent", "no_eligible_candidate"))


if __name__ == '__main__':
    unittest.main()
