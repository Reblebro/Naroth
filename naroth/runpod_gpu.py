"""Opt-in Runpod Pod launcher for Naroth's PyTorch native training workload.

This module is not imported by the Naroth coding CLI or by native training.
It needs the optional `runpod` package (see requirements-runpod.txt) and an
API key only when it talks to the Runpod service. `--plan` makes no network
call and needs no key. It never creates a Pod unless `--create` is passed.
"""
import argparse
import json
import os
import shlex
import sys

import runpod

API_KEY_ENV = "RUNPOD_API_KEY"
DEFAULT_IMAGE = "runpod/pytorch:2.6.0-py3.11-cuda12.4.1-devel-ubuntu22.04"
DEFAULT_GPU = "NVIDIA GeForce RTX 4090"
DEFAULT_REPO = "https://github.com/Reblebro/Naroth.git"
DEFAULT_REF = "main"
DEFAULT_COMMAND = (
    "python3 cognition_train97.py --parent seed/best.pt --replay corpus.jsonl "
    "--out runs-runpod/cognition --steps 600"
)


def read_api_key():
    """Return the Runpod API key from the environment, or None if unset."""
    value = os.environ.get("RUNPOD_API_KEY", "").strip()
    return value or None


def build_startup(command, repo_url, ref):
    """Return the Pod container command that clones Naroth and runs the workload."""
    clone = (
        "if [ ! -d /workspace/Naroth/.git ]; then "
        "git clone --depth 1 --branch " + shlex.quote(ref) + " "
        + shlex.quote(repo_url) + " /workspace/Naroth; fi"
    )
    check = (
        "python3 -c \"import torch;print(torch.__version__,"
        "torch.cuda.is_available())\"" 
    )
    script = "set -euo pipefail; " + clone + "; cd /workspace/Naroth/naroth; " + check + "; " + command
    return "bash -lc " + shlex.quote(script)


def pod_request(args):
    """Build the Runpod create_pod request without sending it."""
    return {
        "name": args.name,
        "image_name": args.image,
        "gpu_type_id": args.gpu,
        "cloud_type": args.cloud_type,
        "gpu_count": 1,
        "volume_in_gb": args.volume_in_gb,
        "container_disk_in_gb": args.container_disk_in_gb,
        "ports": "8888/http",
        "env": {
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        "docker_args": build_startup(args.command, args.repo_url, args.ref),
    }


def build_parser():
    parser = argparse.ArgumentParser(
        description=(
            "Prepare or run an opt-in Runpod GPU Pod for Naroth native training. "
            "No network call or key is needed for --plan. No Pod is created unless --create is passed."
        )
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", action="store_true", help="print the Pod request as JSON and stop (default)")
    action.add_argument("--create", action="store_true", help="create the Pod through the Runpod SDK (needs RUNPOD_API_KEY)")
    action.add_argument("--list", action="store_true", help="list Pods in the Runpod account (needs RUNPOD_API_KEY)")
    action.add_argument("--stop", metavar="POD_ID", help="stop one Pod by id (needs RUNPOD_API_KEY)")
    parser.add_argument("--name", default="naroth-native-train", help="Pod name")
    parser.add_argument("--gpu", default=DEFAULT_GPU, help="Runpod GPU type id")
    parser.add_argument("--image", default=DEFAULT_IMAGE, help="container image")
    parser.add_argument("--cloud-type", default="ALL", choices=["ALL", "SECURE", "COMMUNITY"], help="Runpod cloud type")
    parser.add_argument("--repo-url", default=DEFAULT_REPO, help="Git repository cloned inside the Pod")
    parser.add_argument("--ref", default=DEFAULT_REF, help="Git branch or tag cloned inside the Pod")
    parser.add_argument("--command", default=DEFAULT_COMMAND, help="workload command run in the cloned naroth/ directory")
    parser.add_argument("--volume-in-gb", type=int, default=20, help="Pod volume size in GB")
    parser.add_argument("--container-disk-in-gb", type=int, default=30, help="container disk size in GB")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.plan and read_api_key() is None:
        print("runpod_gpu: error: " + API_KEY_ENV + " is not set; use --plan to check the request without a key", file=sys.stderr)
        return 2
    try:
        if args.create:
            result = runpod.create_pod(**pod_request(args))
            print(json.dumps({"created": result}, indent=2, ensure_ascii=False))
        elif args.list:
            pods = runpod.get_pods(api_key=read_api_key())
            print(json.dumps([{"id": p.get("id"), "name": p.get("name"), "status": p.get("desiredStatus")} for p in pods], indent=2, ensure_ascii=False))
        elif args.stop:
            result = runpod.stop_pod(args.stop)
            print(json.dumps({"stopped": result}, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(pod_request(args), indent=2, ensure_ascii=False))
    except Exception as exc:
        print("runpod_gpu: error: " + type(exc).__name__ + ": " + str(exc)[:300], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
