import os
import tempfile

_db_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_db_dir, 'test.db')}"
os.environ.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-bytes")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")

import pytest  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from models import base, db  # noqa: E402


@pytest.fixture(autouse=True)
def banco_limpo():
    base.metadata.drop_all(db)
    base.metadata.create_all(db)
    yield


@pytest.fixture
def session():
    s = sessionmaker(bind=db)()
    try:
        yield s
    finally:
        s.close()
