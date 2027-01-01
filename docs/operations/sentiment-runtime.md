# Pinned sentiment runtime

Operator evidence for the isolated sentiment worker (issue #63, tasks 1.2-1.3). This page records the
approved package pins, model attribution, local asset delivery, and measured resource use. The
end-to-end operator invocation and outage rehearsals live in
[the local runbook](local-runbook.md); recorded real-article and outage acceptance evidence lives in
[the issue #63 runtime acceptance record](../design/review/issue63-runtime-sentiment-acceptance.md).

## Approved pins and attribution

| Component | Pin | License |
|---|---|---|
| Model | `ProsusAI/finbert` @ `4556d13015211d73dccd3fdd39d39232506f3e43` (ADR-005) | Apache-2.0 |
| Inference runtime | `torch==2.16.0` CPU wheel from `https://download.pytorch.org/whl/cpu` | BSD-3-Clause |
| Tokenizer/model loader | `transformers==5.27.1` with locked transitive pins in `backend/uv.lock` | Apache-2.0 |
| Base image | `python:3.12.16-slim-bookworm` digest shared with the API and worker | PSF-2.0 |

Attribution travels with the assets: the model card `README.md` from the pinned revision stays in the
local cache next to the weights, and the API exposes the model version
(`ProsusAI/finbert@4556d13015211d73dccd3fdd39d39232506f3e43`) on every stored classification.

`backend/pyproject.toml` carries these pins in the opt-in `sentiment` extra, so the API and worker
runtime images keep their existing dependency set. `backend/Dockerfile` adds the `sentiment` target,
which syncs that extra and defaults to `python -m lab.news.run_once`; `docker-compose.yml` exposes it
as the `sentiment` service under the `sentiment` profile, and `make build` builds it alongside the
other images. The report publishes per-provider `failure_category` values and, for the classification
batch, `failure_categories`, so an operator sees why a pass was partial without any exception text.
Issue #81 reuses the same image target and pins for the long-running isolated
[model classification worker](model-inference-worker.md), which consumes leased PostgreSQL jobs
instead of the one-shot operator pass.

## Local asset delivery

Weights never enter Git or the image. The runtime reads a read-only cache mounted at `/models`
(`HF_HOME=/models`, `HF_HUB_OFFLINE=1`), and the adapter additionally requests
`local_files_only=True`, so an absent cache cannot fall back to a network download.

The pinned revision predates safetensors: its only PyTorch checkpoint is a legacy pickle
`pytorch_model.bin`. `torch` 2.x refuses that format under `weights_only=True`, and the runtime must
not weaken that default. Asset preparation therefore downloads only the pinned files and converts the
checkpoint to `model.safetensors` once, locally, before the operator pass runs:

```bash
docker build -f backend/Dockerfile --target sentiment -t csl-sentiment-runtime:local .
docker volume create csl-issue63-model-cache
docker run --rm --user 0:0 -v csl-issue63-model-cache:/models \
  -e HF_HUB_OFFLINE=0 -e HF_HUB_DISABLE_XET=1 csl-sentiment-runtime:local \
  python -c "from huggingface_hub import snapshot_download; snapshot_download(
    'ProsusAI/finbert', revision='4556d13015211d73dccd3fdd39d39232506f3e43',
    cache_dir='/models/hub',
    allow_patterns=['*.json', 'vocab.txt', 'pytorch_model.bin', 'README.md'])"
docker run --rm --user 0:0 --tmpfs /tmp -v csl-issue63-model-cache:/models \
  -i csl-sentiment-runtime:local python - <<'PY'
import pathlib
import torch
from safetensors.torch import save_file
snapshot = pathlib.Path("/models/hub/models--ProsusAI--finbert/snapshots/"
                        "4556d13015211d73dccd3fdd39d39232506f3e43")
state = torch.load(snapshot / "pytorch_model.bin", map_location="cpu", weights_only=False)
save_file({k: v.contiguous() for k, v in state.items()}, snapshot / "model.safetensors")
(snapshot / "pytorch_model.bin").unlink()
PY
docker run --rm --user 0:0 -v csl-issue63-model-cache:/models alpine:3.20 \
  chmod 644 /models/hub/models--ProsusAI--finbert/snapshots/*/model.safetensors
```

`HF_HUB_DISABLE_XET=1` keeps the download on plain HTTPS; the xet transport stalled in the verification
environment. Verified cache contents (418 MB total):

- `model.safetensors` — 437,965,876 bytes, 202 tensors, SHA-256
  `353c190bdae36d1ee8c6539c2bd9815dd032856a2d452690d849041f58b76ccd`, converted from the
  huggingface_hub-verified blob `e15a7b5738df7f17553399b6d94c6e2ff69c89245d066e8e5d183f5803a554e3`.
- `config.json`, `tokenizer_config.json`, `special_tokens_map.json`, `vocab.txt`, `README.md` at the
  pinned revision.

Point the compose service at the cache with `SENTIMENT_MODEL_CACHE` (default `./.model-cache`, which
is ignored by Git) or mount the prepared volume.

## Measured resource use

Measured on the verification host: Intel Core i5-11400H, 4 vCPU and 12.7 GiB visible to Docker 29.5.3
running on Ubuntu 24.04.4, container with read-only rootfs, read-only `/models` and `tmpfs` `/tmp`.
Each figure is a separate `docker run --rm` of the `sentiment` image loading the pinned cache and
classifying two texts (cold: import + load + first inference; warm: second inference).

| Measurement | Run 1 | Run 2 |
|---|---|---|
| Cold start (import, load, first inference) | 4.90 s | 4.47 s |
| Warm inference | 64 ms | 75 ms |
| Peak RSS | 710 MiB | 710 MiB |
| Peak RSS after warm inference | 712 MiB | 712 MiB |

Both runs returned identical probabilities (`0.9272/0.0355/0.0373` for a positive custody headline,
`0.0155/0.8744/0.1100` for a neutral disclosure headline), with `model_version` and
`score_mapping_version` reported as pinned above.

Image footprint reported by `docker images`: 3.44 GB, of which the `uv sync` layer is 2.52 GB
(`/app/.venv` is 1.3 GB, torch alone 862 MB) and the rest is the shared base. One pending batch is
bounded at 100 articles, about 6 s of warm inference on top of the cold start.

## Missing assets yield no prediction

With the cache absent, the same image raises `OSError` ("couldn't find them in the cached files")
instead of producing a label, and `python -m lab.news.run_once` reports `classified` 0, every
attempted article unclassified, `classification.failure_categories` `["model_assets_unavailable"]`,
status `partial` and exit code 1. The unit test
`test_missing_model_assets_cannot_yield_a_prediction` keeps that contract. Two further categories
distinguish an absent runtime (`model_runtime_missing`, for images without the `sentiment` extra) from
an invalid output (`invalid_model_output`).
