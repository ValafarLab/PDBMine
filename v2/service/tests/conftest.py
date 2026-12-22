import os

import pytest

from pdbmine_service.index import Index, build
from pdbmine_service.search import Searcher

RELEASE = os.environ.get("PDBMINE_TEST_RELEASE", os.path.join(os.path.dirname(__file__), "data", "release"))


@pytest.fixture(scope="session")
def release():
    return RELEASE


@pytest.fixture(scope="session")
def index_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("index")
    build(RELEASE, str(d))
    return str(d)


@pytest.fixture(scope="session")
def ix(index_dir):
    return Index(os.path.join(index_dir, "current"))


@pytest.fixture(scope="session")
def s(ix):
    return Searcher(ix)
