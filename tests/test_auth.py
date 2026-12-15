from rtkcaster.auth import basic_auth_header, basic_auth_ok


def test_basic_auth_round_trip():
    header = basic_auth_header("user", "secret")
    assert basic_auth_ok(header, "user", "secret")
    assert not basic_auth_ok(header, "user", "wrong")
