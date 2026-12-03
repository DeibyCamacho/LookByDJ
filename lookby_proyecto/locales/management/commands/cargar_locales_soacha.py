
import json
from decimal import Decimal
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from locales.models import Local


class Command(BaseCommand):
    help = "Consulta y registra establecimientos de belleza de Soacha."

    OVERPASS_URL = "https://overpass-api.de/api/interpreter"

    ARCHIVO_LOCAL = (
        Path(__file__).resolve().parent / "locales_soacha.json"
    )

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
            "--guardar",
            action="store_true",
            help="Guarda los establecimientos en PostgreSQL.",
        )

        parser.add_argument(
            "--archivo",
            action="store_true",
            help="Utiliza los datos del archivo JSON local.",
        )

    def obtener_datos(self):
        datos = self.CONSULTA.encode("utf-8")

        solicitud = Request(
            self.OVERPASS_URL,
            data=datos,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "LookByDjango/1.0",
            },
            method="POST",
        )

        try:
            with urlopen(solicitud, timeout=240) as respuesta:
                return json.loads(
                    respuesta.read().decode("utf-8")
                )

        except (HTTPError, URLError, TimeoutError, OSError) as error:
            raise CommandError(
                f"No se pudo consultar OpenStreetMap: {error}"
            )

        except json.JSONDecodeError:
            raise CommandError(
                "OpenStreetMap devolvió una respuesta JSON inválida."
            )

    def cargar_archivo(self):
        if not self.ARCHIVO_LOCAL.exists():
            raise CommandError(
                "Todavía no existe el archivo locales_soacha.json."
            )

        try:
            with open(
                self.ARCHIVO_LOCAL,
                "r",
                encoding="utf-8",
            ) as archivo:
                return json.load(archivo)

        except (OSError, json.JSONDecodeError) as error:
            raise CommandError(
                f"No se pudo leer el archivo local: {error}"
            )

    def preparar_establecimientos(self, elementos):
        establecimientos = []
        identificadores = set()

        for elemento in elementos:
            etiquetas = elemento.get("tags", {})
            nombre = etiquetas.get("name", "").strip()

            if not nombre:
                continue

            identificador = (
                elemento.get("type"),
                elemento.get("id"),
            )

            if identificador in identificadores:
                continue

            identificadores.add(identificador)

            latitud = elemento.get("lat")
            longitud = elemento.get("lon")

            if latitud is None or longitud is None:
                centro = elemento.get("center", {})
                latitud = centro.get("lat")
                longitud = centro.get("lon")

            if latitud is None or longitud is None:
                continue

            try:
                latitud = Decimal(str(latitud)).quantize(
                    Decimal("0.000001")
                )
                longitud = Decimal(str(longitud)).quantize(
                    Decimal("0.000001")
                )
            except Exception:
                continue

            if not (-90 <= latitud <= 90):
                continue

            if not (-180 <= longitud <= 180):
                continue

            calle = etiquetas.get("addr:street", "")
            numero = etiquetas.get("addr:housenumber", "")
            barrio = etiquetas.get("addr:suburb", "")
            direccion_completa = etiquetas.get("addr:full", "")

            if direccion_completa:
                direccion = direccion_completa
            elif calle and numero:
                direccion = f"{calle} #{numero}"
            elif calle:
                direccion = calle
            elif barrio:
                direccion = f"Sector {barrio}, Soacha"
            else:
                direccion = "Soacha, Cundinamarca"

            if barrio and barrio.lower() not in direccion.lower():
                direccion += f", {barrio}"

            direccion = f"{direccion}, Soacha"

            telefono = (
                etiquetas.get("contact:phone")
                or etiquetas.get("phone")
                or ""
            )

            tipo = (
                etiquetas.get("shop")
                or etiquetas.get("amenity")
                or etiquetas.get("craft")
                or "belleza"
            )

            referencia = (
                f"{elemento.get('type')}/{elemento.get('id')}"
            )

            descripcion = (
                f"Establecimiento de belleza. "
                f"Categoría: {tipo}. "
                f"Fuente: OpenStreetMap ({referencia})."
            )

            establecimientos.append({
                "nombre": nombre,
                "direccion": direccion[:200],
                "descripcion": descripcion,
                "telefono": telefono[:30],
                "latitud": latitud,
                "longitud": longitud,
            })

        establecimientos.sort(
            key=lambda local: (
                local["nombre"].lower(),
                local["direccion"].lower(),
            )
        )

        return establecimientos

    def guardar_archivo(self, establecimientos):
        datos = []

        for local in establecimientos:
            copia = local.copy()
            copia["latitud"] = str(copia["latitud"])
            copia["longitud"] = str(copia["longitud"])
            datos.append(copia)

        with open(
            self.ARCHIVO_LOCAL,
            "w",
            encoding="utf-8",
        ) as archivo:
            json.dump(
                datos,
                archivo,
                ensure_ascii=False,
                indent=4,
            )

    @transaction.atomic
    def guardar_establecimientos(self, establecimientos):
        creados = 0
        existentes = 0

        for datos_local in establecimientos:
            local = Local.objects.filter(
                nombre__iexact=datos_local["nombre"],
                direccion__iexact=datos_local["direccion"],
                ciudad__iexact="Soacha",
            ).first()

            if local:
                existentes += 1
                continue

            nuevo_local = Local(
                nombre=datos_local["nombre"],
                descripcion=datos_local["descripcion"],
                direccion=datos_local["direccion"],
                ciudad="Soacha",
                telefono=datos_local["telefono"],
                latitud=datos_local["latitud"],
                longitud=datos_local["longitud"],
                activo=True,
                usuario=None,
            )

            nuevo_local.full_clean()
            nuevo_local.save()
            creados += 1

        return creados, existentes

    def handle(self, *args, **options):
        guardar = options["guardar"]
        usar_archivo = options["archivo"]

        self.stdout.write(
            self.style.NOTICE(
                "Preparando establecimientos de belleza de Soacha..."
            )
        )

        if usar_archivo:
            datos = self.cargar_archivo()

            if not isinstance(datos, list):
                raise CommandError(
                    "El archivo local debe contener una lista JSON."
                )

            establecimientos = datos

        else:
            datos = self.obtener_datos()
            elementos = datos.get("elements", [])

            establecimientos = self.preparar_establecimientos(
                elementos
            )

            if establecimientos:
                self.guardar_archivo(establecimientos)

        self.stdout.write(
            f"Establecimientos encontrados: {len(establecimientos)}"
        )

        if not establecimientos:
            self.stdout.write(
                self.style.WARNING(
                    "No se encontraron establecimientos."
                )
            )
            return

        seleccionados = establecimientos[:18]

        self.stdout.write(
            self.style.HTTP_INFO(
                "\nLISTADO DE ESTABLECIMIENTOS:\n"
            )
        )

        for numero, local in enumerate(seleccionados, start=1):
            self.stdout.write(
                f"{numero}. {local['nombre']} | "
                f"{local['direccion']} | "
                f"{local['latitud']}, {local['longitud']}"
            )

        self.stdout.write(
            f"\nArchivo local: {self.ARCHIVO_LOCAL}"
        )

        if not guardar:
            self.stdout.write(
                self.style.SUCCESS(
                    "\nVista previa terminada. "
                    "No se modificó PostgreSQL."
                )
            )
            return

        creados, existentes = self.guardar_establecimientos(
            seleccionados
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"\nProceso terminado. Nuevos: {creados}. "
                f"Ya existentes: {existentes}."
            )
        )
