"""Pruebas de las mejoras de configuración, seguridad e integridad de datos."""

import tempfile
from decimal import Decimal
from pathlib import Path

from django.contrib import admin
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from citas.models import Cita
from inventario.models import InventarioLocal
from locales.models import Local
from pedidos.models import DetallePedido, Pedido
from productos.models import Producto
from servicios.models import OfertaServicio, Servicio
from profesionales.models import Profesional
from usuarios.models import Usuario
from usuarios.validators import (
    ValidarCorreoPermitido,
    ValidarDireccion,
    ValidarNombrePersona,
    ValidarSoloLetrasYEspacios,
    ValidarTelefono,
)

from .settings import _cargar_env

CLAVE = 'Clave-Segura-2026'


class LecturaDelEnvTests(TestCase):
    def test_env_con_bom_de_windows_no_pierde_la_primera_variable(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / '.env'
            ruta.write_bytes('﻿PRUEBA_LOOKBY_BOM=ok\n'.encode('utf-8'))
            import os

            os.environ.pop('PRUEBA_LOOKBY_BOM', None)
            _cargar_env(ruta)
            self.assertEqual(os.environ.get('PRUEBA_LOOKBY_BOM'), 'ok')
            os.environ.pop('PRUEBA_LOOKBY_BOM', None)


class ValidadoresTests(TestCase):
    def test_los_validadores_son_hashables_y_estables(self):
        validadores = [
            ValidarNombrePersona('nombre'),
            ValidarSoloLetrasYEspacios(),
            ValidarCorreoPermitido(),
            ValidarTelefono(),
            ValidarDireccion(),
        ]
        self.assertEqual(len({hash(v) for v in validadores}), len(validadores))
        self.assertEqual(hash(ValidarTelefono()), hash(ValidarTelefono()))
        self.assertEqual(
            hash(ValidarNombrePersona('apellido')),
            hash(ValidarNombrePersona('apellido')),
        )


class RecuperacionLimitadaTests(TestCase):
    def setUp(self):
        cache.clear()
        Usuario.objects.create_user(
            'ana@example.com', CLAVE, nombre='Ana', apellido='Pérez',
        )

    def test_supera_el_limite_responde_igual_pero_no_envia_mas_correos(self):
        url = reverse('usuarios:recuperar')
        for _ in range(5):
            self.client.post(url, {'email': 'ana@example.com'})
        self.assertEqual(len(mail.outbox), 5)

        respuesta = self.client.post(url, {'email': 'ana@example.com'})
        self.assertRedirects(respuesta, reverse('usuarios:recuperar_enviado'))
        self.assertEqual(len(mail.outbox), 5)  # el sexto no se envía


class AdminUsuarioTests(TestCase):
    def test_el_formulario_de_alta_del_admin_pide_el_apellido(self):
        campos = [
            campo
            for _, opciones in admin.site._registry[Usuario].add_fieldsets
            for campo in opciones['fields']
        ]
        self.assertIn('apellido', campos)

    def test_createsuperuser_pide_el_apellido(self):
        self.assertIn('apellido', Usuario.REQUIRED_FIELDS)


class RestriccionesDeBaseDeDatosTests(TestCase):
    def setUp(self):
        self.dueno = Usuario.objects.create_user(
            'dueno@example.com', CLAVE, nombre='Dueño', apellido='Local',
        )
        self.local = Local.objects.create(
            nombre='Local Uno', direccion='Calle 1 # 2-3', ciudad='Medellín',
            usuario=self.dueno,
        )
        self.producto = Producto.objects.create(nombre='Shampoo', descripcion='x')
        self.inventario = InventarioLocal.objects.create(
            local=self.local, producto=self.producto,
            precio_venta=Decimal('10.00'), stock_actual=5,
        )
        self.pedido = Pedido.objects.create(
            cliente=self.dueno, local=self.local,
            direccion_entrega='Calle 50 # 43-20',
        )

    def test_la_base_rechaza_un_precio_de_venta_negativo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            InventarioLocal.objects.filter(pk=self.inventario.pk).update(
                precio_venta=Decimal('-1.00')
            )

    def test_la_base_rechaza_una_cantidad_de_cero_en_el_detalle(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetallePedido.objects.create(
                pedido=self.pedido, inventario=self.inventario,
                cantidad=0, precio_unitario=Decimal('10.00'),
            )

    def test_la_base_rechaza_un_total_negativo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pedido.objects.filter(pk=self.pedido.pk).update(total=Decimal('-5.00'))

    def test_el_total_por_defecto_es_decimal(self):
        self.assertEqual(self.pedido.total, Decimal('0.00'))


class HistorialDeCitasProtegidoTests(TestCase):
    def test_no_se_puede_borrar_un_usuario_con_citas(self):
        pro_usuario = Usuario.objects.create_user(
            'pro@example.com', CLAVE, nombre='Carlos', apellido='Pro',
        )
        cliente = Usuario.objects.create_user(
            'cli@example.com', CLAVE, nombre='Ana', apellido='Cliente',
        )
        profesional = Profesional.objects.create(usuario=pro_usuario)
        servicio = Servicio.objects.create(nombre='Corte', descripcion='x')
        oferta = OfertaServicio.objects.create(
            servicio=servicio, profesional=profesional,
            precio=Decimal('30000'), duracion=30,
        )
        inicio = timezone.now() + timezone.timedelta(days=3)
        Cita.objects.create(
            cliente=cliente, oferta=oferta, fecha_inicio=inicio,
            fecha_fin=inicio + timezone.timedelta(minutes=30),
            precio=oferta.precio,
        )
        with self.assertRaises(ProtectedError):
            cliente.delete()


class PermisosDeProductoTests(TestCase):
    def test_administrar_algun_local_se_decide_con_una_consulta(self):
        from productos.views import puede_administrar_producto

        dueno = Usuario.objects.create_user(
            'dueno@example.com', CLAVE, nombre='Dueño', apellido='Local',
        )
        ajeno = Usuario.objects.create_user(
            'ajeno@example.com', CLAVE, nombre='Ajeno', apellido='Persona',
        )
        for i in range(5):
            Local.objects.create(
                nombre=f'Local {i}', direccion='Calle 1 # 2-3', ciudad='Cali',
                usuario=dueno,
            )
        with self.assertNumQueries(1):
            self.assertTrue(puede_administrar_producto(dueno))
        with self.assertNumQueries(1):
            self.assertFalse(puede_administrar_producto(ajeno))


class PaginacionConFiltrosTests(TestCase):
    def setUp(self):
        dueno = Usuario.objects.create_user(
            'dueno@example.com', CLAVE, nombre='Dueño', apellido='Local',
        )
        for i in range(25):
            Local.objects.create(
                nombre=f'Local {i:02d}', direccion='Calle 1 # 2-3',
                ciudad='Medellín', usuario=dueno,
            )

    def test_la_lista_de_locales_se_pagina_y_conserva_el_filtro(self):
        respuesta = self.client.get(reverse('locales:lista'), {'ciudad': 'Medellín'})
        self.assertEqual(len(respuesta.context['locales']), 20)
        self.assertContains(respuesta, 'ciudad=Medell%C3%ADn')
        self.assertContains(respuesta, 'Siguiente')

        pagina_2 = self.client.get(
            reverse('locales:lista'), {'ciudad': 'Medellín', 'page': 2}
        )
        self.assertEqual(len(pagina_2.context['locales']), 5)

    def test_una_pagina_inexistente_no_da_error(self):
        respuesta = self.client.get(reverse('locales:lista'), {'page': 999})
        self.assertEqual(respuesta.status_code, 200)
