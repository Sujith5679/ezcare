"""Stage an ignored dataset beside its final destination."""
from contextlib import contextmanager
from os import name as platform_name
from shutil import rmtree
from uuid import uuid4


@contextmanager
def staging_directory(destination):
    parent = destination.parent.resolve(strict=True)
    stage = parent / (".dataset-stage-" + uuid4().hex)
    # On Windows a Python 3.13 TemporaryDirectory has an owner-only ACL.
    # Publishing a directory by rename must retain the dataset parent's ACL.
    stage.mkdir(mode=0o777 if platform_name == "nt" else 0o700)
    try:
        yield stage
    finally:
        if stage.exists():
            if stage.resolve(strict=True) != stage or stage.parent != parent:
                raise ValueError("Unexpected dataset staging path.")
            rmtree(stage)
