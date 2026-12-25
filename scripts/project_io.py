"""Local JSON contracts and publication of newly created outputs only."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import uuid


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("重复 JSON 键")
    return result


def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)


def write(path, data):
    stage = path.with_name("." + uuid.uuid4().hex + ".tmp")
    # Exclusive creation must succeed before taking ownership for cleanup.
    out = stage.open("x", encoding="utf-8")
    try:
        with out:
            json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        stage.replace(path)
    except BaseException:
        stage.unlink(missing_ok=True)
        raise


@contextmanager
def publish_directory(target):
    """Stage on the same volume. Never clean a destination supplied by a caller."""
    target = Path(target).absolute()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent, prefix=".cine-stage-") as temp:
        stage = Path(temp) / "output"
        yield stage
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        stage.rename(target)
