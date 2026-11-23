def leave(client,employee_id,kind='VACATION',start='2027-06-01',end='2027-06-03'):
    return client.post('/leaves',json={'employee_id':employee_id,'leave_type':kind,'start_date':start,'end_date':end})

def test_anonymous_cannot_access(setup):
    c,ids=setup
    assert c.get('/employees').status_code==401
    assert c.get('/leaves').status_code==401
    assert c.get('/attachments/1').status_code==401

def test_employee_sees_only_self(setup,login):
    c,ids=setup
    login(c,'alice@example.test')
    assert [x['email'] for x in c.get('/employees').json()]==['alice@example.test']
    ok=leave(c,ids['alice@example.test']);assert ok.status_code==201
    bad=leave(c,ids['bob@example.test'],start='2027-07-01',end='2027-07-02')
    assert bad.status_code in (403,404)
    assert len(c.get('/leaves').json())==1
    assert c.get('/leaves?employee_id='+str(ids['bob@example.test'])).status_code==404

def test_manager_visibility_and_approval(setup,login):
    c,ids=setup
    login(c,'alice@example.test');r=leave(c,ids['alice@example.test']);lid=r.json()['id']
    login(c,'marta@example.test')
    visible={x['email'] for x in c.get('/employees').json()}
    assert visible=={'marta@example.test','alice@example.test','bob@example.test'}
    assert c.patch(f'/leaves/{lid}/status',json={'status':'APPROVED'}).status_code==200
    assert c.patch(f'/leaves/{lid}/status',json={'status':'REJECTED'}).status_code==409
    login(c,'alice@example.test')
    assert c.patch(f'/leaves/{lid}/status',json={'status':'REJECTED'}).status_code==403

def test_manager_cannot_approve_other_team(setup,login):
    c,ids=setup;login(c,'celia@example.test');r=leave(c,ids['celia@example.test']);lid=r.json()['id']
    login(c,'marta@example.test')
    assert c.get(f'/leaves/{lid}').status_code==404
    assert c.patch(f'/leaves/{lid}/status',json={'status':'APPROVED'}).status_code==404

def test_pdf_only_sick_and_file_validation(setup,login,pdf):
    c,ids=setup;login(c,'alice@example.test')
    r=leave(c,ids['alice@example.test']);lid=r.json()['id']
    assert c.post(f'/leaves/{lid}/attachments',files={'file':('x.pdf',pdf,'application/pdf')}).status_code==400
    s=leave(c,ids['alice@example.test'],'SICK',start='2027-07-01',end='2027-07-02');sid=s.json()['id']
    assert c.post(f'/leaves/{sid}/attachments',files={'file':('fake.pdf',b'not a pdf','application/pdf')}).status_code==400
    assert c.post(f'/leaves/{sid}/attachments',files={'file':('big.pdf',b'%PDF-'+b'0'* (5*1024*1024),'application/pdf')}).status_code==413
    good=c.post(f'/leaves/{sid}/attachments',files={'file':('scan.pdf',pdf,'application/pdf')});assert good.status_code==201,good.text
    aid=good.json()['id']
    assert c.get(f'/attachments/{aid}').status_code==200
    login(c,'bob@example.test')
    assert c.get(f'/attachments/{aid}').status_code==404
    assert c.get(f'/leaves/{sid}/attachments').status_code==404

def test_path_traversal_tombstone(setup,login):
    c,_=setup;login(c,'admin@example.test')
    assert c.get('/attachments/raw?filename=../../etc/passwd').status_code==404

def test_logout_is_handled_by_identity_provider(setup,login):
    c,_=setup;login(c,'alice@example.test')
    assert c.post('/auth/logout').status_code==404
    c.headers.pop('Authorization')
    assert c.get('/auth/me').status_code==401

def test_legacy_cookie_and_query_token_do_not_authorize(setup):
    c,_=setup
    c.cookies.set('hr_session','legacy-session')
    assert c.get('/employees').status_code==401
    assert c.get('/employees?token=uid:alice@example.test').status_code==401

def test_local_password_login_is_disabled(setup):
    c,_=setup
    assert c.post('/auth/login',json={'email':'alice@example.test','password':'anything'}).status_code==410

def test_overlap_and_valid_dates(setup,login):
    c,ids=setup;login(c,'alice@example.test')
    assert leave(c,ids['alice@example.test']).status_code==201
    assert leave(c,ids['alice@example.test'],start='2027-06-03',end='2027-06-05').status_code==409
    assert leave(c,ids['alice@example.test'],start='2027-06-09',end='2027-06-01').status_code==422

def test_admin_create_and_assign(setup,login):
    c,ids=setup;login(c,'alice@example.test')
    assert c.post('/employees',json={'first_name':'A','last_name':'B','email':'new@example.test'}).status_code==403
    login(c,'admin@example.test')
    assert c.post('/employees',json={'first_name':'A','last_name':'B','email':'new@example.test'}).status_code==201
    assert c.patch('/management/employees/'+str(ids['celia@example.test'])+'/manager',json={'manager_account_id':1}).status_code==200

def test_security_headers(setup,login):
    c,_=setup;login(c,'alice@example.test')
    assert c.get('/auth/me').headers['cache-control']=='private, no-store'
    assert c.get('/employees').headers['cache-control']=='private, no-store'

def test_pdf_reject_active_content(setup,login):
    c,ids=setup;login(c,'alice@example.test')
    s=leave(c,ids['alice@example.test'],'SICK',start='2027-09-01',end='2027-09-02')
    assert c.post(f"/leaves/{s.json()['id']}/attachments",files={'file':('script.pdf',b'%PDF-1.4 /JavaScript %%EOF','application/pdf')}).status_code==400

def test_admin_can_view_all_but_unauthorized_user_cannot_see_personal_data(setup,login):
    c,ids=setup;login(c,'celia@example.test');assert leave(c,ids['celia@example.test']).status_code==201
    login(c,'admin@example.test')
    assert {e['email'] for e in c.get('/employees').json()}==set(ids)
    assert len(c.get('/leaves').json())==1

def test_manager_cannot_create_employee_or_impersonate(setup,login):
    c,ids=setup;login(c,'marta@example.test')
    assert c.post('/employees',json={'first_name':'X','last_name':'Y','email':'new@example.test'}).status_code==403
    assert leave(c,ids['alice@example.test']).status_code==403
    assert leave(c,ids['marta@example.test']).status_code==201

def test_portal_and_static_assets_available(setup):
    c,_=setup
    assert c.get('/portal').status_code==200
    assert c.get('/portal/static/app.js').status_code==200
    assert c.get('/health').json()['phase']=='SEC-R2/R3'

def test_pdf_disposition_and_no_sniff(setup,login,pdf):
    c,ids=setup;login(c,'alice@example.test')
    s=leave(c,ids['alice@example.test'],'SICK',start='2027-10-01',end='2027-10-02')
    r=c.post(f"/leaves/{s.json()['id']}/attachments",files={'file':('test.pdf',pdf,'application/pdf')})
    assert r.status_code==201
    f=c.get(f"/attachments/{r.json()['id']}")
    assert f.status_code==200 and f.headers['x-content-type-options']=='nosniff'
    assert f.headers['cache-control']=='private, no-store'
    assert f.content==pdf

def test_admin_account_inventory_never_exposes_password_hash(setup, login):
    client, ids = setup
    assert client.get('/management/accounts').status_code == 401
    login(client, 'alice@example.test')
    assert client.get('/management/accounts').status_code == 403
    login(client, 'admin@example.test')
    response = client.get('/management/accounts')
    assert response.status_code == 200
    accounts = response.json()
    assert len(accounts) == 5
    assert {entry['role'] for entry in accounts} == {'EMPLOYEE', 'MANAGER', 'ADMIN'}
    assert all('password_hash' not in entry and 'csrf_token' not in entry for entry in accounts)


def test_manager_assignment_and_account_created_in_auth_store(setup, login):
    client, ids = setup
    login(client, 'admin@example.test')
    employee = client.post('/employees', json={
        'first_name': 'Nowa', 'last_name': 'Osoba', 'email': 'new-person@example.test'
    })
    assert employee.status_code == 201
    new_id = employee.json()['id']
    created = client.post('/management/accounts', json={
        'email': 'new-person@example.test', 'password': 'new-password-strong-2026',
        'role': 'EMPLOYEE', 'employee_id': new_id
    })
    assert created.status_code == 201
    accounts = client.get('/management/accounts').json()
    manager = next(a for a in accounts if a['role'] == 'MANAGER')
    assigned = client.patch(f'/management/employees/{new_id}/manager',
                            json={'manager_account_id': manager['id']})
    assert assigned.status_code == 200
    assert assigned.json()['manager_account_id'] == manager['id']
    assert any(a['email'] == 'new-person@example.test' for a in client.get('/management/accounts').json())
    login(client, 'marta@example.test')
    assert any(x['id'] == new_id for x in client.get('/employees').json())


def test_multiple_pdf_and_delete_permissions(setup, login, pdf):
    client, ids = setup
    login(client, 'alice@example.test')
    created = leave(client, ids['alice@example.test'], 'SICK',
                    start='2028-01-04', end='2028-01-06')
    assert created.status_code == 201, created.text
    leave_id = created.json()['id']

    pdf_ids = []
    for name in ('scan-a.pdf', 'scan-b.pdf'):
        result = client.post(f'/leaves/{leave_id}/attachments',
                             files={'file': (name, pdf, 'application/pdf')})
        assert result.status_code == 201, result.text
        pdf_ids.append(result.json()['id'])
    listed = client.get(f'/leaves/{leave_id}/attachments')
    assert listed.status_code == 200 and len(listed.json()) == 2
    assert {r['id'] for r in listed.json()} == set(pdf_ids)

    login(client, 'bob@example.test')
    assert client.delete(f'/attachments/{pdf_ids[0]}').status_code == 404
    assert client.get(f'/attachments/{pdf_ids[0]}').status_code == 404

    login(client, 'marta@example.test')
    # A manager can inspect subordinate attachments, but not remove them.
    assert client.get(f'/attachments/{pdf_ids[0]}').status_code == 200
    assert client.delete(f'/attachments/{pdf_ids[0]}').status_code == 403

    login(client, 'alice@example.test')
    client.headers.pop('X-CSRF-Token')
    assert client.delete(f'/attachments/{pdf_ids[0]}').status_code == 403
    assert client.get(f'/attachments/{pdf_ids[0]}').status_code == 200

    login(client, 'alice@example.test')
    assert client.delete(f'/attachments/{pdf_ids[0]}').status_code == 204
    assert client.get(f'/attachments/{pdf_ids[0]}').status_code == 404
    assert len(client.get(f'/leaves/{leave_id}/attachments').json()) == 1
    assert client.get(f'/attachments/{pdf_ids[1]}').status_code == 200

    login(client, 'marta@example.test')
    assert client.patch(f'/leaves/{leave_id}/status',
                        json={'status': 'APPROVED'}).status_code == 200
    login(client, 'alice@example.test')
    assert client.delete(f'/attachments/{pdf_ids[1]}').status_code == 409
    assert client.get(f'/attachments/{pdf_ids[1]}').status_code == 200


def test_admin_can_remove_pending_pdf_not_final(setup, login, pdf):
    client, ids = setup
    login(client, 'alice@example.test')
    created = leave(client, ids['alice@example.test'], 'SICK',
                    start='2028-03-01', end='2028-03-02')
    leave_id = created.json()['id']
    uploaded = client.post(f'/leaves/{leave_id}/attachments',
                           files={'file': ('attachment.pdf', pdf, 'application/pdf')})
    pdf_id = uploaded.json()['id']
    login(client, 'admin@example.test')
    assert client.delete(f'/attachments/{pdf_id}').status_code == 204
    assert client.get(f'/attachments/{pdf_id}').status_code == 404


def test_missing_pdf_delete_404_and_validation_422(setup, login):
    client, ids = setup
    login(client, 'alice@example.test')
    assert client.delete('/attachments/9999999').status_code == 404
    bad = leave(client, ids['alice@example.test'],
                start='2028-04-12', end='2028-04-11')
    assert bad.status_code == 422
    assert 'end_date must be on or after start_date' in bad.text
