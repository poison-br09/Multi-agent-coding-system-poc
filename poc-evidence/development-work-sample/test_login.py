from login import login

def test_login():
    assert login('a@b.com', 'pw') == 200
