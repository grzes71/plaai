from datetime import timedelta

from app.jobs.queue import RETRY_MAX_DELAY, retry_delay


def test_retry_delay_grows_and_is_bounded() -> None:
    assert retry_delay(1) == timedelta(seconds=10)
    assert retry_delay(2) == timedelta(seconds=20)
    assert retry_delay(3) == timedelta(seconds=40)
    assert retry_delay(50) == RETRY_MAX_DELAY
