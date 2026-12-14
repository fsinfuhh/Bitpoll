import uuid

from django.core.signals import got_request_exception


def attach_error_id(sender, request, **kwargs):
    """Attach a short reference to the request before the error is logged.

    Django emits ``got_request_exception`` for every exception that ends up as
    a 500 response. The id is added to the log record by
    ``bitpoll.base.logging.RequestErrorIdFilter`` and shown on the 500 page, so
    users can tell administrators which log entry belongs to their problem.
    """
    if not getattr(request, "bitpoll_error_id", None):
        request.bitpoll_error_id = uuid.uuid4().hex[:12]


got_request_exception.connect(
    attach_error_id,
    dispatch_uid="bitpoll.attach_error_id",
)
