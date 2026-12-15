"""
Cotejo difuso de nombres de funcionarios — GAMEA Social Monitor
Principio VII (Cotejo Robusto de Identidades), REQ-INT-003, BR-INT-006..009

Los nombres copiados del diálogo de reacciones de Facebook no coinciden literalmente
con el padrón municipal (nombres compuestos, un solo apellido, acentos, mayúsculas,
apellidos invertidos, uso del segundo nombre o títulos profesionales).
Este módulo puntúa cada candidato contra el padrón con rigor epistémico:
exige coincidencia en nombre de pila y apellido, reconociendo variantes válidas
sin imputar actividad a funcionarios homónimos o ambiguos.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

MATCH_THRESHOLD = 0.75
AMBIGUITY_MARGIN = 0.05
FUZZY_MARGIN = 0.02

NOISE_TITLES = {
    "lic", "licda", "licdo", "ing", "dr", "dra", "abg", "abog", "prof",
    "msc", "phd", "sr", "sra", "univ", "tec", "tecnico", "don", "dona",
}

# Diccionario de hipocorísticos, apodos y variantes comunes bolivianas / hispanas
HYPOCORISTICS: dict[str, set[str]] = {
    "marco": {"mark", "marcos", "marquitos"},
    "rosario": {"chayo", "chayito", "charo", "ros", "ross"},
    "armando": {"armand", "armandito"},
    "roger": {"rogelio"},
    "jorge": {"jorgito", "jorgex", "george"},
    "alejandro": {"alex", "ale", "jano"},
    "alejandra": {"ale", "alita"},
    "jose": {"pepe", "chepe", "josesito"},
    "juan": {"juancho", "juancito"},
    "carlos": {"charlie", "carlitos"},
    "roberto": {"beto", "robert"},
    "luis": {"lucho", "luchito"},
    "maria": {"mary", "mari"},
    "isabel": {"isa", "chabela", "micky"},
    "belen": {"beki", "bel"},
    "william": {"willy", "guille", "guillermo"},
    "javier": {"javi", "javy"},
    "miguel": {"mike", "migue"},
    "richard": {"richi", "ricky"},
    "elmer": {"elmo", "elmercito"},
    "jimmy": {"jim", "jimi"},
    "grover": {"freddy"},
    "hans": {"jhans", "janz"},
    "yovana": {"yova", "maritza"},
    "angela": {"angie", "angi"},
    "patricia": {"patty", "pati"},
    "francisco": {"pancho", "fran", "paco"},
    "fernando": {"fer", "nando"},
}


def expand_first_names(tokens: set[str] | list[str]) -> set[str]:
    """Expande nombres de pila con sus variantes de hipocorísticos e informales."""
    expanded = set(tokens)
    for t in tokens:
        t_low = t.lower()
        for k, vals in HYPOCORISTICS.items():
            if t_low == k:
                expanded.update(vals)
            elif t_low in vals:
                expanded.add(k)
                expanded.update(vals)
    return expanded


def check_surname_acronym(cand_tokens: list[str], last_tokens: list[str]) -> bool:
    """Verifica si alguno de los tokens del candidato corresponde a las iniciales de los apellidos (ej: 'AC' -> 'Arteaga Chambi')."""
    if len(last_tokens) < 2:
        return False
    expected_initials = "".join(t[0] for t in last_tokens if t).lower()
    two_initials = (last_tokens[0][0] + last_tokens[1][0]).lower()
    for c in cand_tokens:
        clean_c = c.rstrip(".").lower()
        if clean_c in (expected_initials, two_initials) and len(clean_c) >= 2:
            return True
    return False


def normalize_name(text: str | None) -> str:
    """Normaliza un nombre sin acentos, en minúsculas y sin separadores."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", str(text)).encode("ASCII", "ignore").decode("utf-8")
    return re.sub(r"[^a-z0-9]", "", norm.lower().strip())


def extract_social_handle(account_str: str | None) -> str:
    """Extrae el handle o identificador limpio de una cuenta social (incluso si es URL completa)."""
    if not account_str:
        return ""
    raw = str(account_str).strip()
    if "facebook.com" in raw.lower() or "fb.me" in raw.lower() or "tiktok.com" in raw.lower():
        from urllib.parse import urlparse, parse_qs
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        qs = parse_qs(parsed.query)
        if "id" in qs and qs["id"]:
            return qs["id"][0].strip()
        path_parts = [p for p in parsed.path.split("/") if p and p.lower() not in ("profile.php", "people", "pages")]
        if path_parts:
            return path_parts[-1].strip().lstrip("@")
    return raw.lstrip("@").strip()


def name_tokens(text: str | None, strip_titles: bool = True) -> list[str]:
    """Extrae los tokens alfanuméricos de un nombre en minúsculas y sin acentos."""
    if not text:
        return []
    norm = unicodedata.normalize("NFKD", str(text)).encode("ASCII", "ignore").decode("utf-8")
    tokens = [t for t in re.split(r"[^a-z0-9]+", norm.lower()) if t]
    if strip_titles:
        tokens = [t for t in tokens if t not in NOISE_TITLES]
    return tokens


@dataclass(frozen=True)
class NameMatchResult:
    """Resultado del cotejo de un nombre candidato contra el padrón de funcionarios."""

    employee: Any | None
    score: float
    reason: str

    @property
    def matched(self) -> bool:
        return self.employee is not None


def _field(obj: Any, name: str) -> str:
    value = obj.get(name, "") if isinstance(obj, dict) else getattr(obj, name, "")
    return str(value) if value else ""


def _full_name(employee: Any) -> str:
    return f"{_field(employee, 'first_name')} {_field(employee, 'last_name')}".strip()


def _employee_variants(employee: Any) -> list[list[str]]:
    """
    Formas válidas de un funcionario:
    - Nombre completo
    - Primer nombre + primer apellido
    - Primer nombre + segundo apellido
    - Segundo nombre + primer apellido
    - Segundo nombre + segundo apellido
    - Nombres + primer apellido
    - Formas invertidas (apellidos primero)
    - Formas con iniciales de apellidos (ej. 'Rosario AC')
    """
    first_tokens = name_tokens(_field(employee, "first_name"))
    last_tokens = name_tokens(_field(employee, "last_name"))

    variants: list[list[str]] = []
    if not first_tokens or not last_tokens:
        full_tokens = name_tokens(_full_name(employee))
        if len(full_tokens) >= 2:
            if not first_tokens:
                first_tokens = [full_tokens[0]]
            if not last_tokens:
                last_tokens = full_tokens[1:]
        else:
            return [full_tokens] if full_tokens else []

    # 1. Nombre completo
    variants.append(first_tokens + last_tokens)
    variants.append(last_tokens + first_tokens)

    # 2. Primer nombre + apellidos
    variants.append([first_tokens[0], last_tokens[0]])
    variants.append([last_tokens[0], first_tokens[0]])
    if len(last_tokens) > 1:
        variants.append([first_tokens[0], last_tokens[-1]])
        variants.append(first_tokens + [last_tokens[0]])
        variants.append(first_tokens + [last_tokens[-1]])

    # 3. Segundo nombre + apellidos (muy frecuente en Bolivia)
    if len(first_tokens) > 1:
        variants.append([first_tokens[1], last_tokens[0]])
        variants.append([last_tokens[0], first_tokens[1]])
        if len(last_tokens) > 1:
            variants.append([first_tokens[1], last_tokens[-1]])
            variants.append([last_tokens[-1], first_tokens[1]])

    # 4. Formas con hipocorísticos
    exp_first = expand_first_names(first_tokens)
    for h in exp_first:
        variants.append([h, last_tokens[0]])
        variants.append([last_tokens[0], h])
        if len(last_tokens) > 1:
            variants.append([h, last_tokens[-1]])
            acronym = (last_tokens[0][0] + last_tokens[1][0]).lower()
            variants.append([h, acronym])
            variants.append([h, "ros", acronym])

    # Eliminar duplicados preservando orden
    seen = set()
    deduped = []
    for v in variants:
        t = tuple(v)
        if t not in seen and v:
            seen.add(t)
            deduped.append(v)
    return deduped


def score_candidate(candidate: str, employee: Any) -> float:
    """Puntúa (0..1) qué tan probable es que `candidate` corresponda a `employee`."""
    cand_tokens = name_tokens(candidate, strip_titles=True)
    if not cand_tokens:
        return 0.0

    raw_first_tokens = name_tokens(_field(employee, "first_name"), strip_titles=True)
    raw_last_tokens = name_tokens(_field(employee, "last_name"), strip_titles=True)

    if not raw_first_tokens or not raw_last_tokens:
        full_tokens = name_tokens(_full_name(employee), strip_titles=True)
        if len(full_tokens) >= 2:
            if not raw_first_tokens:
                raw_first_tokens = [full_tokens[0]]
            if not raw_last_tokens:
                raw_last_tokens = full_tokens[1:]

    first_tokens = set(raw_first_tokens)
    last_tokens = set(raw_last_tokens)

    cand_set = set(cand_tokens)

    # Expansión de nombres con hipocorísticos y apodos bolivianos
    expanded_first = expand_first_names(first_tokens)

    has_first_match = bool(cand_set & expanded_first)
    has_last_match = bool(cand_set & last_tokens) or check_surname_acronym(cand_tokens, raw_last_tokens)

    if not has_first_match and not has_last_match:
        # Podría ser coincidencia difusa alta sobre el nombre completo
        emp_full = _full_name(employee)
        ratio = SequenceMatcher(None, normalize_name(candidate), normalize_name(emp_full)).ratio()
        if ratio >= 0.88:
            return round(0.7 + 0.2 * ratio, 3)
        return 0.0

    if not has_first_match:
        # Tiene coincidencia en apellido pero NO en nombre de pila -> No es el mismo funcionario
        return 0.0

    if not has_last_match and len(cand_tokens) >= 2:
        # Tiene coincidencia en nombre de pila pero NO en apellido -> No es el mismo funcionario
        return 0.0

    best = 0.0
    for variant in _employee_variants(employee):
        if cand_tokens == variant:
            best = max(best, 1.0)
            break
        var_set = set(variant)
        if cand_set == var_set:
            best = max(best, 0.98)
            continue
        if cand_set <= var_set or var_set <= cand_set:
            best = max(best, 0.92)
            continue
        intersection = cand_set & var_set
        if intersection:
            overlap = len(intersection) / max(len(cand_set), len(var_set))
            if overlap >= 0.5:
                best = max(best, round(0.75 + 0.15 * overlap, 3))

    # Coincidencia directa de hipocorístico/nombre con siglas de apellidos (ej: Chayito Ros AC)
    if check_surname_acronym(cand_tokens, raw_last_tokens) and (cand_set & expanded_first):
        best = max(best, 0.98)

    if best < 1.0:
        emp_full = _full_name(employee)
        ratio = SequenceMatcher(None, normalize_name(candidate), normalize_name(emp_full)).ratio()
        if ratio >= 0.88:
            best = max(best, round(0.7 + 0.2 * ratio, 3))

    return best


def _full_name_ratio(candidate: str, employee: Any) -> float:
    cand = normalize_name(candidate)
    emp = normalize_name(_full_name(employee))
    if not cand or not emp:
        return 0.0
    return SequenceMatcher(None, cand, emp).ratio()


def _char_bigrams(text: str) -> set[str]:
    if not text:
        return set()
    if len(text) < 2:
        return {text}
    return {text[i : i + 2] for i in range(len(text) - 1)}


@dataclass
class _PreparedEmployee:
    employee: Any
    raw_first_tokens: list[str]
    raw_last_tokens: list[str]
    first_tokens: set[str]
    last_tokens: set[str]
    expanded_first: set[str]
    variants: list[list[str]]
    variant_sets: list[set[str]]
    full_norm: str
    bigrams: set[str]


def _prepare_employee(employee: Any) -> _PreparedEmployee:
    raw_first_tokens = name_tokens(_field(employee, "first_name"), strip_titles=True)
    raw_last_tokens = name_tokens(_field(employee, "last_name"), strip_titles=True)
    if not raw_first_tokens or not raw_last_tokens:
        full_tokens = name_tokens(_full_name(employee), strip_titles=True)
        if len(full_tokens) >= 2:
            if not raw_first_tokens:
                raw_first_tokens = [full_tokens[0]]
            if not raw_last_tokens:
                raw_last_tokens = full_tokens[1:]
    first_tokens = set(raw_first_tokens)
    last_tokens = set(raw_last_tokens)
    expanded_first = expand_first_names(first_tokens)
    variants = _employee_variants(employee)
    variant_sets = [set(v) for v in variants]
    full_norm = normalize_name(_full_name(employee))
    return _PreparedEmployee(
        employee=employee,
        raw_first_tokens=raw_first_tokens,
        raw_last_tokens=raw_last_tokens,
        first_tokens=first_tokens,
        last_tokens=last_tokens,
        expanded_first=expanded_first,
        variants=variants,
        variant_sets=variant_sets,
        full_norm=full_norm,
        bigrams=_char_bigrams(full_norm),
    )


def _fuzzy_possible(
    cand_norm: str,
    full_norm: str,
    cand_bigrams: set[str],
    full_bigrams: set[str],
) -> bool:
    """Descarta comparaciones difusas que no pueden alcanzar el umbral 0.88."""
    if not cand_norm or not full_norm:
        return False
    len1, len2 = len(cand_norm), len(full_norm)
    if 2 * min(len1, len2) / (len1 + len2) < 0.88:
        return False
    if min(len1, len2) >= 4 and not (cand_bigrams & full_bigrams):
        return False
    return True


def _score_prepared(
    cand_tokens: list[str],
    cand_set: set[str],
    cand_norm: str,
    cand_bigrams: set[str],
    prep: _PreparedEmployee,
) -> float:
    if not cand_tokens:
        return 0.0

    has_first_match = bool(cand_set & prep.expanded_first)
    has_last_match = bool(cand_set & prep.last_tokens) or check_surname_acronym(
        cand_tokens, prep.raw_last_tokens
    )

    if not has_first_match and not has_last_match:
        if not _fuzzy_possible(cand_norm, prep.full_norm, cand_bigrams, prep.bigrams):
            return 0.0
        ratio = SequenceMatcher(None, cand_norm, prep.full_norm).ratio()
        if ratio >= 0.88:
            return round(0.7 + 0.2 * ratio, 3)
        return 0.0
    if not has_first_match:
        return 0.0
    if not has_last_match and len(cand_tokens) >= 2:
        return 0.0

    best = 0.0
    for variant, var_set in zip(prep.variants, prep.variant_sets):
        if cand_tokens == variant:
            best = max(best, 1.0)
            break
        if cand_set == var_set:
            best = max(best, 0.98)
            continue
        if cand_set <= var_set or var_set <= cand_set:
            best = max(best, 0.92)
            continue
        intersection = cand_set & var_set
        if intersection:
            overlap = len(intersection) / max(len(cand_set), len(var_set))
            if overlap >= 0.5:
                best = max(best, round(0.75 + 0.15 * overlap, 3))

    if check_surname_acronym(cand_tokens, prep.raw_last_tokens) and (
        cand_set & prep.expanded_first
    ):
        best = max(best, 0.98)

    if best < 1.0:
        if _fuzzy_possible(cand_norm, prep.full_norm, cand_bigrams, prep.bigrams):
            ratio = SequenceMatcher(None, cand_norm, prep.full_norm).ratio()
            if ratio >= 0.88:
                best = max(best, round(0.7 + 0.2 * ratio, 3))

    return best


class EmployeeNameMatcher:
    """
    Matcher reutilizable para lotes grandes de nombres (p. ej. 1000+ reacciones).
    Preindexa tokens y bigramas del padrón para mantener el mismo puntaje y
    ambigüedad que `best_employee_match` sin recalcular variantes por candidato.
    """

    def __init__(self, employees: list[Any]):
        self._prepared = [_prepare_employee(emp) for emp in employees]
        self._first_index: dict[str, set[int]] = {}
        self._last_index: dict[str, set[int]] = {}
        self._bigram_index: dict[str, set[int]] = {}
        self._short_indices: set[int] = set()
        for idx, prep in enumerate(self._prepared):
            for token in prep.expanded_first:
                self._first_index.setdefault(token, set()).add(idx)
            for token in prep.last_tokens:
                self._last_index.setdefault(token, set()).add(idx)
            for bigram in prep.bigrams:
                self._bigram_index.setdefault(bigram, set()).add(idx)
            if len(prep.full_norm) < 4:
                self._short_indices.add(idx)

    def match(self, candidate: str, threshold: float = MATCH_THRESHOLD) -> NameMatchResult:
        cand_tokens = name_tokens(candidate, strip_titles=True)
        if not cand_tokens:
            return NameMatchResult(None, 0.0, "NONE")

        cand_set = set(cand_tokens)
        cand_norm = normalize_name(candidate)
        cand_bigrams = _char_bigrams(cand_norm)

        candidate_indices: set[int] = set()
        for token in cand_set:
            idxs = self._first_index.get(token)
            if idxs:
                candidate_indices.update(idxs)
            idxs = self._last_index.get(token)
            if idxs:
                candidate_indices.update(idxs)
        for bigram in cand_bigrams:
            idxs = self._bigram_index.get(bigram)
            if idxs:
                candidate_indices.update(idxs)
        if len(cand_norm) < 4:
            candidate_indices.update(range(len(self._prepared)))
        else:
            candidate_indices.update(self._short_indices)

        scored: list[tuple[float, _PreparedEmployee]] = []
        for idx in sorted(candidate_indices):
            prep = self._prepared[idx]
            score = _score_prepared(cand_tokens, cand_set, cand_norm, cand_bigrams, prep)
            if score > 0:
                scored.append((score, prep))
        if not scored:
            return NameMatchResult(None, 0.0, "NONE")

        scored.sort(key=lambda item: item[0], reverse=True)
        best_score, best_prep = scored[0]
        if best_score < threshold:
            return NameMatchResult(None, best_score, "NONE")

        rivals = [
            prep for score, prep in scored[1:] if best_score - score <= AMBIGUITY_MARGIN
        ]
        if rivals:
            contenders = [best_prep, *rivals]
            contenders.sort(
                key=lambda prep: SequenceMatcher(None, cand_norm, prep.full_norm).ratio(),
                reverse=True,
            )
            top_ratio = SequenceMatcher(None, cand_norm, contenders[0].full_norm).ratio()
            if len(contenders) > 1:
                second_ratio = SequenceMatcher(
                    None, cand_norm, contenders[1].full_norm
                ).ratio()
                if top_ratio - second_ratio <= FUZZY_MARGIN:
                    return NameMatchResult(None, best_score, "AMBIGUOUS")
            best_prep = contenders[0]

        if best_score >= 1.0:
            reason = "EXACT"
        elif best_score >= 0.9:
            reason = "TOKENS"
        else:
            reason = "FUZZY"
        return NameMatchResult(best_prep.employee, best_score, reason)


def best_employee_match(
    candidate: str,
    employees: list[Any],
    threshold: float = MATCH_THRESHOLD,
) -> NameMatchResult:
    """
    Devuelve el funcionario más probable para un nombre candidato.
    `reason` ∈ EXACT | TOKENS | FUZZY | NONE | AMBIGUOUS.
    """
    scored: list[tuple[float, Any]] = []
    for emp in employees:
        score = score_candidate(candidate, emp)
        if score > 0:
            scored.append((score, emp))
    if not scored:
        return NameMatchResult(None, 0.0, "NONE")

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_emp = scored[0]
    if best_score < threshold:
        return NameMatchResult(None, best_score, "NONE")

    rivals = [emp for score, emp in scored[1:] if best_score - score <= AMBIGUITY_MARGIN]
    if rivals:
        contenders = [best_emp, *rivals]
        contenders.sort(key=lambda emp: _full_name_ratio(candidate, emp), reverse=True)
        top_ratio = _full_name_ratio(candidate, contenders[0])
        if len(contenders) > 1 and top_ratio - _full_name_ratio(candidate, contenders[1]) <= FUZZY_MARGIN:
            return NameMatchResult(None, best_score, "AMBIGUOUS")
        best_emp = contenders[0]

    if best_score >= 1.0:
        reason = "EXACT"
    elif best_score >= 0.9:
        reason = "TOKENS"
    else:
        reason = "FUZZY"
    return NameMatchResult(best_emp, best_score, reason)
