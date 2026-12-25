"""The speech model on this machine: fetched once, and only as the very files named here."""

import hashlib
import os
import sys
import tempfile
import urllib.request
from collections.abc import Mapping
from pathlib import Path

NAME = "parakeet-ultra-int8"
SOURCE = (
    "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8"
    "/resolve/4b0343cafa24552cee726dedd0c36d7aaf97d87d"
)
ENCODER, DECODER, JOINER = "encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx"
PIECES, SPELLING = "tokens.txt", "bpe.vocab"
# Each file by its SHA-256.
FILES = {
    ENCODER: "11c856ea0e80397aeff33bdb14ff80e7adf67d331da1797626a9c57b16aa1250",
    DECODER: "1fab98fe6c12aded87d2da66272cc9e148d0a0044ce3850a12fe56302ec4a922",
    JOINER: "8a71aaccfdba3d451775507a889afd2257d2e754463fd81095a8c8f290f924c2",
    PIECES: "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
    SPELLING: "41d5e71b3591642eff088151efd7acd4e750124cc0054c8ba9fa3245187a4804",
}
CHUNK = 1 << 20
SILENCE = 60


class ModelError(Exception):
    pass


def folder(env: Mapping[str, str] = os.environ) -> Path:
    """Shared by every deployment of the user."""
    cache = env.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(cache) / "mr-wolf" / "voice" / NAME


def installed(where: Path, files: Mapping[str, str] = FILES) -> bool:
    return all((where / name).is_file() for name in files)


def fetch(where: Path, source: str = SOURCE, files: Mapping[str, str] = FILES) -> None:
    where.mkdir(parents=True, exist_ok=True)
    for name, digest in files.items():
        if not (where / name).is_file():
            _fetch(f"{source}/{name}", where / name, digest)


def _fetch(url: str, to: Path, digest: str) -> None:
    """The file takes its name once it is whole and proven: one cut short is never read."""
    found = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=to.parent, delete_on_close=False) as part:
        try:
            with urllib.request.urlopen(url, timeout=SILENCE) as response:  # noqa: S310
                while chunk := response.read(CHUNK):
                    found.update(chunk)
                    part.write(chunk)
        except OSError as error:
            raise ModelError(f"{url} cannot be fetched: {error}") from error
        part.close()
        if found.hexdigest() != digest:
            raise ModelError(f"{url} is not the file it should be")
        Path(part.name).rename(to)


def main() -> None:
    where = folder()
    if installed(where):
        return
    print(f"Fetching the speech model into {where}: 640 MB, once.", flush=True)
    try:
        fetch(where)
    except (ModelError, OSError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
