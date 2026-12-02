import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

OUTPUT_PATH = Path("events.json")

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
        "date": "2026-12-18T21:00:00Z",
        "bookingURL": "https://www.teatrosancarlofoligno.it/",
    },
    {
        "id": "clarici-prossimamente-2026",
        "title": "Programmazione Sale Clarici",
        "subtitle": "Teatro Politeama Clarici",
        "source": "Teatro Politeama Clarici",
        "venueName": "Teatro Politeama Clarici — Foligno",
        "date": "2026-12-10T21:00:00Z",
        "bookingURL": "https://www.cinemaclarici.it/",
    },
    {
        "id": "bevagna-torti-2027",
        "title": "Stagione Teatrale 26/27",
        "subtitle": "Teatro Francesco Torti",
        "source": "Teatro di Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "date": "2027-02-07T18:00:00Z",
        "bookingURL": "https://teatrotortibevagna.it/",
    },
    {
        "id": "morlacchi-stagione-2026",
        "title": "Stagione Teatrale Morlacchi",
        "subtitle": "Teatro Morlacchi",
        "source": "Teatro Morlacchi",
        "venueName": "Teatro Morlacchi — Perugia",
        "date": "2026-12-15T21:00:00Z",
        "bookingURL": "https://teatrostabile.umbria.it/teatro/teatro-morlacchi/",
    },
    {
        "id": "brecht-stagione-2026",
        "title": "Stagione Teatrale Bertolt Brecht",
        "subtitle": "Teatro Bertolt Brecht",
        "source": "Teatro Bertolt Brecht",
        "venueName": "Teatro Bertolt Brecht — Perugia",
        "date": "2026-12-12T21:00:00Z",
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


def make_id(source_name: str, title: str, iso_date: str) -> str:
    return hashlib.sha1(f"{source_name}:{title}:{iso_date}".encode("utf-8")).hexdigest()[:10]


PAST_MARKERS = (
    "eventi passati",
    "spettacoli passati",
    "archivio",
    "già andato in scena",
    "gia andato in scena",
    "concluso",
)


def has_past_marker(text: str) -> bool:
    low = " ".join(text.lower().split())
    return any(marker in low for marker in PAST_MARKERS)


def extract_future_iso_date(context_text: str, now_utc: datetime) -> str | None:
    text = " ".join(context_text.lower().split())
    # Normalizza mesi abbreviati con punto, es. "dic." -> "dic"
    text = re.sub(
        r"\b(gen|feb|mar|apr|mag|giu|lug|ago|set|sett|ott|nov|dic)\.",
        r"\1",
        text,
    )
    start_of_today = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    candidate_dt: datetime | None = None

    # 1. Formato gg/mm/aaaa o gg-mm-aaaa o gg.mm.aaaa
    m_num = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b", text)
    if m_num:
        g, m, a = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))
        if 1 <= m <= 12:
            try:
                candidate_dt = datetime(a, m, g, 21, 0, 0, tzinfo=timezone.utc)
            except ValueError:
                candidate_dt = None

    # 2. Formato testuale italiano con o senza intervallo iniziale (es. "18 dicembre 2026", "15-17 gennaio")
    if candidate_dt is None:
        m_it = re.search(
            r"\b(\d{1,2})(?:\s*(?:-|–|/|e)\s*\d{1,2})?\s+"
            r"(gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|giugno|giu|luglio|lug|agosto|ago|settembre|sett|set|ottobre|ott|novembre|nov|dicembre|dic)"
            r"(?:\s+(\d{4}))?\b",
            text,
        )
        if m_it:
            g = int(m_it.group(1))
            mese = MESI_IT[m_it.group(2)]
            if m_it.group(3):
                anno = int(m_it.group(3))
            else:
                # Se il mese è prima del mese attuale (es. siamo a dicembre e leggiamo gennaio), è l'anno prossimo
                anno = now_utc.year if mese >= now_utc.month else now_utc.year + 1
            try:
                dt = datetime(anno, mese, g, 21, 0, 0, tzinfo=timezone.utc)
                if dt >= start_of_today:
                    candidate_dt = dt
            except ValueError:
                candidate_dt = None

    # 3. Formato breve gg.mm o gg/mm (es. "09.12"), evitando codici stagione tipo "26-27" o "26/27"
    if candidate_dt is None:
        for m_short in re.finditer(r"\b(\d{1,2})[./](\d{1,2})\b", text):
            g, m = int(m_short.group(1)), int(m_short.group(2))
            if not (1 <= m <= 12 and 1 <= g <= 31):
                continue
            if g in (25, 26, 27, 28) and m in (26, 27, 28, 29):
                continue
            anno = now_utc.year if m >= now_utc.month else now_utc.year + 1
            try:
                dt = datetime(anno, m, g, 21, 0, 0, tzinfo=timezone.utc)
                if dt >= start_of_today:
                    candidate_dt = dt
                    break
            except ValueError:
                continue

    # 4. Formato tipo "gennaio | 22, 23 ore 21:00" (mese prima del giorno)
    if candidate_dt is None:
        m_month_first = re.search(
            r"\b(gennaio|gen|febbraio|feb|marzo|mar|aprile|apr|maggio|mag|giugno|giu|luglio|lug|agosto|ago|settembre|sett|set|ottobre|ott|novembre|nov|dicembre|dic)\b[^0-9]{0,20}\b(\d{1,2})\b",
            text,
        )
        if m_month_first:
            mese = MESI_IT[m_month_first.group(1)]
            g = int(m_month_first.group(2))
            anno = now_utc.year if mese >= now_utc.month else now_utc.year + 1
            try:
                dt = datetime(anno, mese, g, 21, 0, 0, tzinfo=timezone.utc)
                if dt < start_of_today:
                    dt = datetime(anno + 1, mese, g, 21, 0, 0, tzinfo=timezone.utc)
                candidate_dt = dt
            except ValueError:
                candidate_dt = None

    if candidate_dt is None or candidate_dt < start_of_today:
        return None

    return candidate_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def get_context_text(element) -> str:
    parts: list[str] = [element.get_text(" ", strip=True)]

    for sib in (element.find_previous_sibling(), element.find_next_sibling()):
        if sib and hasattr(sib, "get_text"):
            txt = " ".join(sib.get_text(" ", strip=True).split())
            if txt and len(txt) < 250:
                parts.append(txt)

    container = element.find_parent(["article", "li", "tr", "div", "section"])
    if container:
        # Cerca eventuale <time> o brevi frammenti con numeri/mesi dentro la card
        for sub in container.find_all(["time", "span", "p", "small"], limit=12):
            s_txt = " ".join(sub.get_text(" ", strip=True).split())
            if 2 <= len(s_txt) <= 120 and any(ch.isdigit() for ch in s_txt):
                parts.append(s_txt)

        c_txt = " ".join(container.get_text(" ", strip=True).split())
        if len(c_txt) < 900:
            parts.append(c_txt)

    return " ".join(parts)

def parse_candidates_from_html(html: str, src: dict, now_utc: datetime, page_url: str = "") -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    found: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    seen_titles: set[tuple[str, str]] = set()
    seen_nodes: set[tuple[int, str]] = set()

    skip_words = [
        "cookie", "privacy", "menu", "contatti", "biglietteria", "biglietti",
        "cerca", "newsletter", "stagione", "chi siamo",
        "what's on", "teatro di domenica", "teatro di classe",
        "acquista", "scopri", "abbonamenti", "abbonati", "informazioni",
        "il programma", "produzioni", "calendario", "teatri",
        "sostienici", "il teatro", "direzione", "professionisti", "volontari",
        "la storia", "associazione", "prenota", "articoli", "musica", "extra",
        "videomapping", "spettacoli partecipativi", "spettacoli itineranti",
        "oggi", "botteghino", "orari", "indirizzo", "info:", "iscriviti",
        "facebook", "instagram", "youtube", "sketch", "ticketone", "ticket italia",
        "foligno", "assisi", "perugia", "spoleto", "bevagna",
        "prosa", "musical", "ballad opera", "prima della prima",
        "occasioni culturali", "fuori abbonamento", "ribaltamenti",
        "contro la gravità", "32 spettacoli", "tutti da vivere",
        "a breve in vendita", "biglietti online", "dove le storie prendono vita",
        "vivi la magia del teatro", "un luogo dove l'arte", "un luogo dove l’arte",
        "vuoi rimanere aggiornato", "biglietti in vendita sui circuiti",
        "prossimi spettacoli", "giochi spettacolo", "photo gallery",
        "la platea del teatro", "eventi passati", "editoriale",
        "accessibilità", "accessibilita", "centro coreografico nazionale",
        "la veronal", "vicoquartomazzini",
        "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
        "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
        "video di presentazione",
        "mm contemporary dance company",
        "teatro caio melisso",
        "auditorium san domenico",
        "teatro politeama clarici",
        "teatro nuovo gian carlo menotti",
        "teatro francesco torti",
        "teatro morlacchi",
        "teatro bertolt brecht",
        "teatro san carlo",
        "teatro lyrick",
    ]

    credit_prefixes = (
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

    default_url = page_url or (src.get("urls")[0] if src.get("urls") else src.get("url", ""))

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

        title = " ".join(el.get_text(" ", strip=True).split())
        title = re.sub(r"-\s+", "", title).strip()

        if len(title) < 5 or len(title) > 85:
            continue

        if "@" in title or "+39" in title or re.fullmatch(r"[\d\s./:-]+", title):
            continue

        lower_title = " ".join(title.lower().split())
        if (
            lower_title.startswith(("in ", "ore "))
            or lower_title.startswith(credit_prefixes)
            or lower_title.endswith((" in", " di", " del", " della", " con", " per"))
        ):
            continue

        if any(word in lower_title for word in skip_words):
            continue

        node_key = (id(el.parent), lower_title)
        if node_key in seen_nodes:
            continue
        seen_nodes.add(node_key)

        context = get_context_text(el)
        if has_past_marker(context) or has_past_marker(title):
            continue

        iso_date = extract_future_iso_date(context, now_utc)
        if not iso_date:
            if el.name in ("h1", "h2", "h3", "h4"):
                iso_date = (
                    (now_utc + timedelta(days=14))
                    .replace(hour=21, minute=0, second=0, microsecond=0)
                    .strftime("%Y-%m-%dT%H:%M:%SZ")
                )
            else:
                continue

        resolved_source = src["source"]
        resolved_venue = src["venueName"]

        if "foligno-26-27" in default_url:
            combined_text = f"{title} {context}".lower()
            has_clarici = "clarici" in combined_text
            has_san_domenico = "san domenico" in combined_text or "auditorium" in combined_text

            if has_clarici and not has_san_domenico:
                resolved_source = "Teatro Politeama Clarici"
                resolved_venue = "Teatro Politeama Clarici — Foligno"
            elif has_san_domenico and not has_clarici:
                resolved_source = "Auditorium San Domenico"
                resolved_venue = "Auditorium San Domenico — Foligno"
            else:
                if src["source"] == "Auditorium San Domenico":
                    continue

        elif "spoleto" in default_url:
            combined_text = f"{title} {context}".lower()
            has_menotti = "menotti" in combined_text
            has_melisso = "melisso" in combined_text or "fendi" in combined_text

            if has_menotti and not has_melisso:
                resolved_source = "Teatro Nuovo Gian Carlo Menotti"
                resolved_venue = "Teatro Nuovo Gian Carlo Menotti — Spoleto"
            elif has_melisso and not has_menotti:
                resolved_source = "Teatro Caio Melisso"
                resolved_venue = "Teatro Caio Melisso – Carla Fendi — Spoleto"
            else:
                if src["source"] == "Teatro Caio Melisso":
                    continue

        # Deduplica solo all'interno dello STESSO teatro (`resolved_source`),
        # così lo stesso spettacolo in due teatri diversi viene preservato.
        norm_title = re.sub(r"[^a-z0-9]+", "", lower_title)
        title_key = (resolved_source, norm_title)
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)

        key = (resolved_source, title, iso_date)
        if key in seen_keys:
            continue
        seen_keys.add(key)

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

def load_existing_events() -> list[dict]:
    if OUTPUT_PATH.exists():
        try:
            data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    existing = load_existing_events()
    by_source_existing: dict[str, list[dict]] = {}
    for item in existing:
        if isinstance(item, dict) and item.get("source"):
            by_source_existing.setdefault(item["source"], []).append(item)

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

            deduped: list[dict] = []
            seen_ids: set[str] = set()
            for item in parsed_all:
                ev_id = item.get("id", "")
                if ev_id and ev_id not in seen_ids:
                    seen_ids.add(ev_id)
                    deduped.append(item)

            if deduped:
                collected.extend(deduped)
            else:
                kept_existing = [
                    ev for ev in by_source_existing.get(src["source"], [])
                    if str(ev.get("date", "")) >= now_utc.strftime("%Y-%m-%dT00:00:00Z")
                ]
                collected.extend(kept_existing)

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
