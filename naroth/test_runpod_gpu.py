"""Local checks for the opt-in Runpod Pod launcher. No network or key is used."""
import importlib.util
import io
import json
import os
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest import mock

HAS_RUNPOD = importlib.util.find_spec("runpod") is not None


@unittest.skipUnless(HAS_RUNPOD, "optional runpod package is not installed")
class RunpodGpuTests(unittest.TestCase):
    def setUp(self):
        import runpod_gpu
        self.mod = runpod_gpu

    def test_plan_needs_no_key_and_builds_pod_request(self):
        out = io.StringIO()
        env = {k: v for k, v in os.environ.items() if k != "RUNPOD_API_KEY"}
        with mock.patch.dict(os.environ, env, clear=True), redirect_stdout(out):
            code = self.mod.main(["--plan"])
        self.assertEqual(code, 0)
        request = json.loads(out.getvalue())
        self.assertEqual(request["name"], "naroth-native-train")
        self.assertEqual(request["gpu_count"], 1)
        self.assertIn("cognition_train97.py --parent seed/best.pt", request["docker_args"])
        self.assertNotIn("RUNPOD_API_KEY", json.dumps(request))

    def test_create_refuses_without_key_before_any_call(self):
        env = {k: v for k, v in os.environ.items() if k != "RUNPOD_API_KEY"}
        err = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(self.mod.runpod, "create_pod") as create, redirect_stderr(err):
            code = self.mod.main(["--create"])
        self.assertEqual(code, 2)
        create.assert_not_called()
        self.assertIn("RUNPOD_API_KEY is not set", err.getvalue())

    def test_read_api_key_reads_environment(self):
        with mock.patch.dict(os.environ, {"RUNPOD_API_KEY": "  local-example  "}, clear=True):
            self.assertEqual(self.mod.read_api_key(), "local-example")
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(self.mod.read_api_key())


if __name__ == "__main__":
    unittest.main()
