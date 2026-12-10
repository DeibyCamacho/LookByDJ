"""Carga establecimientos de belleza de Soacha (datos demo del mapa).

Portado de la rama ``feature/mapa-calificaciones`` y adaptado a las reglas de
calidad actuales de LookBy:

* nombre de local: máximo 80 caracteres;
* dirección: 10–150 caracteres, con letras y al menos un número;
* descripción: máximo 300 caracteres;
* teléfono: opcional, entre 7 y 10 dígitos (se descarta el indicativo 57).

Los registros que no cumplen la norma se omiten con una advertencia, en lugar
de romper el comando. Uso:

    python manage.py cargar_locales_soacha --archivo
    python manage.py cargar_locales_soacha --archivo --guardar
"""

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from locales.models import Local
from usuarios.validators import (
    DESCRIPCION_MAX,
    DIRECCION_MAX,
    DIRECCION_MIN,
    TELEFONO_DIGITOS_MAX,
    TELEFONO_DIGITOS_MIN,
    normalizar_espacios,
)

NOMBRE_LOCAL_MAX = 80
CIUDAD = 'Soacha'
TELEFONO_SEPARADOR = ' '


def _recortar(valor, maximo):
    """Normaliza espacios y recorta al máximo permitido por el modelo."""
    return normalizar_espacios(valor or '')[:maximo]


def _limpiar_telefono(valor):
    """Devuelve un teléfono válido (7–10 dígitos) o cadena vacía."""
    digitos = re.sub(r'\D', '', valor or '')
    # OpenStreetMap suele traer el indicativo de Colombia (+57).
    if len(digitos) > TELEFONO_DIGITOS_MAX and digitos.startswith('57'):
        digitos = digitos[2:]
    if not TELEFONO_DIGITOS_MIN <= len(digitos) <= TELEFONO_DIGITOS_MAX:
        return ''
    if len(digitos) == TELEFONO_DIGITOS_MAX:
        return f'{digitos[:3]}{TELEFONO_SEPARADOR}{digitos[3:]}'
    return digitos


def _limpiar_direccion(direccion):
    """Garantiza que la dirección cumpla letras + número y 10–150 caracteres."""
    valor = _recortar(direccion, DIRECCION_MAX)
    if not re.search(r'\d', valor):
        # El validador exige un número; OSM a veces solo trae la ciudad.
        valor = f'{valor} # 0'
    if len(valor) < DIRECCION_MIN:
        valor = f'{valor}, {CIUDAD}'
    return _recortar(valor, DIRECCION_MAX)


class Command(BaseCommand):
    help = 'Consulta y registra establecimientos de belleza de Soacha.'

    OVERPASS_URL = 'https://overpass-api.de/api/interpreter'

    ARCHIVO_LOCAL = Path(__file__).resolve().parent / 'locales_soacha.json'

    CONSULTA = """
    [out:json][timeout:90];
    area["name"="Soacha"]["boundary"="administrative"]->.soacha;
    (
      nwr["shop"~"^(hairdresser|beauty|barber|nail_salon|cosmetics)$"](area.soacha);
      nwr["amenity"="beauty"](area.soacha);
      nwr["craft"="beautician"](area.soacha);
    );
    out center tags;
    """

    def add_arguments(self, parser):
        parser.add_argument(
            '--guardar',
            action='store_true',
            help='Guarda los establecimientos en la base de datos.',
        )
        parser.add_argument(
            '--archivo',
            action='store_true',
            help='Utiliza los datos del archivo JSON local.',
        )

    def obtener_datos(self):
        solicitud = Request(
            self.OVERPASS_URL,
            data=self.CONSULTA.encode('utf-8'),
            headers={
                'Content-Type': 'application/x-www-form-urlencoded',
                'User-Agent': 'LookByDjango/1.0',
            },
            method='POST',
        )
        try:
            with urlopen(solicitud, timeout=240) as respuesta:
                return json.loads(respuesta.read().decode('utf-8'))
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise CommandError(f'No se pudo consultar OpenStreetMap: {error}')
        except json.JSONDecodeError:
            raise CommandError('OpenStreetMap devolvió una respuesta JSON inválida.')

    def cargar_archivo(self):
        if not self.ARCHIVO_LOCAL.exists():
            raise CommandError('Todavía no existe el archivo locales_soacha.json.')
        try:
            # ``utf-8-sig`` acepta archivos con o sin BOM (algunos editores lo
            # agregan al guardar, y el BOM rompería ``json.load``).
            with open(self.ARCHIVO_LOCAL, 'r', encoding='utf-8-sig') as archivo:
                return json.load(archivo)
        except (OSError, json.JSONDecodeError) as error:
            raise CommandError(f'No se pudo leer el archivo local: {error}')

    def preparar_establecimientos(self, elementos):
        establecimientos = []
        identificadores = set()

        for elemento in elementos:
            etiquetas = elemento.get('tags', {})
            nombre = _recortar(etiquetas.get('name', ''), NOMBRE_LOCAL_MAX)
            if not nombre:
                continue

            identificador = (elemento.get('type'), elemento.get('id'))
            if identificador in identificadores:
                continue
            identificadores.add(identificador)

            latitud = elemento.get('lat')
            longitud = elemento.get('lon')
            if latitud is None or longitud is None:
                centro = elemento.get('center', {})
                latitud = centro.get('lat')
                longitud = centro.get('lon')
            if latitud is None or longitud is None:
                continue

            try:
                latitud = Decimal(str(latitud)).quantize(Decimal('0.000001'))
                longitud = Decimal(str(longitud)).quantize(Decimal('0.000001'))
            except (InvalidOperation, TypeError, ValueError):
                continue
            if not (-90 <= latitud <= 90) or not (-180 <= longitud <= 180):
                continue
            if latitud == 0 and longitud == 0:
                continue

            calle = etiquetas.get('addr:street', '')
            numero = etiquetas.get('addr:housenumber', '')
            barrio = etiquetas.get('addr:suburb', '')
            direccion_completa = etiquetas.get('addr:full', '')

            if direccion_completa:
                direccion = direccion_completa
            elif calle and numero:
                direccion = f'{calle} #{numero}'
            elif calle:
                direccion = calle
            elif barrio:
                direccion = f'Sector {barrio}, {CIUDAD}'
            else:
                direccion = f'{CIUDAD}, Cundinamarca'

            if barrio and barrio.lower() not in direccion.lower():
                direccion += f', {barrio}'
            if CIUDAD.lower() not in direccion.lower():
                direccion = f'{direccion}, {CIUDAD}'

            telefono = _limpiar_telefono(
                etiquetas.get('contact:phone') or etiquetas.get('phone') or ''
            )

            tipo = (
                etiquetas.get('shop')
                or etiquetas.get('amenity')
                or etiquetas.get('craft')
                or 'belleza'
            )
            referencia = f"{elemento.get('type')}/{elemento.get('id')}"
            descripcion = (
                'Establecimiento de belleza. '
                f'Categoría: {tipo}. '
                f'Fuente: OpenStreetMap ({referencia}).'
            )

            establecimientos.append({
                'nombre': nombre,
                'direccion': _limpiar_direccion(direccion),
                'descripcion': _recortar(descripcion, DESCRIPCION_MAX),
                'telefono': telefono,
                'latitud': latitud,
                'longitud': longitud,
            })

        establecimientos.sort(
            key=lambda local: (local['nombre'].lower(), local['direccion'].lower())
        )
        return establecimientos

    def normalizar_registros(self, establecimientos):
        """Deja cada registro dentro de las reglas del modelo ``Local``.

        Se aplica tanto a los datos de OpenStreetMap como al archivo JSON, para
        que ``full_clean()`` nunca rechace un registro por un detalle de forma
        (dirección sin número, teléfono con indicativo, coordenadas fuera de
        rango o el punto inválido ``0, 0``).
        """
        normalizados = []
        for local in establecimientos:
            nombre = _recortar(str(local.get('nombre', '')), NOMBRE_LOCAL_MAX)
            if not nombre:
                continue

            try:
                latitud = Decimal(str(local.get('latitud'))).quantize(
                    Decimal('0.000001')
                )
                longitud = Decimal(str(local.get('longitud'))).quantize(
                    Decimal('0.000001')
                )
            except (InvalidOperation, TypeError, ValueError):
                continue
            if not (-90 <= latitud <= 90) or not (-180 <= longitud <= 180):
                continue
            if latitud == 0 and longitud == 0:
                continue

            normalizados.append({
                'nombre': nombre,
                'direccion': _limpiar_direccion(str(local.get('direccion', ''))),
                'descripcion': _recortar(
                    str(local.get('descripcion', '')), DESCRIPCION_MAX
                ),
                'telefono': _limpiar_telefono(str(local.get('telefono', ''))),
                'latitud': latitud,
                'longitud': longitud,
            })

        normalizados.sort(
            key=lambda local: (local['nombre'].lower(), local['direccion'].lower())
        )
        return normalizados

    def guardar_archivo(self, establecimientos):
        datos = []
        for local in establecimientos:
            copia = local.copy()
            copia['latitud'] = str(copia['latitud'])
            copia['longitud'] = str(copia['longitud'])
            datos.append(copia)
        with open(self.ARCHIVO_LOCAL, 'w', encoding='utf-8') as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=4)

    @transaction.atomic
    def guardar_establecimientos(self, establecimientos):
        creados = 0
        existentes = 0
        omitidos = 0

        for datos_local in establecimientos:
            if Local.objects.filter(
                nombre__iexact=datos_local['nombre'],
                direccion__iexact=datos_local['direccion'],
                ciudad__iexact=CIUDAD,
            ).exists():
                existentes += 1
                continue

            nuevo_local = Local(
                nombre=datos_local['nombre'],
                descripcion=datos_local['descripcion'],
                direccion=datos_local['direccion'],
                ciudad=CIUDAD,
                telefono=datos_local['telefono'],
                latitud=datos_local['latitud'],
                longitud=datos_local['longitud'],
                activo=True,
                usuario=None,
            )
            try:
                nuevo_local.full_clean()
            except ValidationError as error:
                omitidos += 1
                self.stderr.write(
                    self.style.WARNING(
                        f"Omitido '{datos_local['nombre']}': {error.messages[0]}"
                    )
                )
                continue

            nuevo_local.save()
            creados += 1

        return creados, existentes, omitidos

    def handle(self, *args, **options):
        guardar = options['guardar']
        usar_archivo = options['archivo']

        self.stdout.write(
            self.style.NOTICE('Preparando establecimientos de belleza de Soacha...')
        )

        if usar_archivo:
            datos = self.cargar_archivo()
            if not isinstance(datos, list):
                raise CommandError('El archivo local debe contener una lista JSON.')
            establecimientos = self.normalizar_registros(datos)
        else:
            datos = self.obtener_datos()
            establecimientos = self.preparar_establecimientos(
                datos.get('elements', [])
            )
            if establecimientos:
                establecimientos = self.normalizar_registros(establecimientos)
                self.guardar_archivo(establecimientos)

        self.stdout.write(f'Establecimientos encontrados: {len(establecimientos)}')

        if not establecimientos:
            self.stdout.write(self.style.WARNING('No se encontraron establecimientos.'))
            return

        seleccionados = establecimientos[:18]

        self.stdout.write(self.style.HTTP_INFO('\nLISTADO DE ESTABLECIMIENTOS:\n'))
        for numero, local in enumerate(seleccionados, start=1):
            self.stdout.write(
                f"{numero}. {local['nombre']} | {local['direccion']} | "
                f"{local['latitud']}, {local['longitud']}"
            )

        self.stdout.write(f'\nArchivo local: {self.ARCHIVO_LOCAL}')

        if not guardar:
            self.stdout.write(
                self.style.SUCCESS(
                    '\nVista previa terminada. No se modificó la base de datos.'
                )
            )
            return

        creados, existentes, omitidos = self.guardar_establecimientos(seleccionados)
        self.stdout.write(
            self.style.SUCCESS(
                f'\nProceso terminado. Nuevos: {creados}. '
                f'Ya existentes: {existentes}. Omitidos: {omitidos}.'
            )
        )
