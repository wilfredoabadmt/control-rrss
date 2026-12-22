"""
Cuentas múltiples por funcionario — GAMEA Social Monitor
Principio VII: Identidad Única (una cuenta pertenece a un solo funcionario)
Principio V: No Inventar Datos (sin evidencia, la cuenta queda sin identificar)

Un funcionario puede tener cualquier cantidad de cuentas de Facebook y de TikTok. Este módulo
concentra cómo se lee una cuenta escrita a mano, cuándo dos registros son la misma cuenta,
quién es su dueño y con cuál de las cuentas se hizo una interacción.
"""

import re
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from config import settings
from modules.employees.models import Employee
from modules.shared.enums import BindingStatus, EmployeeStatus
from modules.shared.exceptions import ValidationException
from modules.shared.name_matching import extract_social_handle, normalize_name
from modules.social_accounts.models import SocialAccount, SocialPlatform, UsernameHistory
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

ACTIVE_BINDINGS = {None, "", "ACTIVE", "ACTIVO"}
# La baja de un funcionario libera sus cuentas: solo compite por ellas quien sigue en funciones
_RETIRED_EMPLOYEES = {EmployeeStatus.INACTIVE.value, EmployeeStatus.TERMINATED.value, "INACTIVO", "BAJA"}

_DOMAINS = {
    "FACEBOOK": ("facebook.com", "fb.com", "fb.me", "fb.watch"),
    "TIKTOK": ("tiktok.com",),
}
_LABELS = {"FACEBOOK": "Facebook", "TIKTOK": "TikTok"}
_PLACEHOLDERS = {
    "", "no", "na", "n a", "nan", "none", "null", "s n", "sn", "x", "xx", "0",
    "no tiene", "no tengo", "no usa", "no cuenta", "no aplica", "ninguno", "ninguna", "ningun",
    "sin cuenta", "sin facebook", "sin tiktok", "no tiene cuenta", "no registra", "sin datos",
}
_GENERIC_HANDLES = {"profile.php", "people", "pages", "groups", "share", "watch", "reel", "photo", "home.php", "me"}


def platform_label(platform_name: str) -> str:
    return _LABELS.get(platform_name.upper(), platform_name.title())


def is_active(account: SocialAccount) -> bool:
    status = account.binding_status
    return (status.upper() if status else status) in ACTIVE_BINDINGS


def account_order(account: SocialAccount) -> tuple[float, str]:
    """La cuenta más antigua es la principal, la que ven los clientes que solo admiten una."""
    created = account.created_at
    return (created.replace(tzinfo=None).timestamp() if created else float("inf"), str(account.id))


def is_placeholder(value: str | None) -> bool:
    """Celdas como "NO TIENE" o "-" significan que no hay cuenta."""
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip() in _PLACEHOLDERS


def split_accounts(value: str | None) -> list[str]:
    """Separa varias cuentas escritas en una misma celda (`;`, `|`, `,` o salto de línea)."""
    parts: list[str] = []
    for chunk in re.split(r"[;|\r\n]+|\s+(?=https?://)", value or ""):
        by_comma = [p.strip() for p in chunk.split(",") if p.strip()]
        # "Pérez, Juan" es un solo nombre visible; "juan.perez, jperez2" son dos cuentas
        parts.extend(by_comma if not any(re.search(r"\s", p) for p in by_comma) else [chunk.strip()])
    return [p for p in parts if not is_placeholder(p)]


def _is_link(value: str, platform_name: str | None = None) -> bool:
    low = value.lower()
    if low.startswith(("http://", "https://")):
        return True
    domains = _DOMAINS.get(platform_name, ()) if platform_name else [d for ds in _DOMAINS.values() for d in ds]
    return any(d in low for d in domains)


def _link_handle(url: str) -> str:
    """Usuario o ID al que apunta un enlace; vacío si el enlace no identifica a nadie."""
    tiktok = re.search(r"tiktok\.com/@([^/?#\s]+)", url, re.IGNORECASE)
    if tiktok:
        return tiktok.group(1)
    if re.search(r"//(?:vm|vt)\.tiktok\.com|/share/", url, re.IGNORECASE):
        return ""  # Los enlaces acortados o de "compartir" no dicen de qué perfil son
    normalized = re.sub(r"(?i)\bfb\.com", "facebook.com", url.strip())
    handle = extract_social_handle(normalized)
    if "://" in handle or "facebook.com" in handle.lower() or "tiktok.com" in handle.lower():
        return ""
    handle = handle.split("?")[0].split("#")[0].strip("/")
    return "" if handle.lower() in _GENERIC_HANDLES else handle


def parse_account(platform_name: str, account: str | None, profile_url: str | None = None) -> tuple[str, str | None]:
    """
    Interpreta lo que escribió el usuario (usuario, @usuario, enlace o nombre visible) y devuelve
    `(username, profile_url)`. Devuelve username vacío si no se indicó ninguna cuenta.
    """
    platform = platform_name.upper().strip()
    text = "" if is_placeholder(account) else (account or "").strip()
    url = (profile_url or "").strip()

    if text and _is_link(text):
        url = url or text
        text = ""
    if url:
        if not url.lower().startswith(("http://", "https://")):
            url = f"https://{url.lstrip('/')}"
        if not any(d in url.lower() for d in _DOMAINS.get(platform, ())):
            raise ValidationException(f"El enlace '{url[:120]}' no corresponde a {platform_label(platform)}.")
        handle = _link_handle(url)
        if not handle and not text:
            raise ValidationException(f"El enlace '{url[:120]}' no identifica un perfil de {platform_label(platform)}.")
        text = text or handle
        if len(url) > 255:
            url = url.split("?")[0]
    if not text:
        return "", None

    username = text.rstrip("/").split("/")[-1].strip() if "/" in text else text
    username = username.lstrip("@").strip()
    if not username:
        return "", None
    if len(username) > 100 or len(url) > 255:
        raise ValidationException(f"La cuenta de {platform_label(platform)} '{username[:60]}…' es demasiado larga.")
    return username, url or default_url(platform, username)


def default_url(platform_name: str, username: str) -> str | None:
    """Un nombre visible con espacios no es una dirección: no se le inventa un enlace."""
    handle = username.lstrip("@")
    if re.search(r"\s", handle):
        return None
    return f"https://facebook.com/{handle}" if platform_name.upper() == "FACEBOOK" else f"https://tiktok.com/@{handle}"


def handle_key(handle: str | None) -> str:
    """Forma comparable de un usuario. Con espacios es un nombre visible, no un usuario."""
    clean = (handle or "").strip().lstrip("@").strip("/").lower()
    if not clean or re.search(r"\s", clean) or clean in _GENERIC_HANDLES:
        return ""
    return clean


@dataclass(frozen=True, slots=True)
class AccountKeys:
    """Lo que identifica a una cuenta: usuarios e IDs exactos, y su nombre visible como último recurso."""

    exact: frozenset[str]
    alias: str

    @classmethod
    def build(
        cls, platform_name: str, username: str | None, profile_url: str | None = None, external_id: str | None = None
    ) -> "AccountKeys":
        link = _link_handle(profile_url) if profile_url else ""
        name = username
        if username and _is_link(username):
            name = _link_handle(username)
        elif username and "?" in username:  # Importaciones antiguas guardaron "profile.php?id=…" como usuario
            name = _link_handle(f"https://facebook.com/{username}")
        keys = {handle_key(name), handle_key(link), handle_key(external_id)}
        if platform_name.upper() == "FACEBOOK":
            # Facebook ignora los puntos del nombre de usuario: juan.perez y juanperez son la misma cuenta
            keys = {k.replace(".", "") for k in keys}
        return cls(frozenset(k for k in keys if k), normalize_name(name or ""))

    @classmethod
    def of(cls, account: SocialAccount, platform_name: str) -> "AccountKeys":
        return cls.build(platform_name, account.current_username, account.profile_url, account.external_user_id)

    def same_account(self, other: "AccountKeys") -> bool:
        if self.exact & other.exact:
            return True
        return bool(self.alias) and self.alias == other.alias and not (self.exact and other.exact)


@dataclass(slots=True)
class EmployeeAccounts:
    """Cuentas de un funcionario en una plataforma, listas para reconocer con cuál interactuó."""

    platform_name: str
    accounts: list[SocialAccount]
    keys: list[AccountKeys] = field(init=False)

    def __post_init__(self) -> None:
        self.accounts = sorted(self.accounts, key=account_order)
        self.keys = [AccountKeys.of(a, self.platform_name) for a in self.accounts]

    def resolve(
        self, author_id: str | None = None, author_name: str | None = None, profile_url: str | None = None
    ) -> SocialAccount | None:
        """
        Cuenta con la que se hizo la interacción. Sin evidencia solo se asume la cuenta cuando es la
        única; un enlace que no es de ninguna cuenta registrada queda sin identificar.
        """
        if not self.accounts:
            return None
        if profile_url:
            found = self._unique(AccountKeys.build(self.platform_name, None, profile_url).exact)
            if found:
                return found
        if author_id:
            found = self._unique(AccountKeys.build(self.platform_name, author_id).exact)
            if found:
                return found
        if author_name:
            found = self._unique(AccountKeys.build(self.platform_name, author_name).exact)
            if found:
                return found
            alias = normalize_name(author_name)
            pure = alias.replace(" ", "")
            named = [
                a for a, k in zip(self.accounts, self.keys, strict=True)
                if alias and (k.alias == alias or (len(pure) >= 4 and pure in {re.sub(r"[^a-z0-9]", "", e) for e in k.exact}))
            ]
            if len(named) == 1:
                return named[0]
        if not profile_url and len(self.accounts) == 1:
            return self.accounts[0]
        return None

    def _unique(self, exact: frozenset[str]) -> SocialAccount | None:
        found = [a for a, k in zip(self.accounts, self.keys, strict=True) if exact & k.exact]
        return found[0] if len(found) == 1 else None


class InteractionAccounts:
    """Cuentas vigentes de los funcionarios en una plataforma, para saber con cuál se interactuó."""

    def __init__(self, platform_name: str, accounts: dict[str, list[SocialAccount]]):
        self._by_employee = {emp_id: EmployeeAccounts(platform_name, found) for emp_id, found in accounts.items()}

    @classmethod
    async def load(cls, db: AsyncSession, platform_id: uuid.UUID, platform_name: str) -> "InteractionAccounts":
        grouped = await active_accounts_by_employee(db)
        on_platform = {
            emp_id: [a for a in accounts if a.platform_id == platform_id] for emp_id, accounts in grouped.items()
        }
        return cls(platform_name, {emp_id: found for emp_id, found in on_platform.items() if found})

    def has_several(self, employee_id: str) -> bool:
        found = self._by_employee.get(employee_id)
        return bool(found and len(found.accounts) > 1)

    def resolve(
        self, employee_id: str, *, author_id: str | None = None, author_name: str | None = None, profile_url: str | None = None
    ) -> SocialAccount | None:
        found = self._by_employee.get(employee_id)
        return found.resolve(author_id, author_name, profile_url) if found else None


_PAYLOAD_URL = re.compile(r'"profile_url":\s*"(https?://[^"]+)"')


def payload_profile_url(raw_payload_ref: str | None) -> str | None:
    """Enlace al perfil que guardó la captura en su referencia de auditoría."""
    match = _PAYLOAD_URL.search(raw_payload_ref) if raw_payload_ref and "profile_url" in raw_payload_ref else None
    return match.group(1) if match else None


async def get_or_create_platform(db: AsyncSession, platform_name: str) -> SocialPlatform:
    name = platform_name.upper().strip()
    platform = (await db.execute(select(SocialPlatform).where(SocialPlatform.name == name))).scalars().first()
    if not platform:
        platform = SocialPlatform(
            name=name,
            display_name=name.title(),
            is_active=True,
            api_version=settings.FACEBOOK_GRAPH_VERSION if name == "FACEBOOK" else "v2.0",
        )
        db.add(platform)
        await db.flush()
    return platform


class AccountBook:
    """Cuentas de una plataforma indexadas por identidad para altas, cambios y bajas sin duplicar dueños."""

    def __init__(self, db: AsyncSession, platform: SocialPlatform, accounts: Iterable[SocialAccount], retired: set[str]):
        self.db = db
        self.platform = platform
        self.retired = retired
        self._by_employee: dict[str, list[SocialAccount]] = {}
        self._keys: dict[uuid.UUID, AccountKeys] = {}
        self._by_key: dict[str, list[SocialAccount]] = {}
        for account in accounts:
            self._by_employee.setdefault(account.employee_id, []).append(account)
            self._index(account)

    @classmethod
    async def load(cls, db: AsyncSession, platform: SocialPlatform | str) -> "AccountBook":
        if isinstance(platform, str):
            platform = await get_or_create_platform(db, platform)
        await db.flush()
        accounts = (
            (await db.execute(select(SocialAccount).where(SocialAccount.platform_id == platform.id))).scalars().all()
        )
        retired = await db.execute(select(Employee.employee_id).where(Employee.status.in_(_RETIRED_EMPLOYEES)))
        return cls(db, platform, accounts, set(retired.scalars().all()))

    def _index(self, account: SocialAccount) -> None:
        keys = AccountKeys.of(account, self.platform.name)
        self._keys[account.id] = keys
        for key in (*keys.exact, f"alias:{keys.alias}"):
            self._by_key.setdefault(key, []).append(account)

    def _unindex(self, account: SocialAccount) -> None:
        keys = self._keys.pop(account.id)
        for key in (*keys.exact, f"alias:{keys.alias}"):
            self._by_key[key].remove(account)

    def for_employee(self, employee_id: str, *, include_inactive: bool = False) -> list[SocialAccount]:
        found = [a for a in self._by_employee.get(employee_id, []) if include_inactive or is_active(a)]
        return sorted(found, key=account_order)

    def find(self, employee_id: str, keys: AccountKeys) -> SocialAccount | None:
        """Cuenta del funcionario con esa identidad; prefiere la vigente sobre una retirada."""
        found = [
            a for a in self._by_employee.get(employee_id, [])
            if keys.same_account(self._keys[a.id])
        ]
        return min(found, key=lambda a: (not is_active(a), account_order(a)), default=None)

    async def ensure_free(self, keys: AccountKeys, employee_id: str, shown: str) -> None:
        """Rechaza la cuenta si ya está vigente en la ficha de otro funcionario."""
        for key in (*keys.exact, f"alias:{keys.alias}"):
            for other in self._by_key.get(key, []):
                if (
                    other.employee_id == employee_id
                    or other.employee_id in self.retired
                    or not is_active(other)
                    or not keys.same_account(self._keys[other.id])
                ):
                    continue
                owner = (
                    await self.db.execute(
                        select(Employee.first_name, Employee.last_name).where(Employee.employee_id == other.employee_id)
                    )
                ).first()
                name = f"{owner[0]} {owner[1]}".strip() if owner else other.employee_id
                raise ValidationException(
                    f"La cuenta de {platform_label(self.platform.name)} '{shown}' ya está asignada a "
                    f"{name} ({other.employee_id}). Quítela de esa ficha antes de asignarla a otro funcionario."
                )

    async def add(
        self,
        employee_id: str,
        username: str,
        profile_url: str | None,
        external_user_id: str | None = None,
    ) -> SocialAccount:
        """Agrega la cuenta, o devuelve (y reactiva si hace falta) la que el funcionario ya tenía."""
        keys = AccountKeys.build(self.platform.name, username, profile_url, external_user_id)
        account = self.find(employee_id, keys)
        if account and is_active(account):
            if (profile_url and not account.profile_url) or (external_user_id and not account.external_user_id):
                self._unindex(account)
                account.profile_url = account.profile_url or profile_url
                account.external_user_id = account.external_user_id or external_user_id
                self._index(account)
                await self.db.flush()
            return account

        await self.ensure_free(keys, employee_id, username)
        if account:
            self._unindex(account)
            account.current_username = username
            account.profile_url = profile_url or account.profile_url
            account.external_user_id = external_user_id or account.external_user_id
            account.binding_status = BindingStatus.ACTIVE.value
        else:
            account = SocialAccount(
                id=uuid.uuid4(),
                employee_id=employee_id,
                platform_id=self.platform.id,
                external_user_id=external_user_id,
                current_username=username,
                profile_url=profile_url,
                binding_status=BindingStatus.ACTIVE.value,
            )
            self.db.add(account)
            self._by_employee.setdefault(employee_id, []).append(account)
        await self.db.flush()
        self._index(account)
        return account

    async def update(
        self,
        account: SocialAccount,
        username: str,
        profile_url: str | None,
        *,
        user_id: str | None = None,
        correlation_id: str = "",
        same_profile: bool = False,
    ) -> None:
        """Corrige usuario o enlace conservando la cuenta, su historial y sus interacciones."""
        previous = account.current_username
        if username.lstrip("@") == previous.lstrip("@"):
            username = previous
        if is_active(account) and username == previous and profile_url == account.profile_url:
            return
        keys = AccountKeys.build(self.platform.name, username, profile_url)
        await self.ensure_free(keys, account.employee_id, username)
        self._unindex(account)
        # El ID técnico pertenece a la cuenta anterior si el cambio apunta a otro perfil
        if account.external_user_id and not same_profile and not keys.same_account(
            AccountKeys.build(self.platform.name, previous, account.profile_url)
        ):
            account.external_user_id = None
        account.current_username = username
        account.profile_url = profile_url
        account.binding_status = BindingStatus.ACTIVE.value
        if username != previous:
            self.db.add(
                UsernameHistory(
                    social_account_id=account.id,
                    previous_username=previous,
                    new_username=username,
                    recorded_by_user_id=user_id,
                    correlation_id=correlation_id or str(uuid.uuid4()),
                )
            )
        await self.db.flush()
        self._index(account)

    async def rename(self, account: SocialAccount, value: str, *, user_id: str, correlation_id: str = "") -> None:
        """La misma cuenta cambió de @usuario en la red: conserva su ID técnico y deja constancia."""
        username, profile_url = parse_account(self.platform.name, value)
        if not username:
            raise ValidationException("Indique el nuevo usuario de la cuenta.")
        keys = AccountKeys.build(self.platform.name, username, profile_url)
        twin = self.find(account.employee_id, keys)
        if twin and twin is not account and is_active(twin):
            raise ValidationException(f"La cuenta '{username}' ya está registrada para este funcionario.")
        if value.strip().lstrip("@") == username:
            username = value.strip()
            stored = _link_handle(account.profile_url or "")
            if not profile_url or (stored and handle_key(stored) != handle_key(account.current_username)):
                profile_url = account.profile_url or profile_url
        await self.update(
            account, username, profile_url, user_id=user_id, correlation_id=correlation_id, same_profile=True
        )

    async def deactivate(self, account: SocialAccount) -> None:
        """Retira la cuenta de la ficha sin borrar su historial."""
        account.binding_status = BindingStatus.INACTIVE.value
        await self.db.flush()

    async def sync(
        self,
        employee_id: str,
        items: Sequence[Any],
        *,
        user_id: str | None = None,
        correlation_id: str = "",
    ) -> None:
        """
        Deja vigentes exactamente las cuentas indicadas (`id`, `username`, `profile_url`): corrige las
        que traen `id`, agrega las nuevas y retira las que ya no figuran.
        """
        owned = {a.id: a for a in self.for_employee(employee_id, include_inactive=True)}
        kept: set[uuid.UUID] = set()
        pending: list[tuple[SocialAccount | None, str, str | None]] = []
        label = platform_label(self.platform.name)

        for item in items:
            account = owned.get(item.id) if item.id else None
            if item.id and not account:
                raise ValidationException(f"La cuenta de {label} '{item.username}' ya no pertenece a este funcionario.")
            raw_name, raw_url = (item.username or "").strip(), (item.profile_url or "").strip()
            if (
                account and is_active(account)
                and raw_name.lstrip("@") == account.current_username.lstrip("@")
                and raw_url == (account.profile_url or "")
            ):
                kept.add(account.id)
                continue
            # Cambió el usuario y el enlace guardado era solo el del usuario anterior: se vuelve a generar
            if (
                account and raw_url and raw_url == (account.profile_url or "")
                and handle_key(_link_handle(raw_url)) == handle_key(account.current_username)
                and not re.search(r"\s", raw_name)
            ):
                raw_url = ""
            username, profile_url = parse_account(self.platform.name, raw_name, raw_url)
            if not username:
                continue
            if account:
                kept.add(account.id)
            pending.append((account, username, profile_url))

        # Primero las bajas: una cuenta retirada en esta misma edición no compite con las nuevas
        for account in self.for_employee(employee_id):
            if account.id not in kept:
                await self.deactivate(account)

        for account, username, profile_url in pending:
            keys = AccountKeys.build(self.platform.name, username, profile_url)
            twin = self.find(employee_id, keys)
            if twin and twin is not account and twin.id in kept:
                raise ValidationException(f"La cuenta de {label} '{username}' está repetida en la ficha.")
            if account:
                await self.update(
                    account, username, profile_url, user_id=user_id, correlation_id=correlation_id
                )
            else:
                account = await self.add(employee_id, username, profile_url)
            kept.add(account.id)

    async def set_primary(
        self,
        employee_id: str,
        value: str | None,
        *,
        profile_url: str | None = None,
        at_sign: bool = False,
        user_id: str | None = None,
    ) -> None:
        """Compatibilidad con clientes que manejan una sola cuenta: solo cambia la principal."""
        current = self.for_employee(employee_id)
        explicit_url = bool(profile_url and profile_url.strip())
        username, profile_url = parse_account(self.platform.name, value, profile_url)
        if not username:
            if current:
                await self.deactivate(current[0])
            return
        if at_sign:
            username = f"@{username}"
        if not current:
            await self.add(employee_id, username, profile_url)
            return
        keys = AccountKeys.build(self.platform.name, username, profile_url)
        same = self.find(employee_id, keys)
        if same and same is not current[0] and is_active(same):
            return
        if not explicit_url and (not profile_url or value and not _is_link(value) and same is current[0]):
            profile_url = current[0].profile_url or profile_url
        await self.update(current[0], username, profile_url, user_id=user_id)


async def active_accounts_by_employee(
    db: AsyncSession, employee_ids: Iterable[str] | None = None
) -> dict[str, list[SocialAccount]]:
    """Cuentas vigentes de cada funcionario, la principal primero."""
    stmt = select(SocialAccount)
    if employee_ids is not None:
        stmt = stmt.where(SocialAccount.employee_id.in_(list(employee_ids)))
    grouped: dict[str, list[SocialAccount]] = {}
    for account in (await db.execute(stmt)).scalars().all():
        if is_active(account):
            grouped.setdefault(account.employee_id, []).append(account)
    for accounts in grouped.values():
        accounts.sort(key=account_order)
    return grouped
