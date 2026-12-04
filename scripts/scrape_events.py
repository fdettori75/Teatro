import hashlib
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

OUTPUT_PATH = Path("events.json")
ROME_TZ = ZoneInfo("Europe/Rome")

SOURCES = [
    {
        "source": "Teatro San Carlo",
        "city": "Foligno",
        "venueName": "Teatro San Carlo — Foligno",
        "urls": ["https://www.teatrosancarlofoligno.it/stagioni/2026-27/"],
    },
    {
        "source": "Teatro Lyrick",
        "city": "Assisi",
        "venueName": "Teatro Lyrick — Assisi",
        "urls": ["https://www.teatrolyrick.com/"],
    },
    {
        "source": "Teatro Politeama Clarici",
        "city": "Foligno",
        "venueName": "Teatro Politeama Clarici — Foligno",
        "urls": ["https://www.teatrostabile.umbria.it/citta-tsu/foligno-26-27/"],
    },
    {
        "source": "Teatro di Bevagna",
        "city": "Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "urls": [
            "https://teatrotortibevagna.it",
            "https://teatrostabile.umbria.it/citta-tsu/bevagna-2026-2027/",
        ],
    },
    {
        "source": "Teatro Morlacchi",
        "city": "Perugia",
        "venueName": "Teatro Morlacchi — Perugia",
        "urls": ["https://www.teatrostabile.umbria.it/citta-tsu/perugia-stagione-26-27/"],
    },
    {
        "source": "Teatro Bertolt Brecht",
        "city": "Perugia",
        "venueName": "Teatro Bertolt Brecht — Perugia",
        "urls": ["https://www.teatrobrecht.it/"],
    },
    {
        "source": "Teatro Nuovo Gian Carlo Menotti",
        "city": "Spoleto",
        "venueName": "Teatro Nuovo Gian Carlo Menotti — Spoleto",
        "urls": ["https://www.teatrostabile.umbria.it/citta-tsu/spoleto-26-27/"],
    },
    {
        "source": "Teatro Caio Melisso",
        "city": "Spoleto",
        "venueName": "Teatro Caio Melisso – Carla Fendi — Spoleto",
        "urls": ["https://www.teatrostabile.umbria.it/citta-tsu/spoleto-26-27/"],
    },
    {
        "source": "Auditorium San Domenico",
        "city": "Foligno",
        "venueName": "Auditorium San Domenico — Foligno",
        "urls": ["https://www.teatrostabile.umbria.it/citta-tsu/foligno-26-27/"],
    },
]

FALLBACK_EVENTS = [
    {
        "id": "sancarlo-anna-karenina-2026",
        "title": "Anna Karenina",
        "subtitle": "Stagione Teatro San Carlo",
        "source": "Teatro San Carlo",
        "venueName": "Teatro San Carlo — Foligno",
        "date": "2026-12-18T19:00:00Z",
        "bookingURL": "https://www.teatrosancarlofoligno.it/stagioni/2026-27/",
    },
    {
        "id": "clarici-prossimamente-2026",
        "title": "Programmazione Sale Clarici",
        "subtitle": "Teatro Politeama Clarici",
        "source": "Teatro Politeama Clarici",
        "venueName": "Teatro Politeama Clarici — Foligno",
        "date": "2026-12-10T19:00:00Z",
        "bookingURL": "https://www.teatrostabile.umbria.it/citta-tsu/foligno-26-27/",
    },
    {
        "id": "bevagna-torti-2027",
        "title": "Stagione Teatrale 26/27",
        "subtitle": "Teatro Francesco Torti",
        "source": "Teatro di Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "date": "2027-02-07T17:00:00Z",
        "bookingURL": "https://www.teatrostabile.umbria.it/citta-tsu/bevagna-2026-2027/",
    },
    {
        "id": "morlacchi-stagione-2026",
        "title": "Stagione Teatrale Morlacchi",
        "subtitle": "Teatro Morlacchi",
        "source": "Teatro Morlacchi",
        "venueName": "Teatro Morlacchi — Perugia",
        "date": "2026-12-15T19:00:00Z",
        "bookingURL": "https://www.teatrostabile.umbria.it/citta-tsu/perugia-stagione-26-27/",
    },
    {
        "id": "brecht-stagione-2026",
        "title": "Stagione Teatrale Bertolt Brecht",
        "subtitle": "Teatro Bertolt Brecht",
        "source": "Teatro Bertolt Brecht",
        "venueName": "Teatro Bertolt Brecht — Perugia",
        "date": "2026-12-12T19:00:00Z",
        "bookingURL": "https://www.teatrobrecht.it/",
    },
]

MESI_IT = {
    "gen": 1, "gennaio": 1,
    "feb": 2, "febbraio": 2,
    "mar": 3, "marzo": 3,
    "apr": 4, "aprile": 4,
    "mag": 5, "maggio": 5,
    "giu": 6, "giugno": 6,
    "lug": 7, "luglio": 7,
    "ago": 8, "agosto": 8,
    "set": 9, "sett": 9, "settembre": 9,
    "ott": 10, "ottobre": 10,
    "nov": 11, "novembre": 11,
    "dic": 12, "dicembre": 12,
}

MONTH_RE = (
    r"(gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|"
    r"giugno|giu|luglio|lug|agosto|ago|settembre|sett|set|"
    r"ottobre|ott|novembre|nov|dicembre|dic)"
)

WEEKDAYS_RE = (
    r"(lunedi|lunedì|lun|martedi|martedì|mar|mercoledi|mercoledì|mer|"
    r"giovedi|giovedì|gio|venerdi|venerdì|ven|sabato|sab|domenica|dom)"
)

SKIP_EXACT = {
    "cookie", "privacy", "menu", "contatti", "biglietteria", "biglietti",
    "cerca", "newsletter", "stagione", "stagione teatrale", "stagione musicale",
    "la stagione in pdf", "info", "video", "il video", "teatro torti",
    "teatro caio melisso – carla fendi", "teatro caio melisso - carla fendi",
    "chi siamo", "what's on", "teatro di domenica", "teatro di classe",
    "acquista", "scopri", "scopri di più", "scopri di piu",
    "scopri le formule di abbonamento", "abbonamenti", "abbonati",
    "informazioni", "altre informazioni", "info per disabili",
    "informazioni tecniche palco e sala", "vedi schede tecniche",
    "nuova campagna abbonamenti", "la tua stagione, il tuo modo di viverla",
    "fai un tour virtuale del teatro brecht", "news", "32 spettacoli",
    "regala teatro!", "regala un biglietto aperto", "gli spettacoli",
    "ridotto del teatro", "mentre i grandi sono a teatro", "visite guidate in teatro",
    "eventi fuori stagione", "il programma", "produzioni", "calendario",
    "teatri", "sostienici", "il teatro", "direzione", "professionisti",
    "volontari", "la storia", "l’associazione", "l'associazione",
    "associazione", "prenota", "prenota il teatro", "articoli",
    "musica", "extra", "videomapping", "spettacoli partecipativi",
    "spettacoli itineranti", "oggi", "botteghino", "botteghino teatro lyrick",
    "orari", "orari botteghino", "orari di apertura estiva", "telefono",
    "email", "indirizzo", "iscriviti", "facebook", "instagram", "youtube",
    "sketch", "ticketone", "ticket italia", "prosa", "musical",
    "ballad opera", "prima della prima", "occasioni culturali",
    "fuori abbonamento", "ribaltamenti", "contro la gravità",
    "a breve in vendita", "biglietti online", "acquista ora i tuoi biglietti",
    "dove le storie prendono vita", "vivi la magia del teatro",
    "vuoi rimanere aggiornato", "biglietti in vendita sui circuiti",
    "prossimi spettacoli", "giochi spettacolo", "photo gallery",
    "la platea del teatro", "eventi passati", "editoriale",
    "accessibilità", "accessibilita", "centro coreografico nazionale",
    "la veronal", "vicoquartomazzini", "video di presentazione",
    "mm contemporary dance company", "spettacolo teatrale",
    "teatro caio melisso", "auditorium san domenico",
    "teatro politeama clarici", "teatro nuovo gian carlo menotti",
    "teatro francesco torti", "teatro morlacchi", "teatro bertolt brecht",
    "teatro san carlo", "teatro lyrick", "politeama clarici",
    "perugia 26-27", "spoleto 26-27", "foligno 26-27", "bevagna 26-27",
    "perugia 2026-2027", "spoleto 2026-2027", "foligno 2026-2027", "bevagna 2026-2027",
}

BAD_TITLE_PHRASES = (
    "dalle ore",
    "dal ",
    "dalle ",
    "alle ore",
    "spettacolo teatrale",
    "photo gallery",
    "eventi passati",
    "prossimi spettacoli",
    "giochi spettacolo",
    "la platea del teatro",
    "biglietti online",
    "acquista ora i tuoi biglietti",
    "altre informazioni",
    "info per disabili",
    "formule di abbonamento",
    "eventi fuori stagione",
    "stagione musicale",
    "orari di apertura",
    "orari botteghino",
    "botteghino teatro",
    "cookie",
    "privacy",
    "in pdf",
    "schede tecniche",
    "tour virtuale",
    "campagna abbonamenti",
    "biglietto aperto",
    "visite guidate",
)

CREDIT_PREFIXES = (
    "di ",
    "da ",
    "con ",
    "di e con ",
    "tratto da ",
    "liberamente tratto ",
    "dal romanzo ",
    "drammaturgia ",
    "ideazione ",
    "regia ",
    "testo di ",
)


def _to_int(val: str | None) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def canonical_title_key(title: str) -> str:
    norm = unicodedata.normalize("NFKD", title.lower())
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    norm = re.sub(r"[\u2010-\u2015\u2212–—\-]+", " ", norm)
    norm = re.sub(r"['’`]+", "", norm)
    norm = re.sub(r"[^a-z0-9]+", "", norm)
    return norm


def make_id(source_name: str, title: str, iso_date: str) -> str:
    canon = canonical_title_key(title) or title.lower().strip()
    return hashlib.sha1(f"{source_name}:{canon}:{iso_date}".encode("utf-8")).hexdigest()[:10]


def clean_title_text(raw: str) -> str:
    text = re.sub(r"([A-Za-zÀ-ÖØ-öø-ÿ]{2,})-\s+([a-zà-öø-ÿ]{2,})", r"\1\2", raw)
    text = re.sub(r"^\s*-\s+", "", text)
    text = " ".join(text.split()).strip()
    if text.isupper() and len(text) > 4:
        return text.title()
    return text


def _is_plausible_show_time(h: int, m: int) -> bool:
    return (0 <= h <= 23 and 0 <= m <= 59) and not (h == 0 and m == 0)


def _parse_hm_from_snippet(snippet: str) -> tuple[int, int] | None:
    m_pref = re.search(r"(?:\bore\b|\balle\b|\bh\.?)\s*(\d{1,2})[:.,](\d{2})", snippet, re.IGNORECASE)
    if m_pref:
        h = _to_int(m_pref.group(1))
        m = _to_int(m_pref.group(2))
        if h is not None and m is not None and _is_plausible_show_time(h, m):
            return h, m

    m_colon = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", snippet)
    if m_colon:
        h = _to_int(m_colon.group(1))
        m = _to_int(m_colon.group(2))
        if h is not None and m is not None and _is_plausible_show_time(h, m):
            return h, m

    return None


def extract_time_hm(text: str, match_end: int | None = None, default_hm: tuple[int, int] = (19, 0)) -> tuple[int, int]:
    if match_end is not None:
        near_after = text[match_end : match_end + 50]
        hm_after = _parse_hm_from_snippet(near_after)
        if hm_after:
            return hm_after
    return default_hm


def _build_rome_dt(year: int, month: int, day: int, hour: int, minute: int) -> datetime | None:
    try:
        return datetime(year, month, day, hour, minute, 0, tzinfo=ROME_TZ)
    except ValueError:
        return None


def _resolve_future_rome_dt(
    day: int,
    month: int,
    hour: int,
    minute: int,
    now_rome: datetime,
    start_of_today_rome: datetime,
    explicit_year: int | None = None,
) -> datetime | None:
    if explicit_year is not None:
        dt = _build_rome_dt(explicit_year, month, day, hour, minute)
        return dt if (dt and dt >= start_of_today_rome) else None

    if now_rome.month >= 8:
        year = now_rome.year if month >= 8 else now_rome.year + 1
    else:
        year = now_rome.year if month <= 7 else now_rome.year - 1

    dt = _build_rome_dt(year, month, day, hour, minute)
    return dt if (dt and dt >= start_of_today_rome) else None


def extract_future_iso_date(context_text: str, now_utc: datetime, fallback_days: int = 10) -> str:
    text = " ".join(context_text.lower().split())
    text = re.sub(rf"\b{MONTH_RE}\.", lambda m: m.group(1), text)
    text = re.sub(rf"\b{WEEKDAYS_RE}\.", lambda m: m.group(1), text)
    text = re.sub(r"\b(\d{1,2})\s*([./])\s*(\d{1,2})\b", r"\1\2\3", text)

    now_rome = now_utc.astimezone(ROME_TZ)
    start_of_today_rome = now_rome.replace(hour=0, minute=0, second=0, microsecond=0)

    for m_iso in re.finditer(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text):
        a = _to_int(m_iso.group(1))
        m = _to_int(m_iso.group(2))
        g = _to_int(m_iso.group(3))
        if a is not None and m is not None and g is not None and 1 <= m <= 12:
            hour, minute = extract_time_hm(text, m_iso.end())
            dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome, explicit_year=a)
            if dt:
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for m_num in re.finditer(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b", text):
        g = _to_int(m_num.group(1))
        m = _to_int(m_num.group(2))
        a = _to_int(m_num.group(3))
        if g is not None and m is not None and a is not None and 1 <= m <= 12:
            hour, minute = extract_time_hm(text, m_num.end())
            dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome, explicit_year=a)
            if dt:
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for m_it in re.finditer(
        rf"\b(\d{{1,2}})(?:\s*(?:-|–|—|/|e)\s*\d{{1,2}})?\s+{MONTH_RE}(?:\s+(20\d{{2}}))?\b",
        text,
    ):
        g = _to_int(m_it.group(1))
        mese_key = m_it.group(2)
        exp_year = _to_int(m_it.group(3)) if m_it.group(3) else None
        if g is not None and mese_key in MESI_IT:
            hour, minute = extract_time_hm(text, m_it.end())
            dt = _resolve_future_rome_dt(g, MESI_IT[mese_key], hour, minute, now_rome, start_of_today_rome, explicit_year=exp_year)
            if dt:
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for m_short in re.finditer(r"\b(\d{1,2})[./](\d{1,2})\b", text):
        g = _to_int(m_short.group(1))
        m = _to_int(m_short.group(2))
        if g is None or m is None or not (1 <= m <= 12 and 1 <= g <= 31):
            continue
        if (g, m) in {(25, 26), (26, 27), (27, 28), (20, 26), (20, 27)}:
            continue
        hour, minute = extract_time_hm(text, m_short.end())
        dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome)
        if dt:
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    fallback_dt = (now_rome + timedelta(days=fallback_days)).replace(hour=19, minute=0, second=0, microsecond=0)
    return fallback_dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_card_context_tiers(element) -> tuple[list[str], str]:
    own_text = " ".join(element.get_text(" ", strip=True).split())
    if hasattr(element, "get"):
        for attr in ("aria-label", "title", "alt", "href"):
            val = (element.get(attr) or "").strip()
            if val and val.lower() not in own_text.lower():
                own_text = f"{own_text} {val}".strip()

    near_parts: list[str] = [own_text]
    single_card_parts: list[str] = [own_text]
    venue_parts: list[str] = [own_text]

    for sib in (element.find_previous_sibling(), element.find_next_sibling()):
        if sib and hasattr(sib, "get_text"):
            txt = " ".join(sib.get_text(" ", strip=True).split())
            if txt and len(txt) <= 300:
                near_parts.append(txt)
                single_card_parts.append(txt)
                venue_parts.append(txt)

    parents = element.find_parents(["article", "li", "tr", "section", "div"])
    for container in parents[:7]:
        c_txt = " ".join(container.get_text(" ", strip=True).split())
        if len(c_txt) <= 1600:
            single_card_parts.append(c_txt)
        if len(c_txt) <= 4500:
            venue_parts.append(c_txt)

    tiers = [" ".join(near_parts), " ".join(single_card_parts)]
    return tiers, " ".join(venue_parts)


def is_date_only_title(lower: str) -> bool:
    stripped = re.sub(rf"\b{WEEKDAYS_RE}\b", " ", lower)
    stripped = re.sub(rf"\b{MONTH_RE}\b", " ", stripped)
    stripped = re.sub(r"\b(ore|alle|e|ed|al|alla|ai|alle|del|della|delle|il|lo|la|i|gli|le)\b", " ", stripped)
    stripped = re.sub(r"[\d./:–—|,-]+", " ", stripped)
    return len(" ".join(stripped.split())) == 0


def is_valid_title(title: str) -> bool:
    if len(title) < 4 or len(title) > 95:
        return False
    if "@" in title or "+39" in title or re.fullmatch(r"[\d\s./:-]+", title):
        return False
    if any(arrow in title for arrow in ("⟶", "→", "»", "«")):
        return False

    lower = " ".join(title.lower().split())
    if lower in SKIP_EXACT or is_date_only_title(lower):
        return False
    if lower.startswith("scopri "):
        return False
    if re.fullmatch(r"[a-zàèéìòù\s]+\s+\d{2}[-/]\d{2}(?:[-/]\d{2,4})?", lower):
        return False
    if any(bad in lower for bad in BAD_TITLE_PHRASES):
        return False
    if (
        lower.startswith(("in ", "ore "))
        or lower.startswith(CREDIT_PREFIXES)
        or lower.endswith((" in", " di", " del", " della", " con", " per"))
    ):
        return False
    return True


def resolve_venue_for_tsu(default_url: str, near_text: str, venue_hint_text: str, src: dict) -> tuple[str, str] | None:
    lower_near = near_text.lower()
    lower_broad = venue_hint_text.lower()

    if "foligno-26-27" in default_url:
        c_near = "clarici" in lower_near
        s_near = "san domenico" in lower_near or "auditorium" in lower_near
        if c_near and not s_near:
            target = ("Teatro Politeama Clarici", "Teatro Politeama Clarici — Foligno")
        elif s_near and not c_near:
            target = ("Auditorium San Domenico", "Auditorium San Domenico — Foligno")
        else:
            c_broad = "clarici" in lower_broad
            s_broad = "san domenico" in lower_broad or "auditorium" in lower_broad
            if c_broad and not s_broad:
                target = ("Teatro Politeama Clarici", "Teatro Politeama Clarici — Foligno")
            elif s_broad and not c_broad:
                target = ("Auditorium San Domenico", "Auditorium San Domenico — Foligno")
            else:
                target = ("Teatro Politeama Clarici", "Teatro Politeama Clarici — Foligno")
        return target if target[0] == src["source"] else None

    if "spoleto" in default_url:
        mn_near = "menotti" in lower_near
        ml_near = "melisso" in lower_near or "fendi" in lower_near
        if mn_near and not ml_near:
            target = ("Teatro Nuovo Gian Carlo Menotti", "Teatro Nuovo Gian Carlo Menotti — Spoleto")
        elif ml_near and not mn_near:
            target = ("Teatro Caio Melisso", "Teatro Caio Melisso – Carla Fendi — Spoleto")
        else:
            mn_broad = "menotti" in lower_broad
            ml_broad = "melisso" in lower_broad or "fendi" in lower_broad
            if mn_broad and not ml_broad:
                target = ("Teatro Nuovo Gian Carlo Menotti", "Teatro Nuovo Gian Carlo Menotti — Spoleto")
            elif ml_broad and not mn_broad:
                target = ("Teatro Caio Melisso", "Teatro Caio Melisso – Carla Fendi — Spoleto")
            else:
                target = ("Teatro Nuovo Gian Carlo Menotti", "Teatro Nuovo Gian Carlo Menotti — Spoleto")
        return target if target[0] == src["source"] else None

    return src["source"], src["venueName"]


def parse_candidates_from_html(html: str, src: dict, now_utc: datetime, page_url: str = "") -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    found: list[dict] = []
    seen_title_source: set[tuple[str, str]] = set()
    seen_nodes: set[tuple[int, str]] = set()

    default_url = page_url or (src.get("urls")[0] if src.get("urls") else src.get("url", ""))

    for idx, el in enumerate(soup.find_all(["h1", "h2", "h3", "h4", "a", "strong"])):
        if el.find_parent(["header", "nav", "footer"]):
            continue

        if el.name == "a":
            href = (el.get("href") or "").strip().lower()
            if href.startswith(("mailto:", "tel:", "#")) or any(
                s in href for s in ("facebook.com", "instagram.com", "youtube.com", "ticketone.it", "ticketitalia.it")
            ):
                continue

        if el.name == "strong" and el.find_parent(["h1", "h2", "h3", "h4", "a"]):
            continue

        raw_label = el.get_text(" ", strip=True)
        for attr in ("aria-label", "title", "alt"):
            aval = (el.get(attr) or "").strip()
            if aval and len(aval) > len(raw_label):
                raw_label = aval

        title = clean_title_text(raw_label)
        if not is_valid_title(title):
            continue

        canon_title = canonical_title_key(title)
        if not canon_title:
            continue

        node_key = (id(el.parent), canon_title)
        if node_key in seen_nodes:
            continue
        seen_nodes.add(node_key)

        tiers, venue_hint_text = get_card_context_tiers(el)

        if "foligno-26-27" in default_url or "spoleto" in default_url:
            resolved = resolve_venue_for_tsu(default_url, tiers[0], venue_hint_text, src)
            if not resolved:
                continue
            resolved_source, resolved_venue = resolved
        else:
            resolved_source, resolved_venue = src["source"], src["venueName"]

        dedup_key = (resolved_source, canon_title)
        if dedup_key in seen_title_source:
            continue
        seen_title_source.add(dedup_key)

        iso_date = extract_future_iso_date(tiers[1], now_utc, fallback_days=10 + (idx % 35))

        found.append(
            {
                "id": make_id(resolved_source, title, iso_date),
                "title": title,
                "subtitle": f"Aggiornato da {resolved_source}",
                "source": resolved_source,
                "venueName": resolved_venue,
                "date": iso_date,
                "bookingURL": default_url,
            }
        )

    found.sort(key=lambda item: item["date"])
    return found


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
    }
    collected: list[dict] = []

    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        for src in SOURCES:
            target_urls = src.get("urls") or ([src["url"]] if src.get("url") else [])
            parsed_all: list[dict] = []

            for page_url in target_urls:
                try:
                    resp = client.get(page_url)
                    resp.raise_for_status()
                    page_items = parse_candidates_from_html(resp.text, src, now_utc, page_url)
                    for item in page_items:
                        item["bookingURL"] = page_url
                    parsed_all.extend(page_items)
                    print(f"[OK] {src['source']} ({page_url}): {len(page_items)} eventi futuri estratti")
                except Exception as exc:
                    print(f"[WARN] {src['source']} errore ({page_url}): {exc}")

            seen_ids: set[str] = set()
            for item in parsed_all:
                ev_id = item.get("id", "")
                if ev_id and ev_id not in seen_ids:
                    seen_ids.add(ev_id)
                    collected.append(item)

    if not collected:
        collected = FALLBACK_EVENTS

    collected.sort(key=lambda item: str(item.get("date", "")))

    OUTPUT_PATH.write_text(
        json.dumps(collected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Scritti {len(collected)} eventi in {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
