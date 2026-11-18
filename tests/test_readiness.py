from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from app.main import ready


def test_readiness_healthy_both_databases(setup):
    client, _ = setup
    response = client.get('/ready')
    assert response.status_code == 200
    assert response.json() == {'status':'ready'}


def test_readiness_fails_closed_without_schema():
    class Broken:
        def execute(self, _query):
            raise OperationalError('SELECT 1', None, RuntimeError('database disconnected'))

    try:
        ready(Broken(), Broken())
    except HTTPException as exc:
        assert exc.status_code == 503
        assert exc.detail == 'Service not ready'
    else:
        raise AssertionError('Missing database should yield HTTP 503')


def test_liveness_does_not_depend_on_db(setup):
    client, _ = setup
    assert client.get('/health').status_code == 200
