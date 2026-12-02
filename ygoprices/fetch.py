import gzip
import json
import os
import time
import urllib.error
import urllib.request

from ygoprices import config
from ygoprices.build import normalize_stamp


class FetchError(Exception):
    pass


class NotFound(FetchError):
    pass


class Http:
    def __init__(self, user_agent: str = config.USER_AGENT,
                 pause_seconds: float = config.PAUSE_SECONDS, attempts: int = 3,
                 opener=urllib.request.urlopen, sleep=time.sleep,
                 retry_waits: tuple[float, ...] = config.RETRY_WAITS):
        self.user_agent = user_agent
        self.pause_seconds = pause_seconds
        self.attempts = attempts
        self.retry_waits = retry_waits
        self.opener = opener
        self.sleep = sleep
        self.requests = 0

    def _once(self, url: str) -> bytes:
        request = urllib.request.Request(
            url, headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip"}
        )
        response = self.opener(request, timeout=60)
        if response.status != 200:
            raise FetchError(f"Respuesta {response.status}")
        body = response.read()
        if response.headers.get("Content-Encoding", "").lower() == "gzip":
            body = gzip.decompress(body)
        return body

    def get(self, url: str) -> bytes:
        last_error = None
        for attempt in range(self.attempts):
            if attempt:
                self.sleep(self.retry_waits[min(attempt, len(self.retry_waits)) - 1])
            self.requests += 1
            try:
                return self._once(url)
            except urllib.error.HTTPError as error:
                error.close()
                if error.code == 404:
                    raise NotFound(f"No existe: {url}") from error
                last_error = error
            except Exception as error:
                last_error = error
            finally:
                self.sleep(self.pause_seconds)
        raise FetchError(f"No se pudo descargar {url}: {last_error}") from last_error

    def get_json(self, url: str):
        body = self.get(url)
        try:
            return json.loads(body)
        except ValueError as error:
            raise FetchError(f"La respuesta de {url} no es JSON") from error


def tcgcsv_last_updated(http: Http) -> str:
    url = f"{config.TCGCSV_BASE}/last-updated.txt"
    text = http.get(url).decode("utf-8", errors="replace")
    try:
        return normalize_stamp(text)
    except ValueError as error:
        raise FetchError(f"{url} no trae una fecha válida: {text[:40]!r}") from error


def published_stamp(http: Http, base_url: str = config.PAGES_BASE_URL) -> str | None:
    url = f"{base_url}/v1/latest.json"
    try:
        data = http.get_json(url)
    except NotFound:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("pricesAsOf"), str):
        raise FetchError(f"{url} no trae pricesAsOf")
    return data["pricesAsOf"]


def _results(data, source: str) -> list[dict]:
    if (not isinstance(data, dict) or data.get("success") is False
            or not isinstance(data.get("results"), list)):
        raise FetchError(f"{source} no tiene la forma esperada")
    return data["results"]


def download_tcgcsv(http: Http):
    base = f"{config.TCGCSV_BASE}/tcgplayer/{config.TCGCSV_CATEGORY}"
    groups = _results(http.get_json(f"{base}/groups"), f"{base}/groups")
    products: dict[int, list[dict]] = {}
    prices: dict[int, list[dict]] = {}
    for group in groups:
        group_id = int(group["groupId"])
        for kind, target in (("products", products), ("prices", prices)):
            url = f"{base}/{group_id}/{kind}"
            target[group_id] = _results(http.get_json(url), url)
    return groups, products, prices


def download_ygoprodeck(http: Http, page_size: int = 2000) -> list[dict]:
    """Cartas únicas por `id`. Una página sin ninguna carta nueva es un error:
    una API que ignorara `offset` devolvería siete veces la primera página."""
    cards: list[dict] = []
    seen: set[int] = set()
    total = None
    while total is None or len(cards) < total:
        url = f"{config.YGOPRODECK_BASE}/cardinfo.php?misc=yes&num={page_size}&offset={len(cards)}"
        page = http.get_json(url)
        if not isinstance(page, dict) or not isinstance(page.get("data"), list) or not page["data"]:
            raise FetchError(f"{url} no trae cartas")
        if total is None:
            meta = page.get("meta")
            total = meta.get("total_rows") if isinstance(meta, dict) else None
            if not isinstance(total, int):
                raise FetchError(f"{url} no trae meta.total_rows")
        before = len(cards)
        for card in page["data"]:
            card_id = card.get("id") if isinstance(card, dict) else None
            if not isinstance(card_id, int):
                raise FetchError(f"{url} trae una carta sin id")
            if card_id not in seen:
                seen.add(card_id)
                cards.append(card)
        if len(cards) == before:
            raise FetchError(f"{url} no trae ninguna carta nueva")
    return cards


def _read_json(path: str):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise FetchError(f"No se pudo leer {path}: {error}") from error


def load_dump(directory: str):
    tcg = os.path.join(directory, "tcgcsv")
    try:
        with open(os.path.join(tcg, "last-updated.txt"), encoding="utf-8") as handle:
            stamp = normalize_stamp(handle.read())
    except (OSError, ValueError) as error:
        raise FetchError(f"No se pudo leer last-updated.txt: {error}") from error
    groups = _results(_read_json(os.path.join(tcg, "groups.json")), "groups.json")
    products: dict[int, list[dict]] = {}
    prices: dict[int, list[dict]] = {}
    for group in groups:
        group_id = int(group["groupId"])
        for kind, target in (("products", products), ("prices", prices)):
            name = f"{group_id}-{kind}.json"
            target[group_id] = _results(_read_json(os.path.join(tcg, "groups", name)), name)
    ygopro = os.path.join(directory, "ygopro")
    try:
        pages = sorted(
            (name for name in os.listdir(ygopro) if name.startswith("page-") and name.endswith(".json")),
            key=lambda name: int(name[5:-5]),
        )
    except (OSError, ValueError) as error:
        raise FetchError(f"No se pudo listar {ygopro}: {error}") from error
    cards: list[dict] = []
    for name in pages:
        page = _read_json(os.path.join(ygopro, name))
        if not isinstance(page, dict) or not isinstance(page.get("data"), list):
            raise FetchError(f"{name} no trae cartas")
        cards.extend(page["data"])
    return stamp, groups, products, prices, cards
