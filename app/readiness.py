"""One-shot internal dependency probe. The public /health stays process-only."""
import sys

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from . import auth
from .database import Base, engine
from .identity_errors import IdentityProviderUnavailable


def check_dependencies(db_engine):
    try:
        with db_engine.connect() as conn:
            # Check table and column access without fetching any HR data.
            for table in Base.metadata.sorted_tables:
                conn.execute(select(table).limit(0)).close()
    except SQLAlchemyError:
        print("HR database unavailable or schema incomplete", file=sys.stderr)
        return False

    try:
        with auth._http_client() as client:
            auth._provider_keys(client, force=True)
    except (IdentityProviderUnavailable, OSError, ValueError, httpx.HTTPError, httpx.InvalidURL):
        print("Identity provider unavailable", file=sys.stderr)
        return False
    return True


if __name__ == "__main__":
    sys.exit(0 if check_dependencies(engine) else 1)
