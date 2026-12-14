import logging

from django.core.signals import got_request_exception
from django.test import RequestFactory

from bitpoll.base.logging import RequestErrorIdFilter
from bitpoll.urls import handler500


def _make_record():
    return logging.LogRecord(
        "django.request", logging.ERROR, __file__, 1, "boom", (), None
    )


def test_request_exception_gets_error_id():
    request = RequestFactory().get("/broken")

    got_request_exception.send(sender=None, request=request)
    error_id = request.bitpoll_error_id

    assert error_id
    # The id must stay stable for the whole request.
    got_request_exception.send(sender=None, request=request)
    assert request.bitpoll_error_id == error_id


def test_log_filter_adds_error_id_from_request():
    request = RequestFactory().get("/broken")
    request.bitpoll_error_id = "abc123"
    record = _make_record()
    record.request = request

    RequestErrorIdFilter().filter(record)

    assert record.error_id == "abc123"


def test_log_filter_handles_records_without_request():
    record = _make_record()

    RequestErrorIdFilter().filter(record)

    assert record.error_id == "-"


def test_500_page_shows_error_id():
    request = RequestFactory().get("/broken")
    request.bitpoll_error_id = "abc123"

    response = handler500(request)

    assert response.status_code == 500
    assert b"abc123" in response.content
