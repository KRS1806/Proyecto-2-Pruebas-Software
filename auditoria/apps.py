from django.apps import AppConfig


class AuditoriaConfig(AppConfig):
    name = 'auditoria'

    def ready(self):
        from auditoria import senales  # noqa: F401
