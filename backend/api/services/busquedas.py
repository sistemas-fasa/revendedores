"""Registro de búsquedas del catálogo.

La pantalla de Comprar escribe una búsqueda cada medio segundo mientras el
cliente tipea y también al paginar o cambiar filtros. Acá se decide si el
texto nuevo completa la última búsqueda del usuario, si se conserva la que ya
estaba (cuando está borrando) o si es una búsqueda distinta que va como fila
nueva.
"""

import logging
from datetime import timedelta

from django.utils import timezone

from ..models import Busqueda
from .lista_personalizada import normalizar_texto

logger = logging.getLogger(__name__)

MAX_LARGO = 255
MIN_LARGO = 3
VENTANA = timedelta(minutes=2)


def _texto_a_guardar(texto):
    """Espacios simples, sin extremos y cortado a 255 caracteres."""
    return ' '.join(str(texto or '').split())[:MAX_LARGO]


def decidir(anterior, nueva):
    """Decide qué hacer con la búsqueda anterior frente a la nueva.

    Devuelve ``'completar'`` si la nueva la extiende, ``'conservar'`` si es
    igual o un comienzo de la anterior (está borrando) y ``'crear'`` en el
    resto de los casos, incluso sin búsqueda anterior.
    """
    previa = normalizar_texto(anterior)
    actual = normalizar_texto(nueva)
    if not previa:
        return 'crear'
    if len(actual) > len(previa) and actual.startswith(previa):
        return 'completar'
    if previa.startswith(actual):
        return 'conservar'
    return 'crear'


def registrar_busqueda(user, texto, ahora=None):
    """Registra la búsqueda del usuario; nunca lanza errores."""
    try:
        if user is None or not getattr(user, 'is_authenticated', False):
            return

        guardar = _texto_a_guardar(texto)
        if len(normalizar_texto(guardar)) < MIN_LARGO:
            return

        if ahora is None:
            ahora = timezone.now()
        elif timezone.is_naive(ahora):
            ahora = timezone.make_aware(ahora)

        anterior = (
            Busqueda.objects.filter(user=user)
            .order_by('-timestamp', '-id')
            .first()
        )
        if anterior is not None:
            diferencia = ahora - anterior.timestamp
            if timedelta(0) <= diferencia <= VENTANA:
                accion = decidir(anterior.query, guardar)
                if accion == 'completar':
                    Busqueda.objects.filter(pk=anterior.pk).update(
                        query=guardar, timestamp=ahora)
                    return
                if accion == 'conservar':
                    Busqueda.objects.filter(pk=anterior.pk).update(
                        timestamp=ahora)
                    return

        busqueda = Busqueda.objects.create(user=user, query=guardar)
        # timestamp es auto_now_add: el QuerySet.update lo pisa sin triggers.
        Busqueda.objects.filter(pk=busqueda.pk).update(timestamp=ahora)
    except Exception:
        logger.exception('No se pudo registrar la búsqueda del usuario')
