"""Isolated SEC-R1 tests; no use of the laptop's existing SQLite database."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.auth import hash_password, verify_password
from app.database import Base, get_db
from app.main import app
from app.models import Account, Employee

@pytest.fixture
def secured_client():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Account(email='admin@example.test', password_hash=hash_password('a-secret-passphrase!'), role='ADMIN'))
        db.commit()
    def db_override():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = db_override
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def login(client):
    res = client.post('/auth/login', json={'email':'admin@example.test','password':'a-secret-passphrase!'})
    assert res.status_code == 200
    return res.json()['csrf_token']


def test_password_hashing():
    digest=hash_password('a-secret-passphrase!')
    assert 'a-secret-passphrase!' not in digest
    assert verify_password('a-secret-passphrase!',digest)
    assert not verify_password('wrong',digest)
    with pytest.raises(ValueError):
        hash_password('short')


def test_anonymous_blocked(secured_client):
    c=secured_client
    assert c.get('/employees').status_code==401
    assert c.post('/employees',json={'first_name':'A','last_name':'B','email':'a@b.test'}).status_code==401
    assert c.get('/attachments/raw?filename=../marker').status_code==401
    assert c.get('/portal').status_code==200
    assert c.get('/health').status_code==200


def test_login_and_csrf(secured_client):
    c=secured_client
    assert c.post('/auth/login', json={'email':'admin@example.test','password':'bad'}).status_code==401
    token=login(c)
    assert c.get('/auth/me').json()['role']=='ADMIN'
    cookies=c.cookies.get('hr_session')
    assert cookies
    assert 'httponly' in c.post('/auth/login',json={'email':'admin@example.test','password':'a-secret-passphrase!'}).headers['set-cookie'].lower()
    token = c.get('/auth/me').json()['csrf_token']
    sample={'first_name':'Test','last_name':'User','email':'user@example.test'}
    assert c.post('/employees', json=sample).status_code==403
    assert c.post('/employees',json=sample,headers={'X-CSRF-Token':'invalid'}).status_code==403
    assert c.post('/employees',json=sample,headers={'X-CSRF-Token':token,'Origin':'https://attacker.test'}).status_code==403
    assert c.post('/employees',json=sample,headers={'X-CSRF-Token':token}).status_code==201
    assert len(c.get('/employees').json())==1
    assert c.post('/auth/logout',headers={'X-CSRF-Token':token}).status_code==204
    assert c.get('/employees').status_code==401


def test_sessions_are_server_side(secured_client):
    c=secured_client
    token=login(c)
    assert c.get('/auth/me').json()['csrf_token']==token
    c.cookies.set('hr_session','fake-token')
    assert c.get('/auth/me').status_code==401
