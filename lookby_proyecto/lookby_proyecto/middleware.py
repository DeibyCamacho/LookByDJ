
"""Middleware de manejo amable de peticiones demasiado grandes.

Django lanza ``RequestDataTooBig``/``TooManyFieldsSent`` cuando el cuerpo de un
POST supera ``DATA_UPLOAD_MAX_MEMORY_SIZE`` o ``DATA_UPLOAD_MAX_NUMBER_FIELDS``.
Sin este middleware se muestra la página técnica amarilla; con él el usuario ve
la plantilla ``413.html`` con el diseño de LookBy y un botón para volver.

Además, registra eventos importantes en el log de la aplicación.
"""

import logging

from django.conf import settings
from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent
from django.shortcuts import render

logger = logging.getLogger('lookby')


class ManejoPeticionesGrandesMiddleware:
    """Convierte los errores 413 de Django en una respuesta de aplicación."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """Deja pasar la petición y captura solo los excesos de tamaño."""
        try:
            response = self.get_response(request)

            # Log de peticiones exitosas (solo en modo debug)
            if settings.DEBUG:
                logger.info(
                    f'Petición completada: {request.method} '
                    f'{request.path} - {response.status_code}'
                )

            return response

        except (RequestDataTooBig, TooManyFieldsSent) as e:
            logger.warning(
                f'Petición demasiado grande: {request.method} '
                f'{request.path} - {str(e)[:200]}'
            )
            return render(request, '413.html', status=413)
