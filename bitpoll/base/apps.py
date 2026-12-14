from django.apps import AppConfig


class BitpollBaseConfig(AppConfig):
    name = 'bitpoll.base'
    default_auto_field = 'django.db.models.AutoField'

    def ready(self):
        # Connect the got_request_exception receiver that adds the error id
        # which is shown on the 500 page and written to the logs.
        from . import signals  # noqa: F401
