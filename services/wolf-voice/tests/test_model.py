import hashlib
from pathlib import Path

import pytest

from wolf_voice import model


@pytest.fixture
def source(tmp_path: Path) -> Path:
    shelf = tmp_path / "source"
    shelf.mkdir()
    (shelf / "encoder").write_bytes(b"weights")
    return shelf


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def test_a_model_is_installed_once_every_file_of_it_is_there(source: Path, tmp_path: Path) -> None:
    files = {"encoder": digest(b"weights")}
    where = tmp_path / "cache" / "voice"
    assert not model.installed(where, files)
    model.fetch(where, source.as_uri(), files)
    assert model.installed(where, files)
    assert (where / "encoder").read_bytes() == b"weights"


def test_a_file_that_is_not_the_one_named_is_refused_and_leaves_nothing(
    source: Path, tmp_path: Path
) -> None:
    where = tmp_path / "voice"
    with pytest.raises(model.ModelError, match="not the file it should be"):
        model.fetch(where, source.as_uri(), {"encoder": digest(b"others")})
    assert list(where.iterdir()) == []


def test_a_source_out_of_reach_is_an_error_that_names_it(source: Path, tmp_path: Path) -> None:
    with pytest.raises(model.ModelError, match="joiner cannot be fetched"):
        model.fetch(tmp_path / "voice", source.as_uri(), {"joiner": digest(b"")})


def test_what_is_already_there_is_not_fetched_again(source: Path, tmp_path: Path) -> None:
    files = {"encoder": digest(b"weights")}
    model.fetch(tmp_path / "voice", source.as_uri(), files)
    (source / "encoder").unlink()
    model.fetch(tmp_path / "voice", source.as_uri(), files)
