import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from wolf_voice.model import Model, ModelError


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    shelf = tmp_path / "source"
    shelf.mkdir()
    (shelf / "encoder").write_bytes(b"weights")
    return shelf


def model(source: Path, name: str = "encoder", content: bytes = b"weights") -> Model:
    return Model("small", source.as_uri(), {name: hashlib.sha256(content).hexdigest()})


def test_a_model_is_installed_once_every_file_of_it_is_there(source: Path) -> None:
    small = model(source)
    assert not small.installed()
    small.fetch()
    assert small.installed()
    assert (small.folder() / "encoder").read_bytes() == b"weights"


def test_who_fetches_is_told_how_much_is_here_counting_what_was_already(source: Path) -> None:
    (source / "decoder").write_bytes(b"more")
    both = {
        name: hashlib.sha256((source / name).read_bytes()).hexdigest()
        for name in ("encoder", "decoder")
    }
    model(source).fetch()
    told: list[int] = []
    Model("small", source.as_uri(), both).fetch(told.append)
    assert (told[0], told[-1]) == (len(b"weights"), len(b"weightsmore"))
    assert told == sorted(told)


def test_ended_halfway_it_leaves_no_file_behind(source: Path) -> None:
    os.mkfifo(source / "decoder")
    script = f"""
from wolf_voice import model
model.HEARING = model.Model("small", {source.as_uri()!r}, {{"decoder": ""}})
model.main()"""
    fetching = subprocess.Popen((sys.executable, "-c", script, "small"))  # noqa: S603
    folder = model(source).folder()
    with (source / "decoder").open("wb") as pipe:
        pipe.write(b"half")
        pipe.flush()
        while not folder.is_dir() or not any(folder.iterdir()):
            time.sleep(0.01)
        fetching.terminate()
        assert fetching.wait(10) == 1
    assert list(folder.iterdir()) == []


def test_a_file_that_is_not_the_one_named_is_refused_and_leaves_nothing(source: Path) -> None:
    small = model(source, content=b"others")
    with pytest.raises(ModelError, match="not the file it should be"):
        small.fetch()
    assert list(small.folder().iterdir()) == []


def test_a_source_out_of_reach_is_an_error_that_names_it(source: Path) -> None:
    with pytest.raises(ModelError, match="joiner cannot be fetched"):
        model(source, "joiner").fetch()


def test_what_is_already_there_is_not_fetched_again(source: Path) -> None:
    model(source).fetch()
    (source / "encoder").unlink()
    model(source).fetch()
