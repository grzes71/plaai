import pytest

from app.core.security import LoginRateLimiter, SessionSigner, hash_password, verify_password


def test_password_hash_is_argon2_and_verifies() -> None:
    hashed = hash_password("s3cret-password")
    assert hashed.startswith("$argon2")
    assert verify_password(hashed, "s3cret-password")
    assert not verify_password(hashed, "wrong")
    assert not verify_password("not-a-hash", "s3cret-password")


def test_session_signer_round_trip_and_tamper() -> None:
    signer = SessionSigner("x" * 32, max_age_seconds=60)
    token = signer.sign("user-1")
    assert signer.unsign(token) == "user-1"
    assert signer.unsign(token + "x") is None
    assert SessionSigner("y" * 32, 60).unsign(token) is None


def test_session_signer_requires_long_secret() -> None:
    with pytest.raises(ValueError):
        SessionSigner("short", 60)


def test_rate_limiter_blocks_after_max_failures() -> None:
    limiter = LoginRateLimiter(max_attempts=2, window_seconds=60)
    assert not limiter.is_blocked("1.2.3.4")
    limiter.record_failure("1.2.3.4")
    limiter.record_failure("1.2.3.4")
    assert limiter.is_blocked("1.2.3.4")
    assert not limiter.is_blocked("5.6.7.8")
    limiter.reset("1.2.3.4")
    assert not limiter.is_blocked("1.2.3.4")
