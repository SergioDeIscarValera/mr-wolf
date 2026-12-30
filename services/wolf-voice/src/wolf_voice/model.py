"""The speech models on this machine: fetched once, and only as the very files named here."""

import hashlib
import os
import signal
import sys
import tempfile
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

CHUNK = 1 << 20
SILENCE = 60
PIECES = "tokens.txt"


class ModelError(Exception):
    pass


@dataclass(frozen=True)
class Model:
    name: str
    source: str
    # Each file by its SHA-256.
    files: Mapping[str, str]
    megabytes: int = 0

    def folder(self) -> Path:
        """Shared by every deployment of the user."""
        cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
        return Path(cache) / "mr-wolf" / "voice" / self.name

    def installed(self) -> bool:
        return all((self.folder() / name).is_file() for name in self.files)

    def fetch(self, told: Callable[[int], None] = lambda _: None) -> None:
        """`told` hears how many bytes of it are here, each time there are more."""
        self.folder().mkdir(parents=True, exist_ok=True)
        here = 0
        for name, digest in self.files.items():
            file = self.folder() / name
            if not file.is_file():
                _fetch(f"{self.source}/{name}", file, digest, here, told)
            here += file.stat().st_size
            told(here)


HEARING = Model(
    "parakeet-ultra-int8",
    "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8"
    "/resolve/4b0343cafa24552cee726dedd0c36d7aaf97d87d",
    {
        "encoder.int8.onnx": "11c856ea0e80397aeff33bdb14ff80e7adf67d331da1797626a9c57b16aa1250",
        "decoder.int8.onnx": "1fab98fe6c12aded87d2da66272cc9e148d0a0044ce3850a12fe56302ec4a922",
        "joiner.int8.onnx": "8a71aaccfdba3d451775507a889afd2257d2e754463fd81095a8c8f290f924c2",
        PIECES: "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
        "bpe.vocab": "41d5e71b3591642eff088151efd7acd4e750124cc0054c8ba9fa3245187a4804",
    },
    megabytes=640,
)
SPEAKING = Model(
    "supertonic-3-int8",
    "https://huggingface.co/csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
    "/resolve/cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4",
    {
        "duration_predictor.int8.onnx": (
            "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"
        ),
        "text_encoder.int8.onnx": (
            "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"
        ),
        "vector_estimator.int8.onnx": (
            "20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd"
        ),
        "vocoder.int8.onnx": "e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152",
        "tts.json": "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09",
        "unicode_indexer.bin": "8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30",
        "voice.bin": "67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8",
    },
    megabytes=140,
)
# Tells a voice from any other sound: Silero VAD, under the MIT licence.
NOTICING = Model(
    "silero-vad-5",
    "https://huggingface.co/csukuangfj/vad/resolve/fba88cd2e921609e7675c3aaf51e0b9b295da4bc",
    {"silero_vad_v5.onnx": "6b99cbfd39246b6706f98ec13c7c50c6b299181f2474fa05cbc8046acc274396"},
    megabytes=2,
)


def _fetch(url: str, to: Path, digest: str, before: int, told: Callable[[int], None]) -> None:
    """The file takes its name once it is whole and proven: one cut short is never read."""
    found = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=to.parent, delete_on_close=False) as part:
        try:
            with urllib.request.urlopen(url, timeout=SILENCE) as response:  # noqa: S310
                while chunk := response.read(CHUNK):
                    found.update(chunk)
                    part.write(chunk)
                    told(before + part.tell())
        except OSError as error:
            raise ModelError(f"{url} cannot be fetched: {error}") from error
        part.close()
        if found.hexdigest() != digest:
            raise ModelError(f"{url} is not the file it should be")
        Path(part.name).rename(to)


def main() -> None:
    """Fetches the model named, and prints how many bytes of it are here as they come."""
    # Ended halfway, it takes along the file it was writing.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    [model] = [one for one in (HEARING, SPEAKING, NOTICING) if one.name == sys.argv[1]]
    try:
        model.fetch(lambda here: print(here, flush=True))
    except (ModelError, OSError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
