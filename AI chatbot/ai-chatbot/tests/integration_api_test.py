import requests, time, os
BASE = os.getenv('BACKEND_URL','http://localhost:8000')
def test_register_and_login():
    u = 'testuser'
    pw = 'testpass'
    requests.post(BASE + '/register', json={'username':u,'password':pw})
    r = requests.post(BASE + '/login', json={'username':u,'password':pw})
    assert r.status_code == 200
    token = r.json().get('token')
    assert token
    # chat
    r2 = requests.post(BASE + '/chat', json={'text':'Hello','personality':'friendly'}, headers={'Authorization':'Bearer '+token})
    assert r2.status_code == 200
