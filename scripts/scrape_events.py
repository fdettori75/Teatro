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

WEEKDAYS_RE = (
    r"(lunedi|lunedì|lun|martedi|martedì|mar|mercoledi|mercoledì|mer|"
    r"giovedi|giovedì|gio|venerdi|venerdì|ven|sabato|sab|domenica|dom)"
)

SKIP_EXACT = {
    "cookie", "privacy", "menu", "contatti", "biglietteria", "biglietti",
    "cerca", "newsletter", "stagione", "stagione teatrale", "stagione musicale",
    "chi siamo", "what's on", "teatro di domenica", "teatro di classe",
    "acquista", "scopri", "scopri di più", "scopri di piu",
    "scopri le formule di abbonamento", "abbonamenti", "abbonati",
    "informazioni", "altre informazioni", "info per disabili",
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


def make_id(source_name: str, title: str, iso_date: str) -> str:
    return hashlib.sha1(f"{source_name}:{title}:{iso_date}".encode("utf-8")).hexdigest()[:10]


def clean_title_text(raw: str) -> str:
    text = re.sub(r"([A-Za-zÀ-ÖØ-öø-ÿ]{2,})-\s+([a-zà-öø-ÿ]{2,})", r"\1\2", raw)
    text = re.sub(r"^\s*-\s+", "", text)
    text = " ".join(text.split()).strip()
    if text.isupper() and len(text) > 4:
        return text.title()
    return text


def extract_time_hm(text: str, default_hm: tuple[int, int] = (20, 0)) -> tuple[int, int]:
    m_pref = re.search(r"(?:\bore\b|\balle\b|\bh\.?)\s*(\d{1,2})[:.,](\d{2})", text, re.IGNORECASE)
    if m_pref:
        h = _to_int(m_pref.group(1))
        m = _to_int(m_pref.group(2))
        if h is not None and m is not None and 0 <= h <= 23 and 0 <= m <= 59:
            return h, m

    m_colon = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if m_colon:
        h = _to_int(m_colon.group(1))
        m = _to_int(m_colon.group(2))
        if h is not None and m is not None:
            return h, m

    return default_hm


def _build_rome_dt(year: int, month: int, day: int, hour: int, minute: int) -> datetime | None:
    try:
        return datetime(year, month, day, hour, minute, 0, tzinfo=ROME_TZ)
    except ValueError:
        return None


def _resolve_season_short_dt(
    day: int,
    month: int,
    hour: int,
    minute: int,
    now_rome: datetime,
    start_of_today_rome: datetime,
) -> datetime | None:
    if now_rome.month >= 8:
        year = now_rome.year if month >= 8 else now_rome.year + 1
    else:
        year = now_rome.year if month <= 7 else now_rome.year - 1

    dt = _build_rome_dt(year, month, day, hour, minute)
    return dt if (dt and dt >= start_of_today_rome) else None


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


def extract_future_iso_date(context_text: str, now_utc: datetime) -> str | None:
    text = " ".join(context_text.lower().split())
    text = re.sub(rf"\b{MONTH_RE}\.", lambda m: m.group(1), text)
    text = re.sub(rf"\b{WEEKDAYS_RE}\.", lambda m: m.group(1), text)
    text = re.sub(r"\b(\d{1,2})\s*([./-])\s*(\d{1,2})\b", r"\1\2\3", text)

    now_rome = now_utc.astimezone(ROME_TZ)
    start_of_today_rome = now_rome.replace(hour=0, minute=0, second=0, microsecond=0)
    hour, minute = extract_time_hm(text)

    explicit_candidates: list[datetime] = []

    for m_iso in re.finditer(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", text):
        a = _to_int(m_iso.group(1))
        m = _to_int(m_iso.group(2))
        g = _to_int(m_iso.group(3))
        if a is not None and m is not None and g is not None and 1 <= m <= 12:
            dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome, explicit_year=a)
            if dt:
                explicit_candidates.append(dt)

    for m_num in re.finditer(r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b", text):
        g = _to_int(m_num.group(1))
        m = _to_int(m_num.group(2))
        a = _to_int(m_num.group(3))
        if g is not None and m is not None and a is not None and 1 <= m <= 12:
            dt = _resolve_future_rome_dt(g, m, hour, minute, now_rome, start_of_today_rome, explicit_year=a)
            if dt:
                explicit_candidates.append(dt)

    for m_it in re.finditer(
        rf"(?:\b{WEEKDAYS_RE}\s+)?\b(\d{{1,2}})(?:\s*(?:-|–|—|/|e|al|alla)\s*(?:\b{WEEKDAYS_RE}\s+)?\d{{1,2}})?\s+{MONTH_RE}(?:\s+(20\d{{2}}))?\b",
        text,
    ):
        g = _to_int(m_it.group(1))
        mese_key = m_it.group(2)
        exp_year = _to_int(m_it.group(3)) if m_it.group(3) else None
        if g is not None and mese_key in MESI_IT:
            dt = _resolve_future_rome_dt(g, MESI_IT[mese_key], hour, minute, now_rome, start_of_today_rome, explicit_year=exp_year)
            if dt:
                explicit_candidates.append(dt)

    for m_mf in re.finditer(rf"\b{MONTH_RE}\b\s*[:|]?\s*([0-9,\s–—/ore.]+)", text):
        mese_key = m_mf.group(1)
        if mese_key not in MESI_IT:
            continue
        days_part = re.split(r"\bore\b", m_mf.group(2), maxsplit=1)[0][:50]
        for d_str in re.findall(r"\b(\d{1,2})\b", days_part):
            g = _to_int(d_str)
            if g is not None:
                dt = _resolve_future_rome_dt(g, MESI_IT[mese_key], hour, minute, now_rome, start_of_today_rome)
                if dt:
                    explicit_candidates.append(dt)

    if explicit_candidates:
        return min(explicit_candidates).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    short_candidates: list[datetime] = []
    for m_short in re.finditer(r"\b(\d{1,2})[./](\d{1,2})\b", text):
        g = _to_int(m_short.group(1))
        m = _to_int(m_short.group(2))
        if g is None or m is None or not (1 <= m <= 12 and 1 <= g <= 31):
            continue
        if (g, m) in {(25, 26), (26, 27), (27, 28), (20, 26), (20, 27)}:
            continue
        dt = _resolve_season_short_dt(g, m, hour, minute, now_rome, start_of_today_rome)
        if dt and dt.date() != now_rome.date():
            short_candidates.append(dt)

    if short_candidates:
        return min(short_candidates).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return None


def _parse_xy_from_style(style: str) -> tuple[float | None, float | None]:
    if not style:
        return None, None
    m_top = re.search(r"\btop\s*:\s*([+-]?\d+(?:\.\d+)?)px", style, re.IGNORECASE)
    m_left = re.search(r"\bleft\s*:\s*([+-]?\d+(?:\.\d+)?)px", style, re.IGNORECASE)
    top_val = float(m_top.group(1)) if m_top else None
    left_val = float(m_left.group(1)) if m_left else None
    return top_val, left_val


def parse_bevagna_canvas_html(html: str, src: dict, now_utc: datetime, page_url: str) -> list[dict]:
    """Parser dedicato per pagine con blocchi posizionati in assoluto (es. teatrotortibevagna.it)."""
    soup = BeautifulSoup(html, "html.parser")
    date_blocks: list[tuple[float, float, str]] = []
    title_blocks: list[tuple[float, float, str]] = []

    for node in soup.find_all(["div", "p", "h1", "h2", "h3", "h4", "strong"]):
        if node.find_parent(["header", "nav", "footer"]):
            continue
        # Evita contenitori troppo grandi
        txt = " ".join(node.get_text(" ", strip=True).split())
        if not txt or len(txt) > 140:
            continue

        # Cerca top/left su questo nodo o su un antenato posizionato in assoluto
        top_val: float | None = None
        left_val: float | None = None
        curr = node
        for _ in range(5):
            if not curr or not getattr(curr, "get", None):
                break
            st = curr.get("style") or ""
            t_try, l_try = _parse_xy_from_style(st)
            if t_try is not None and l_try is not None:
                top_val, left_val = t_try, l_try
                break
            curr = curr.parent

        if top_val is None or left_val is None:
            continue

        if extract_future_iso_date(txt, now_utc) or re.search(rf"\b\d{{1,2}}\s+{MONTH_RE}\b", txt.lower()):
            date_blocks.append((top_val, left_val, txt))
            continue

        cleaned = clean_title_text(txt)
        if is_valid_title(cleaned):
            title_blocks.append((top_val, left_val, cleaned))

    found: list[dict] = []
    seen_titles: set[str] = set()

    for t_top, t_left, title in title_blocks:
        norm_key = re.sub(r"[^a-z0-9]+", "", title.lower())
        if norm_key in seen_titles:
            continue

        # Cerca blocco data nella stessa colonna (stesso left entro ~180px) e sopra o leggermente sotto il titolo
        best_date_txt: str | None = None
        best_dist = float("inf")
        for d_top, d_left, d_txt in date_blocks:
            if abs(d_left - t_left) <= 200 and -260 <= (d_top - t_top) <= 80:
                dist = abs(d_left - t_left) * 1.5 + abs(d_top - t_top)
                if dist < best_dist:
                    best_dist = dist
                    best_date_txt = d_txt

        if not best_date_txt:
            continue

        iso_date = extract_future_iso_date(best_date_txt, now_utc)
        if not iso_date:
            continue

        seen_titles.add(norm_key)
        found.append(
            {
                "id": make_id(src["source"], title, iso_date),
                "title": title,
                "subtitle": f"Aggiornato da {src['source']}",
                "source": src["source"],
                "venueName": src["venueName"],
                "date": iso_date,
                "bookingURL": page_url,
            }
        )

    found.sort(key=lambda item: item["date"])
    return found


def get_card_context(element, page_url: str = "") -> tuple[str, str, str]:
    own_text = " ".join(element.get_text(" ", strip=True).split())
    href = (element.get("href") or "") if hasattr(element, "get") else ""
    card_parts: list[str] = [own_text, href]
    broad_parts: list[str] = [own_text, href]
    venue_parts: list[str] = [own_text, href]

    is_tsu = "teatrostabile.umbria.it" in page_url
    is_bevagna = "teatrotortibevagna.it" in page_url
    max_parents = 10 if is_tsu else 7
    max_broad = 4000 if is_tsu else (3500 if is_bevagna else 2400)

    for sib in (element.find_previous_sibling(), element.find_next_sibling()):
        if sib and hasattr(sib, "get_text"):
            txt = " ".join(sib.get_text(" ", strip=True).split())
            if txt and len(txt) < 600:
                card_parts.append(txt)
                broad_parts.append(txt)
                venue_parts.append(txt)

    parents = element.find_parents(["article", "li", "tr", "section", "div"])
    for container in parents[:max_parents]:
        c_txt = " ".join(container.get_text(" ", strip=True).split())
        if len(card_parts) <= 2 and 10 <= len(c_txt) <= 1600:
            card_parts.append(c_txt)
        if len(c_txt) < max_broad:
            broad_parts.append(c_txt)
        if len(c_txt) < 5500:
            venue_parts.append(c_txt)

    return " ".join(card_parts), " ".join(broad_parts), " ".join(venue_parts)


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


def resolve_venue_for_tsu(default_url: str, venue_hint_text: str, src: dict) -> tuple[str, str]:
    lower_text = venue_hint_text.lower()

    if "foligno-26-27" in default_url:
        has_clarici = "clarici" in lower_text
        has_san_domenico = "san domenico" in lower_text or "auditorium" in lower_text
        if has_clarici and not has_san_domenico:
            return "Teatro Politeama Clarici", "Teatro Politeama Clarici — Foligno"
        if has_san_domenico and not has_clarici:
            return "Auditorium San Domenico", "Auditorium San Domenico — Foligno"
        return src["source"], src["venueName"]

    if "spoleto" in default_url:
        has_menotti = "menotti" in lower_text
        has_melisso = "melisso" in lower_text or "fendi" in lower_text
        if has_menotti and not has_melisso:
            return "Teatro Nuovo Gian Carlo Menotti", "Teatro Nuovo Gian Carlo Menotti — Spoleto"
        if has_melisso and not has_menotti:
            return "Teatro Caio Melisso", "Teatro Caio Melisso – Carla Fendi — Spoleto"
        return src["source"], src["venueName"]

    return src["source"], src["venueName"]


def parse_candidates_from_html(html: str, src: dict, now_utc: datetime, page_url: str = "") -> list[dict]:
    default_url = page_url or (src.get("urls")[0] if src.get("urls") else src.get("url", ""))

    if "teatrotortibevagna.it" in default_url:
        canvas_items = parse_bevagna_canvas_html(html, src, now_utc, default_url)
        if canvas_items:
            return canvas_items

    soup = BeautifulSoup(html, "html.parser")
    found: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    seen_titles: set[tuple[str, str]] = set()
    seen_nodes: set[tuple[int, str]] = set()
    per_date_count: dict[tuple[str, str], int] = {}

    for el in soup.find_all(["h1", "h2", "h3", "h4", "a", "strong"]):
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

        title = clean_title_text(el.get_text(" ", strip=True))
        if not is_valid_title(title):
            continue

        lower_title = " ".join(title.lower().split())
        node_key = (id(el.parent), lower_title)
        if node_key in seen_nodes:
            continue
        seen_nodes.add(node_key)

        card_text, broad_text, venue_hint_text = get_card_context(el, default_url)

        if "foligno-26-27" in default_url or "spoleto" in default_url:
            resolved_source, resolved_venue = resolve_venue_for_tsu(default_url, venue_hint_text, src)
        else:
            resolved_source, resolved_venue = src["source"], src["venueName"]

        iso_date = extract_future_iso_date(card_text, now_utc) or extract_future_iso_date(broad_text, now_utc)
        if not iso_date:
            continue

        date_bucket = (resolved_source, iso_date)
        if per_date_count.get(date_bucket, 0) >= 1 and title.isupper() and len(title.split()) <= 3:
            continue
        if per_date_count.get(date_bucket, 0) >= 5:
            continue

        norm_title = re.sub(r"[^a-z0-9]+", "", lower_title)
        title_key = (resolved_source, norm_title)
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)

        key = (resolved_source, title, iso_date)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        per_date_count[date_bucket] = per_date_count.get(date_bucket, 0) + 1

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
