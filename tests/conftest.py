import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from app.database import Base, get_db
from app.main import app
from app.auth import hash_password
from app.models import Account, Employee
from app.routes import attachments

@pytest.fixture
def setup(tmp_path, monkeypatch):
    engine=create_engine('sqlite://', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        manager=Employee(first_name='Marta',last_name='Manager',email='marta@example.test')
        alice=Employee(first_name='Anna',last_name='A',email='alice@example.test')
        bob=Employee(first_name='Bob',last_name='B',email='bob@example.test')
        outsider=Employee(first_name='Celia',last_name='C',email='celia@example.test')
        db.add_all([manager,alice,bob,outsider]);db.flush()
        mgracc=Account(email=manager.email,password_hash=hash_password('password-strong-000'),role='MANAGER',employee_id=manager.id)
        db.add(mgracc);db.flush()
        alice.manager_account_id=mgracc.id
        bob.manager_account_id=mgracc.id
        for e,role in [(alice,'EMPLOYEE'),(bob,'EMPLOYEE'),(outsider,'EMPLOYEE')]:
            db.add(Account(email=e.email,password_hash=hash_password('password-strong-000'),role=role,employee_id=e.id))
        db.add(Account(email='admin@example.test',password_hash=hash_password('password-strong-000'),role='ADMIN'))
        db.commit()
        ids={e.email:e.id for e in [manager,alice,bob,outsider]}
    monkeypatch.setattr(attachments,'UPLOAD_DIR',tmp_path/'uploads')
    attachments.UPLOAD_DIR.mkdir()
    def override():
        with Session(engine) as db:yield db
    app.dependency_overrides[get_db]=override
    try:
        with TestClient(app) as client:yield client,ids
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

@pytest.fixture
def login():
    def do(client,email):
        client.cookies.clear();client.headers.pop('X-CSRF-Token',None)
        res=client.post('/auth/login',json={'email':email,'password':'password-strong-000'})
        assert res.status_code==200,res.text
        client.headers['X-CSRF-Token']=res.json()['csrf_token']
        return res.json()
    return do

@pytest.fixture
def pdf():
    return b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n'
