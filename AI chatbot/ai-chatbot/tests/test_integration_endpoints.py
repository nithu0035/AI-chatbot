import requests, os
BASE = os.getenv('BACKEND_URL','http://localhost:8000')
def test_register_login_chat():
    u = 'ci_user'
    pw = 'ci_pass'
    try:
        requests.post(BASE + '/register', json={'username':u,'password':pw})
    except:
        pass
    r = requests.post(BASE + '/login', json={'username':u,'password':pw})
    assert r.status_code == 200
    token = r.json().get('token')
    assert token
    r2 = requests.post(BASE + '/chat', json={'text':'Hello world','personality':'friendly'}, headers={'Authorization':'Bearer '+token})
    assert r2.status_code == 200
