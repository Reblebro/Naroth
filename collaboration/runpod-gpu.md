# Runpod GPU option for Naroth native training

`naroth/runpod_gpu.py` is an opt-in launcher for a Runpod GPU Pod. The Naroth coding CLI (`naroth`, `Naroth`) and the native tests do not import it and do not need it. The launcher uses the `runpod` Python SDK (`runpod==2.5.0` in `naroth/requirements-runpod.txt`).

This is only the prepared local setup. It does not deploy, upload, create, or rent anything unless you pass `--create` yourself.

## Local setup and check without a key

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r naroth/requirements-runpod.txt
.venv/bin/python naroth/runpod_gpu.py --plan
.venv/bin/python -m unittest discover -s naroth -p test_runpod_gpu.py -v
```

`--plan` prints the Pod request as JSON and makes no network call. It needs no API key.

## What the Pod runs

The launcher asks Runpod for a PyTorch CUDA container image. The container clones the Naroth repository, prints the PyTorch version and whether CUDA is available, then runs the workload command in the `naroth/` directory. The default command is the native cognition refinement:

```bash
python3 cognition_train97.py --parent seed/best.pt --replay corpus.jsonl --out runs-runpod/cognition --steps 600
```

You can change the workload with `--command`, the GPU with `--gpu`, the branch with `--ref`, and the repository with `--repo-url`.

The current native training scripts use CPU tensors and two CPU threads. A GPU Pod gives you a GPU environment, but those scripts do not use CUDA speedup until their training code moves tensors to the GPU. Do not expect a GPU speedup from the current scripts.

## Optional key

The launcher reads the API key from the `RUNPOD_API_KEY` environment variable. The example file `.env.example` keeps it empty. Do not commit a real key.

```bash
export RUNPOD_API_KEY=...   # your own key; not stored in this repository
python3 naroth/runpod_gpu.py --create
python3 naroth/runpod_gpu.py --list
python3 naroth/runpod_gpu.py --stop <POD_ID>
```

`--create`, `--list`, and `--stop` are the only actions that contact Runpod. Each one refuses to run when `RUNPOD_API_KEY` is empty. Creating a Pod rents GPU time on your Runpod account.
