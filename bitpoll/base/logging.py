import logging


class RequestErrorIdFilter(logging.Filter):
    """Add the per-request error id (if any) to every log record.

    The id is attached to the request in ``bitpoll.base.signals``. Django adds
    the request as ``record.request`` for ``django.request`` error records; our
    own log calls pass it via ``extra={"request": request}``.
    """

    def filter(self, record):
        if not hasattr(record, "error_id"):
            request = getattr(record, "request", None)
            record.error_id = getattr(request, "bitpoll_error_id", None) or "-"
        return True
