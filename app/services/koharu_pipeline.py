"""Headless Koharu transport. No PanelCleaner imports or silent legacy fallback."""
import json
import os
import tempfile
import subprocess
from pathlib import Path


class KoharuPipeline:
    def __init__(self, binary: str, timeout: int = 3600, config_path: str = ""):
        self.binary = str(Path(binary).resolve())
        self.timeout = timeout
        self.config_path = config_path

    def available(self) -> bool:
        return Path(self.binary).is_file() and os.access(self.binary, os.X_OK)

    def process(self, image_paths: list, workspace: str, stages=None) -> list[str]:
        stages = ["detect", "inpaint"] if stages is None else stages
        allowed = {"detect", "recognize", "inpaint", "translate"}
        if not stages or not set(stages) <= allowed:
            raise ValueError("Invalid Koharu pipeline stages")
        pages = [Path(path).resolve() for path in image_paths]
        if not pages or not all(path.is_file() for path in pages):
            raise ValueError("Koharu requires existing input images")
        if not self.available():
            raise RuntimeError("Koharu adapter is not installed. Run scripts/build_koharu.sh")
        root = Path(workspace).resolve()
        # New directory per invocation: stale or partial results cannot count as success.
        job_dir = Path(tempfile.mkdtemp(prefix="koharu-", dir=root))
        output = job_dir / "output"
        config = None
        if self.config_path:
            config = json.loads(Path(self.config_path).read_text(encoding="utf-8"))
        manifest = job_dir / "job.json"
        manifest.write_text(json.dumps({
            "pages": [str(p) for p in pages], "project": str(job_dir / "project.khr"),
            "output": str(output), "stages": stages, "config": config,
        }), encoding="utf-8")
        # Provider credentials may be in config; do not make manifests world-readable.
        manifest.chmod(0o600)
        try:
            # Disk-backed logs avoid unbounded RAM usage during native model downloads.
            with (job_dir / "engine.log").open("wb") as log:
                result = subprocess.run([self.binary, str(manifest)], stdout=log,
                                        stderr=subprocess.STDOUT, timeout=self.timeout, check=False)
            if result.returncode:
                raise RuntimeError(f"Koharu failed (exit {result.returncode}); inspect engine.log on server")
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Koharu processing timed out") from exc
        finally:
            manifest.unlink(missing_ok=True)
        outputs = [output / f"{i:03}.png" for i in range(1, len(pages) + 1)]
        from PIL import Image
        for path in outputs:
            if not path.is_file():
                raise RuntimeError("Koharu did not export every page")
            with Image.open(path) as image:
                image.verify()
        return [str(path) for path in outputs]
