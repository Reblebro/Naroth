"""Round targeting-word-boundary tests."""
from __future__ import annotations

import ast
import unittest

from naroth_cli import native_planner


class TestTargetingWordBoundary(unittest.TestCase):
    def test_frame_interval_does_not_pick_crash_frames_frame(self):
        frame_node = ast.parse("def frame(x):\n    return x\n").body[0]
        init_node = ast.parse("def __init__(self, frame_interval=0.08):\n    self.frame_interval = max(0.001, int(frame_interval))\n").body[0]
        functions = {
            "crash_frames.frame": [{"path": "crash_frames.py", "node": frame_node, "data": {}}],
            "SessionPresenter.__init__": [{"path": "presenter.py", "node": init_node, "data": {}}],
        }
        # No resolvable target_candidates and no containing line, so the
        # last-resort scan runs. The failing text holds "frame_interval".
        context = {
            "target_candidates": [
                {"function": "nonexistent_xyz", "path": "presenter.py", "line": 999},
            ],
            "failing_assertion": "assert p.frame_interval == 0.5",
            "assertion_calls": [],
        }
        name, reason, target = native_planner._find_target_from_failure(functions, context)
        self.assertNotEqual(name, "crash_frames.frame")


if __name__ == "__main__":
    unittest.main()
