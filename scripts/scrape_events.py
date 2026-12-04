import hashlib
import json
import re
from datetime import datetime, timezone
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
            "https://teatrotortibevagna.it/stagione",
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
        "urls": ["https://teatrostabile.umbria.it/citta-tsu/spoleto-26-27/"],
    },
    {
        "source": "Teatro Caio Melisso",
        "city": "Spoleto",
        "venueName": "Teatro Caio Melisso – Carla Fendi — Spoleto",
        "urls": ["https://teatrostabile.umbria.it/citta-tsu/spoleto-26-27/"],
    },
    {
        "source": "Auditorium San Domenico",
        "city": "Foligno",
        "venueName": "Auditorium San Domenico — Foligno",
        "urls": ["https://teatrostabile.umbria.it/citta-tsu/foligno-26-27/"],
    },
]

FALLBACK_EVENTS = [
    {
        "id": "sancarlo-anna-karenina-2026",
        "title": "Anna Karenina",
        "subtitle": "Stagione Teatro San Carlo",
        "source": "Teatro San Carlo",
        "venueName": "Teatro San Carlo — Foligno",
        "date": "2026-12-18T20:00:00Z",
        "bookingURL": "https://www.teatrosancarlofoligno.it/",
    },
    {
        "id": "clarici-prossimamente-2026",
        "title": "Programmazione Sale Clarici",
        "subtitle": "Teatro Politeama Clarici",
        "source": "Teatro Politeama Clarici",
        "venueName": "Teatro Politeama Clarici — Foligno",
        "date": "2026-12-10T20:00:00Z",
        "bookingURL": "https://www.cinemaclarici.it/",
    },
    {
        "id": "bevagna-torti-2027",
        "title": "Stagione Teatrale 26/27",
        "subtitle": "Teatro Francesco Torti",
        "source": "Teatro di Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "date": "2027-02-07T17:00:00Z",
        "bookingURL": "https://teatrotortibevagna.it/",
    },
    {
        "id": "morlacchi-stagione-2026",
        "title": "Stagione Teatrale Morlacchi",
        "subtitle": "Teatro Morlacchi",
        "source": "Teatro Morlacchi",
        "venueName": "Teatro Morlacchi — Perugia",
        "date": "2026-12-15T20:00:00Z",
        "bookingURL": "https://teatrostabile.umbria.it/teatro/teatro-morlacchi/",
    },
    {
        "id": "brecht-stagione-2026",
        "title": "Stagione Teatrale Bertolt Brecht",
        "subtitle": "Teatro Bertolt Brecht",
        "source": "Teatro Bertolt Brecht",
        "venueName": "Teatro Bertolt Brecht — Perugia",
        "date": "2026-12-12T20:00:00Z",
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

WEEKDAYS_RE = r"(lunedi|lunedì|martedi|martedì|mercoledi|mercoledì|giovedi|giovedì|venerdi|venerdì|sabato|domenica)"

SKIP_EXACT = {
    "cookie", "privacy", "menu", "contatti", "biglietteria", "biglietti",
    "cerca", "newsletter", "stagione", "chi siamo", "what's on",
    "teatro di domenica", "teatro di classe", "acquista", "scopri",
    "abbonamenti", "abbonati", "informazioni", "il programma", "produzioni",
    "calendario", "teatri", "sostienici", "il teatro", "direzione",
    "professionisti", "volontari", "la storia", "l’associazione",
    "l'associazione", "associazione", "prenota", "prenota il teatro",
    "articoli", "musica", "extra", "videomapping", "spettacoli partecipativi",
    "spettacoli itineranti", "oggi", "botteghino", "orari", "indirizzo",
    "iscriviti", "facebook", "instagram", "youtube", "sketch",
    "ticketone", "ticket italia", "prosa", "musical", "ballad opera",
    "prima della prima", "occasioni culturali", "fuori abbonamento",
    "ribaltamenti", "contro la gravità", "a breve in vendita",
    "biglietti online", "dove le storie prendono vita",
    "vivi la magia del teatro", "vuoi rimanere aggiornato",
    "biglietti in vendita sui circuiti", "prossimi spettacoli",
    "giochi spettacolo", "photo gallery", "la platea del teatro",
    "eventi passati", "editoriale", "accessibilità", "accessibilita",
    "centro coreografico nazionale", "la veronal", "vicoquartomazzini",
    "video di presentazione", "mm contemporary dance company",
    "spettacolo teatrale", "teatro caio melisso", "auditorium san domenico",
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
    "cookie",
    "privacy",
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


def make_id(source_name: str, title: str, iso_date: str) -> str:
    return hashlib.sha1(f"{source_name}:{title}:{iso_date}".encode("utf-8")).hexdigest()[:10]


def clean_title_text(raw: str) -> str:
    # Ricompone sillabe spezzate a capo tipo "Fra- nçesco" -> "Françesco"
    text = re.sub(r"([A-Za-zÀ-ÖØ-öø-ÿ]{2,})-\s+([a-zà-öø-ÿ]{2,})", r"\1\2", raw)
    # Rimuove trattini isolati seguiti da spazio ("- Titolo" -> "Titolo")
    text = re.sub(r"^\s*-\s+", "", text)
    return " ".join(text.split()).strip()


def extract_time_hm(text: str, default_hm: tuple[int, int] = (21, 0)) -> tuple[int, int]:
    m_pref = re.search(r"(?:\bore\b|\balle\b|\bh\.?)\s*(\d{1,2})[:.](\d{2})", text, re.IGNORECASE)
    if m_pref:
        h, m = int(m_pref.group(1)), int(m_pref.group(2))
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m

    m_colon = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if m_colon:
        return int(m_colon.group(1)), int(m_colon.group(2))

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

    year = now_rome.year if month >= now_rome.month else now_rome.year + 1
    dt = _build_rome_dt(year, month, day, hour, minute)
    if dt and dt < start_of_today_rome:
        dt = _build_rome_dt(year + 1, month, day, hour, minute)
    return dt if (dt and dt >= start_of_today_rome) else None


def extract_future_iso_date(context_text: str, now_utc: datetime) -> str | None:
    text = " ".join(context_text.lower().split())
    text = re.sub(rf"\b{MONTH_RE}\.", lambda m: m.group(1), text)

    now_rome = now_utc.astimezone(ROME_TZ)
    start_of_today_rome = now_rome.replace(hour=0, minute=0, second=0, microsecond=0)
    hour, minute = extract_time_hm(text)

    # Priorità 1: date esplicite complete o testuali ("18/12/2026", "18 dicembre", "gennaio | 22, 23")
    explicit_candidates: list[datetime] = []

    for m_num in re.finditer(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", text):
        g, m, a = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))
        if 1 <= m <= 12:
            dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome, explicit_year=a)
            if dt:
                explicit_candidates.append(dt)

    for m_it in re.finditer(
        rf"\b(\d{{1,2}})(?:\s*(?:-|–|—|/|e)\s*\d{{1,2}})?\s+{MONTH_RE}(?:\s+(20\d{{2}}))?\b",
        text,
    ):
        g = int(m_it.group(1))
        mese = MESI_IT[m_it.group(2)]
        exp_year = int(m_it.group(3)) if m_it.group(3) else None
        dt = _resolve_future_rome_dt(g, mese, hour, minute, now_rome, start_of_today_rome, explicit_year=exp_year)
        if dt:
            explicit_candidates.append(dt)

    for m_mf in re.finditer(rf"\b{MONTH_RE}\b\s*\|?\s*([0-9,\s|ore:.-]{{1,35}})", text):
        mese = MESI_IT[m_mf.group(1)]
        days_part = re.split(r"\bore\b", m_mf.group(2), maxsplit=1)[0]
        for d_str in re.findall(r"\b(\d{1,2})\b", days_part):
            dt = _resolve_future_rome_dt(int(d_str), mese, hour, minute, now_rome, start_of_today_rome)
            if dt:
                explicit_candidates.append(dt)

    if explicit_candidates:
        return min(explicit_candidates).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Priorità 2: formato breve card TSU "GG.MM" o "GG/MM" (es. "09.12")
    short_candidates: list[datetime] = []
    for m_short in re.finditer(r"\b(\d{1,2})[./](\d{1,2})\b", text):
        g, m = int(m_short.group(1)), int(m_short.group(2))
        if not (1 <= m <= 12 and 1 <= g <= 31):
            continue
        if (g, m) in {(25, 26), (26, 27), (27, 28), (20, 26), (20, 27)}:
            continue
        dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome)
        if dt:
            short_candidates.append(dt)

    if short_candidates:
        return min(short_candidates).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return None


def get_card_context(element, page_url: str = "") -> tuple[str, str]:
    """Restituisce (card_text, broad_text) dando priorità alla singola card TSU."""
    own_text = " ".join(element.get_text(" ", strip=True).split())
    card_parts: list[str] = [own_text]
    broad_parts: list[str] = [own_text]

    for sib in (element.find_previous_sibling(), element.find_next_sibling()):
        if sib and hasattr(sib, "get_text"):
            txt = " ".join(sib.get_text(" ", strip=True).split())
            if txt and len(txt) < 350:
                card_parts.append(txt)
                broad_parts.append(txt)

    parents = element.find_parents(["article", "li", "tr", "div"])
    for container in parents[:4]:
        c_txt = " ".join(container.get_text(" ", strip=True).split())
        if len(card_
