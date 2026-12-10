"""Utilidades de registro para la aplicación LookBy.

Proporciona funciones auxiliares para logged eventos de usuario,
acciones del sistema y seguimiento de operaciones críticas.

Ejemplo de uso en vistas:
    >>> from lookby_proyecto.utils.logging import log_user_action
    >>> log_user_action(request, 'login_success', {'method': 'form'})
"""

import logging
from django.utils import timezone
from django.http import HttpRequest

logger = logging.getLogger('lookby')


def log_user_action(request: HttpRequest, action: str, extra_data: dict = None) -> None:
    """
    Registra una acción del usuario en el log de la aplicación.

    Args:
        request: Objeto HttpRequest de Django.
        action: Nombre de la acción ejecutada (ej. 'login_success', 'pedido_creado').
        extra_data: Diccionario opcional con datos adicionales para el log.
    """
    timestamp = timezone.now().isoformat()
    user_info = ''
    if request.user.is_authenticated:
        user_info = f'usuario={request.user.correo} (id:{request.user.pk})'

    data_str = ''
    if extra_data:
        # Solo incluimos campos seguros, sin passwords ni datos sensibles
        safe_data = {k: v for k, v in extra_data.items() if not any(
            s in str(k).lower() for s in ['password', 'token', 'secret', 'key']
        )}
        data_str = f' | datos={safe_data}'

    log_message = f'ACCION: {action} | {user_info}{data_str}'
    logger.info(log_message)


def log_error_exception(exception: Exception, context: str = '', request: HttpRequest = None) -> None:
    """
    Registra una excepción con contexto adicional.

    Args:
        exception: La excepción capturada.
        context: Descripción contextual (ej. 'vista_pedido_crear', 'api_mapa').
        request: Objeto HttpRequest opcional para incluir información de la petición.
    """
    user_info = ''
    path_info = ''
    if request:
        user_info = f'usuario={getattr(request.user, "correo", "anonimo")}'
        path_info = f'|path={request.path}'

    log_message = f'ERROR [{context}]: {str(exception)[:500]} | {user_info} {path_info}'
    logger.error(log_message)


def log_operacion_sistema(accion: str, detalles: str = None, nivel: str = 'INFO') -> None:
    """
    Registra operaciones del sistema/admin.

    Args:
        accion: Nombre de la operación administrativa.
        detalles: Descripción opcional adicional.
        nivel: Nivel de logging ('INFO', 'WARNING', 'ERROR').
    """
    parts = [f'SISTEMA: {accion}']
    if detalles:
        parts.append(f'detalles: {detalles}')
    message = ' | '.join(parts)
    getattr(logger, nivel.lower(), logger.info)(message)


# Conveniencia para decoradores y vistas
class LoggedViewMixin:
    """
    Mixin para vistas basadas en clases que registra automáticamente
    el acceso a la vista y cualquier excepción ocurrida.
    """

    def dispatch(self, request, *args, **kwargs):
        # Log de acceso a la vista
        log_user_action(request, f'vista_{self.__class__.__name__.lower()}',
                       {'path': request.path, 'method': request.method})
        try:
            response = super().dispatch(request, *args, **kwargs)
            # Log de éxito (opcional, solo en debug)
            return response
        except Exception as e:
            log_error_exception(e, self.__class__.__name__.lower(), request)
            raise
