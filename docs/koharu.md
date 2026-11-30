# Koharu engine migration

## Status

The worker now calls our headless Koharu adapter instead of PanelCleaner. The
Discord, credits, queue and Drive contracts are unchanged. `/clean` runs upstream
`detect` + `inpaint` only. It does not translate users' pages unexpectedly.
Original pages are passed without the former JPEG compression/resizing/splitting.
Existing upload limits and request cleanup/expiration still apply.

**Native compilation and real model inference have not been validated in this
workspace. Do not deploy this migration before the smoke test below.** Missing
binaries fail explicitly; there is no silent fallback to the old engine.

## Build on the inference server (Linux)

Install Git, Rust/Cargo and the native prerequisites required by Koharu's runtime
(Torch/llama/diffusion native libraries and your GPU toolchain). Consult the pinned
upstream sources, not Shenron's former SDK instructions.

```sh
./scripts/build_koharu.sh
```

The script fetches `https://github.com/koharu-rs/koharu` at revision
`1b6b6e246e51d33ee38249cebaa6e9ed08297280` and builds our example within that
workspace, reusing its dependency versions and lockfile. Native sources/build
outputs live in ignored `.external/` and `bin/`; our adapter source and build
instructions are tracked here. Save that checkout externally for offline backup.
This is a custom adapter, **not** upstream's desktop executable or Shenron SDK.

Set `KOHARU_BINARY` to the absolute installed binary path when running outside the
repository root. Models download on first use and require outbound access to
upstream model hosts. Provision caches as the same OS user that runs the worker.
Rendering may require a graphics/Vulkan device even with CPU model inference.
No fixed memory or speed guarantee is made.

## Configuration and stages

By default the adapter reads the current OS user's upstream Koharu `[pipeline]`
settings through `koharu_config::get`. Alternatively set `KOHARU_CONFIG_PATH` to a
private JSON file containing a `PipelineConfig` object. Its fields are `detector`,
`recognizer`, `inpainter`, `translator`; use the pinned upstream definitions for
model-specific fields. Defaults select upstream models; changing engines does
not itself guarantee better restoration quality. Review each model's license.
Never commit API credentials.

Python `KoharuPipeline.process(pages, workspace, stages=[...])` accepts upstream
`detect`, `recognize`, `inpaint`, `translate`. The bridge preserves the full `.khr`
project during processing and renders sequential PNGs after completion. This
provides a base for additional workflows, **not yet Discord commands or API
endpoints for OCR/translation/export formats**. Each call creates a new project;
resuming/editing projects across requests is not yet implemented. Use detect
before recognition/inpainting and recognition before translation for new pages.

Each native job receives a local JSON manifest, not shell commands, and writes
its log and project under the request workspace. Manifests are removed after
execution. The parent enforces a timeout, checks exit status, page count and PNG
integrity. Page-local native failures also fail the entire job.

## Smoke test before deployment

```sh
python -m unittest discover -s tests -p 'test_koharu_pipeline.py' -v
python - <<'PY'
from app.services.koharu_pipeline import KoharuPipeline
from pathlib import Path
Path('temp_chapters/smoke').mkdir(parents=True, exist_ok=True)
print(KoharuPipeline('bin/koharu-clean-bot').process(
    ['sample.png'], 'temp_chapters/smoke'))
PY
```

Supply your own `sample.png`. Compare outputs to originals; test a multi-page
chapter and an intentional model failure before enabling the bot. Inspect native
logs only on the server, since provider errors could contain sensitive data.
Legacy implementation files/dependencies remain for now, but the worker neither
imports them nor preloads their models. API device/readiness reporting may still
reflect the Python runtime, not Koharu's selected inference device.

## GitHub Actions

`Koharu integration` runs the Python adapter tests and a separate native build on
Ubuntu 24.04 for branch pushes/PRs. The native job also rejects an empty manifest
without loading models and uploads the compiled adapter if successful. These are
build/contract checks, not model-quality or GPU inference tests. A real image
smoke test is still required on the inference host. Build timeout is 90 minutes;
missing upstream assets/toolchains will be visible as failures, not ignored.
