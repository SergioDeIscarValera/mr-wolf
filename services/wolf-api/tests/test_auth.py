from wolf_api.auth import PASS_LIFETIME, Attempts, hash_password, issue, valid, verify_password


def test_a_password_checks_against_its_hash_and_nothing_else() -> None:
    stored = hash_password("lots of cream")
    assert verify_password("lots of cream", stored)
    assert not verify_password("lots of sugar", stored)
    assert stored != hash_password("lots of cream")
    for broken in ("", "plain", "scrypt:zz:zz", "md5:00:00"):
        assert not verify_password("lots of cream", broken)
    # An environment file must be able to hold it as it is.
    assert not set(stored) & set("$\"' #\\")


def test_a_pass_is_good_for_a_moment_and_only_under_its_secret() -> None:
    token = issue("secret", now=1000)
    assert valid(token, "secret", now=1000 + PASS_LIFETIME - 1)
    assert not valid(token, "secret", now=1000 + PASS_LIFETIME)
    assert not valid(token, "another", now=1000)
    # The cookie of before there were people was signed the same way, for a month.
    assert not valid(issue("secret", now=1000 + 3600), "secret", now=1000)
    later, signature = str(1000 + PASS_LIFETIME - 1), token.split(".")[1]
    for forged in (None, "", "soon", f"{later}.{signature}", f"{later}."):
        assert not valid(forged, "secret", now=1000)


def test_five_wrong_passwords_close_the_login_for_a_minute() -> None:
    attempts = Attempts()
    for second in range(4):
        attempts.failed(now=second)
    assert not attempts.locked(now=4)
    attempts.failed(now=4)
    assert attempts.locked(now=59)
    assert not attempts.locked(now=60.5)
