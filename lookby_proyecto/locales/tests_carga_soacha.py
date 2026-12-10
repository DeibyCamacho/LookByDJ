"""Pruebas del comando que carga los locales demo de Soacha.

Cubren la limpieza de datos (direcciones sin número, teléfonos con indicativo,
coordenadas inválidas), la lectura del archivo JSON incluido y la carga real en
la base de datos con su idempotencia.
"""

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from locales.management.commands.cargar_locales_soacha import (
    Command,
    _limpiar_direccion,
    _limpiar_telefono,
)
from locales.models import Local

CIUDAD = 'Soacha'


class LimpiezaDatosSoachaTests(SimpleTestCase):
    def test_direccion_sin_numero_recibe_uno_y_cumple_minimo(self):
        direccion = _limpiar_direccion('Soacha, Cundinamarca, Soacha')
        self.assertRegex(direccion, r'\d')
        self.assertGreaterEqual(len(direccion), 10)

    def test_telefono_quita_indicativo_y_formatea(self):
        self.assertEqual(_limpiar_telefono('+57 300 123 4567'), '300 1234567')

    def test_telefono_demasiado_corto_se_descarta(self):
        self.assertEqual(_limpiar_telefono('123'), '')

    def test_normalizar_descarta_punto_invalido_y_fuera_de_rango(self):
        comando = Command()
        registros = comando.normalizar_registros([
            {'nombre': 'Valido', 'direccion': 'Calle 1 # 2-3',
             'descripcion': '', 'telefono': '', 'latitud': 4.5, 'longitud': -74.2},
            {'nombre': 'Cero', 'direccion': 'Calle 1 # 2-3',
             'descripcion': '', 'telefono': '', 'latitud': 0, 'longitud': 0},
            {'nombre': 'Fuera', 'direccion': 'Calle 1 # 2-3',
             'descripcion': '', 'telefono': '', 'latitud': 120, 'longitud': -74.2},
            {'nombre': '', 'direccion': 'Calle 1 # 2-3',
             'descripcion': '', 'telefono': '', 'latitud': 4.5, 'longitud': -74.2},
        ])
        self.assertEqual([registro['nombre'] for registro in registros], ['Valido'])

    def test_archivo_json_incluido_se_lee_y_conserva_acentos(self):
        registros = Command().cargar_archivo()
        self.assertEqual(len(registros), 18)
        nombres = ' '.join(registro['nombre'] for registro in registros)
        self.assertIn('Peluquería', nombres)


class CargarLocalesSoachaTests(TestCase):
    def test_carga_18_locales_y_es_idempotente(self):
        call_command('cargar_locales_soacha', archivo=True, guardar=True, verbosity=0)
        self.assertEqual(Local.objects.filter(ciudad__iexact=CIUDAD).count(), 18)
        self.assertEqual(
            Local.objects.filter(
                ciudad__iexact=CIUDAD,
                latitud__isnull=False,
                longitud__isnull=False,
            ).count(),
            18,
        )

        call_command('cargar_locales_soacha', archivo=True, guardar=True, verbosity=0)
        self.assertEqual(Local.objects.filter(ciudad__iexact=CIUDAD).count(), 18)
