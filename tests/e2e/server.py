"""Disposable browser-test server; never use as a deployed application."""
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
if os.environ.get('HR_E2E_DISPOSABLE') != '1' or not Path(os.environ['E2E_TMP']).is_dir() or not Path(os.environ['E2E_TMP']).name.startswith('hr-e2e-'):
    raise SystemExit('Disposable test environment required')
os.environ.pop('HR_DATABASE_PASSWORD_FILE', None)
os.environ['HR_DATABASE_URL'] = 'sqlite:///' + Path(os.environ['E2E_TMP']).joinpath('test.db').as_posix()
os.environ['HR_UPLOAD_DIR'] = str(Path(os.environ['E2E_TMP']) / 'uploads')
issuer = 'http://127.0.0.1:' + os.environ['E2E_PORT'] + '/identity/realms/hr'
os.environ['HR_IDENTITY_ISSUER'] = issuer

from fastapi import Header, HTTPException
from sqlalchemy.orm import Session
from app.database import Base, engine
from app.main import app
from app.models import Account, Employee
from app import auth

Base.metadata.create_all(engine)
with Session(engine) as db:
    employee = Employee(first_name='Anna', last_name='Testowa', email='employee@example.test')
    manager = Employee(first_name='Marta', last_name='Testowa', email='manager@example.test')
    hr_employee = Employee(first_name='Karolina', last_name='Testowa', email='hr@example.test')
    db.add_all([employee, manager, hr_employee]); db.flush()
    mgr = Account(email=manager.email, role='MANAGER', employee_id=manager.id, identity_issuer=issuer, identity_uid='manager')
    db.add(mgr); db.flush()
    employee.manager_account_id = mgr.id
    db.add_all([
        Account(email=employee.email, role='EMPLOYEE', employee_id=employee.id, identity_issuer=issuer, identity_uid='employee'),
        Account(email='hr@example.test', role='HR', employee_id=hr_employee.id, identity_issuer=issuer, identity_uid='hr'),
        Account(email='admin@example.test', role='ADMIN', identity_issuer=issuer, identity_uid='admin'),
    ])
    db.commit()

def fake_identity(authorization: str | None = Header(default=None)):
    if authorization not in ('Bearer employee', 'Bearer manager', 'Bearer admin', 'Bearer hr'):
        raise HTTPException(401, 'Bearer token required')
    return {'sub': authorization.split()[1], 'iss': issuer}

app.dependency_overrides[auth.get_identity_claims] = fake_identity

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=int(os.environ['E2E_PORT']), log_level='warning')