from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from inventario.models import InventarioLocal
from locales.models import Local
from usuarios.validators import (
    CANTIDAD_MAX,
    normalizar_espacios,
    validadores_direccion,
)

from .models import DetallePedido, Pedido


@transaction.atomic
def crear_pedido(cliente, local, direccion_entrega='', items=None):
    """
    Confirma un pedido: valida stock del local, descuenta existencias y
    calcula el total en el servidor (nunca se confía en el total del navegador).

    `items` es una lista de dicts: {'inventario_id': int, 'cantidad': int}.
    """
    items = items or []
    if not items:
        raise ValidationError('El pedido debe tener al menos un producto.')

    # El formulario valida lo mismo, pero el servicio también se usa desde el
    # admin y el comando demo: ningún llamador puede saltarse estas reglas.
    direccion_entrega = normalizar_espacios(direccion_entrega)
    if not direccion_entrega:
        raise ValidationError('La dirección de entrega es obligatoria.')
    for validador in validadores_direccion():
        validador(direccion_entrega)

    # Se releva y bloquea la fila para que un local desactivado en concurrencia
    # no acepte pedidos nuevos.
    local = Local.objects.select_for_update().get(pk=local.pk)
    if not local.activo:
        raise ValidationError('El local seleccionado no está activo.')

    pedido = Pedido.objects.create(
        cliente=cliente,
        local=local,
        direccion_entrega=direccion_entrega,
        estado='PENDIENTE',
    )

    total = Decimal('0.00')
    for item in items:
        try:
            cantidad = int(item['cantidad'])
        except (KeyError, TypeError, ValueError):
            raise ValidationError('La cantidad debe ser un número entero.') from None
        if cantidad <= 0:
            raise ValidationError('La cantidad debe ser mayor que cero.')
        if cantidad > CANTIDAD_MAX:
            raise ValidationError(
                f'La cantidad no puede superar los {CANTIDAD_MAX} unidades.'
            )

        # Guarda defensiva: un inventario de otro local antes terminaba en un
        # 500 (InventarioLocal.DoesNotExist) si el formulario era manipulado.
        try:
            inventario = (
                InventarioLocal.objects.select_for_update()
                .select_related('producto')
                .get(
                    pk=item['inventario_id'],
                    local=local,
                )
            )
        except (InventarioLocal.DoesNotExist, ValueError, TypeError):
            raise ValidationError(
                'El producto seleccionado no pertenece al local indicado.'
            ) from None
        if not inventario.producto.activo:
            raise ValidationError(
                f'El producto {inventario.producto.nombre} no está activo.'
            )
        if inventario.stock_actual < cantidad:
            raise ValidationError(
                f'Stock insuficiente para {inventario.producto.nombre}.'
            )

        precio = inventario.precio_venta
        DetallePedido.objects.create(
            pedido=pedido,
            inventario=inventario,
            cantidad=cantidad,
            precio_unitario=precio,
        )
        inventario.stock_actual -= cantidad
        inventario.save(update_fields=['stock_actual'])
        total += precio * cantidad

    pedido.total = total
    pedido.estado = 'CONFIRMADO'
    pedido.save(update_fields=['total', 'estado'])
    return pedido


@transaction.atomic
def cancelar_pedido(pedido):
    """
    Cancela el pedido una sola vez y repone el inventario de forma atómica.

    Se vuelve a consultar y bloquear el pedido dentro de la transacción: no se
    confía en el estado de una instancia recibida antes del bloqueo, porque
    podría estar desactualizada si otra petición ya lo canceló.
    """
    pedido_bloqueado = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido_bloqueado.estado not in ('PENDIENTE', 'CONFIRMADO'):
        raise ValidationError('Este pedido ya no se puede cancelar.')

    # Agrupa líneas repetidas y bloquea inventarios en orden determinista para
    # reducir el riesgo de deadlocks cuando se cancelan pedidos simultáneos.
    cantidades = {}
    for detalle in pedido_bloqueado.detalles.all().order_by('inventario_id', 'pk'):
        cantidades[detalle.inventario_id] = (
            cantidades.get(detalle.inventario_id, 0) + detalle.cantidad
        )

    inventarios = {}
    for inventario_id in sorted(cantidades):
        inventarios[inventario_id] = (
            InventarioLocal.objects.select_for_update().get(pk=inventario_id)
        )

    for inventario_id, cantidad in cantidades.items():
        inventario = inventarios[inventario_id]
        inventario.stock_actual += cantidad
        inventario.save(update_fields=['stock_actual'])

    pedido_bloqueado.estado = 'CANCELADO'
    pedido_bloqueado.save(update_fields=['estado'])
    pedido.estado = 'CANCELADO'
    return pedido_bloqueado
