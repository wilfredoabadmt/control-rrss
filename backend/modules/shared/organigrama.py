"""
Estructura orgánica oficial del GAMEA (extras/Organigrama.pdf, D.M. N° 200).

Única fuente: backend/data/organigrama.json. Este módulo reconoce las distintas formas de escribir
una dirección o unidad ("Prensa", "UNIDAD DE PRENSA", "Imagen Corporativo"...) y devuelve siempre su
nombre oficial y su lugar en la jerarquía, para no duplicar dependencias.
"""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

SIN_UNIDAD = "Sin Unidad Asignada"

_JSON_PATH = Path(__file__).resolve().parents[2] / "data" / "organigrama.json"

ORGANIGRAMA_HIERARCHY: list[dict[str, Any]] = json.loads(_JSON_PATH.read_text(encoding="utf-8"))["hierarchy"]
ALL_SECRETARIAS: list[str] = [sec["secretaria"] for sec in ORGANIGRAMA_HIERARCHY]


def name_key(name: str | None) -> str:
    """Clave de comparación: sin acentos, mayúsculas, puntuación ni espacios repetidos."""
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _short_unit_key(name: str | None) -> str:
    """Clave de una unidad sin el prefijo 'Unidad de': 'Unidad de Prensa' y 'Prensa' coinciden."""
    return re.sub(r"^unidad (?:(?:de la|de los|de las|del|de) )?", "", name_key(name))


# Formas usadas en las planillas que no se deducen del nombre oficial
_UNIT_ALIASES = {"imagen corporativo": "imagen corporativa"}
_DIRECTION_ALIASES = {
    "dicom": "Dirección de Comunicación",
    "dircom": "Dirección de Comunicación",
    "dcom": "Dirección de Comunicación",
    "rrhh": "Dirección de Talento Humano",
    "dth": "Dirección de Talento Humano",
}
_EMPTY_KEYS = {"", "none", "nan", "no asignada", "no especificada", "sin unidad asignada", "otras direcciones"}

_SECRETARIAS_BY_KEY: dict[str, str] = {name_key(s): s for s in ALL_SECRETARIAS}
_DIRECTIONS: dict[str, tuple[str, str]] = {}  # clave -> (dirección, secretaría)
_UNITS_BY_DIRECTION: dict[str, dict[str, str]] = {}  # dirección -> clave corta -> unidad
_UNITS: dict[str, list[tuple[str, str]]] = {}  # clave corta -> [(unidad, dirección)]
for _sec in ORGANIGRAMA_HIERARCHY:
    for _dir, _units in _sec["direcciones"].items():
        _DIRECTIONS[name_key(_dir)] = (_dir, _sec["secretaria"])
        _UNITS_BY_DIRECTION[_dir] = {_short_unit_key(u): u for u in _units}
        for _u in _units:
            _UNITS.setdefault(_short_unit_key(_u), []).append((_u, _dir))


def _find_unit(name: str | None, direction: str | None = None) -> tuple[str, str] | None:
    """(unidad, dirección) oficiales. Sin dirección, solo si el nombre no se repite en el organigrama."""
    key = _short_unit_key(name)
    key = _UNIT_ALIASES.get(key, key)
    if direction in _UNITS_BY_DIRECTION and key in _UNITS_BY_DIRECTION[direction]:
        return _UNITS_BY_DIRECTION[direction][key], direction
    options = _UNITS.get(key, [])
    if len(options) != 1:
        return None
    # Fuera de su dirección solo se acepta el nombre completo: "Registro" a secas podría ser otra cosa
    if direction in _UNITS_BY_DIRECTION and name_key(name) != name_key(options[0][0]):
        return None
    return options[0]


@lru_cache(maxsize=4096)
def official_direction(name: str | None) -> str | None:
    """Nombre oficial de una dirección, subalcaldía o secretaría; None si no figura en el organigrama."""
    key = name_key(name)
    if key in _EMPTY_KEYS:
        return None
    if key in _DIRECTIONS:
        return _DIRECTIONS[key][0]
    if key in _SECRETARIAS_BY_KEY:
        return _SECRETARIAS_BY_KEY[key]
    if key in _DIRECTION_ALIASES:
        return _DIRECTION_ALIASES[key]
    if re.search(r"sub ?alcald|distrito", key):
        number = re.search(r"\b(?:d ?)?0?(\d{1,2})\b", key)
        if number and 1 <= int(number.group(1)) <= 14:
            return f"Subalcaldía Distrito Municipal {int(number.group(1))}"
        return "Subalcaldías" if "alcald" in key else None
    if key.startswith("unidad "):
        return None
    if "comunicaci" in key and _find_unit(name) is None:
        return "Dirección de Comunicación"
    if "talento humano" in key or "recursos humanos" in key:
        return "Dirección de Talento Humano"
    if "asesor" in key and "legal" in key and _find_unit(name) is None:
        return "Dirección General de Asesoría Legal"
    if key in ("planificacion", "direccion planificacion"):
        return "Dirección de Planificación"
    # "Cultura" -> "Dirección de Cultura"
    for prefix in ("direccion de ", "direccion del ", "direccion "):
        if prefix + key in _DIRECTIONS:
            return _DIRECTIONS[prefix + key][0]
    return None


def is_official_unit(name: str | None) -> bool:
    """True si el nombre completo corresponde a una unidad del organigrama."""
    return any(name_key(u) == name_key(name) for u, _ in _UNITS.get(_short_unit_key(name), []))


def is_unique_name(name: str | None) -> bool:
    """False para los nombres repetidos en varias direcciones, como las unidades de las subalcaldías."""
    return len(_UNITS.get(_short_unit_key(name), [])) <= 1


def secretaria_of(direction: str | None) -> str | None:
    """Secretaría (o Despacho) de la que depende una dirección oficial."""
    key = name_key(direction)
    if key in _DIRECTIONS:
        return _DIRECTIONS[key][1]
    return _SECRETARIAS_BY_KEY.get(key)


@lru_cache(maxsize=4096)
def official_placement(direction_name: str | None, unit_name: str | None) -> tuple[str, str]:
    """
    (dirección, unidad) con sus nombres oficiales. Lo que no figura en el organigrama se devuelve
    tal como se escribió: nunca se inventa una pertenencia. Unidad vacía = depende de la dirección.
    """
    raw_dir = (direction_name or "").strip()
    raw_unit = (unit_name or "").strip()
    if name_key(raw_unit) in _EMPTY_KEYS:
        raw_unit = ""

    direction = official_direction(raw_dir)
    if raw_unit:
        found = _find_unit(raw_unit, direction)
        if found:
            return found[1], found[0]
        if name_key(raw_unit).startswith("direccion ") and direction and official_direction(raw_unit) == direction:
            return direction, ""  # "Dirección Central de Comunicación": personal de la propia dirección
        if name_key(raw_unit) in _DIRECTIONS or name_key(raw_unit) in _SECRETARIAS_BY_KEY:
            as_direction = official_direction(raw_unit)
            if not direction or as_direction == direction or secretaria_of(as_direction) == direction:
                return as_direction or raw_dir, ""
    if not direction and raw_dir:
        found = _find_unit(raw_dir)  # el dato de "dirección" es en realidad una unidad
        if found and (not raw_unit or name_key(raw_unit) == name_key(raw_dir)):
            return found[1], found[0]
    if not direction and not raw_dir and raw_unit:
        direction = official_direction(raw_unit)
    return direction or raw_dir, raw_unit


@lru_cache(maxsize=4096)
def resolve_org_hierarchy(direction_name: str | None, unit_name: str | None) -> tuple[str, str, str]:
    """Tríada (secretaría, dirección, unidad) de un funcionario según el organigrama oficial."""
    direction, unit = official_placement(direction_name, unit_name)
    if name_key(direction) in _EMPTY_KEYS:
        direction = ""
    return (
        secretaria_of(direction) or "Otras Dependencias",
        direction or "Otras Direcciones",
        unit or SIN_UNIDAD,
    )


def is_whole_direction(direction_name: str | None, unit_name: str | None) -> bool:
    """True si lo escrito como "unidad" es en realidad la propia dirección o secretaría, no una de sus unidades."""
    if name_key(unit_name) in _EMPTY_KEYS:
        return False
    if direction_name and name_key(direction_name) == name_key(unit_name):
        return True
    direction, unit = official_placement(direction_name, unit_name)
    return not unit and official_direction(direction) is not None


def same_unit(a: str | None, b: str | None) -> bool:
    """Compara nombres de unidad sin distinguir acentos, mayúsculas ni el prefijo 'Unidad de'."""
    ka, kb = _short_unit_key(a), _short_unit_key(b)
    return bool(ka) and _UNIT_ALIASES.get(ka, ka) == _UNIT_ALIASES.get(kb, kb)
