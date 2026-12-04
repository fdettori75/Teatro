import hashlib
import json
import re
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

OUTPUT_PATH = Path("events.json")
ROME_TZ = ZoneInfo("Europe/Rome")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

MESI_IT = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4,
    "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
    "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
    "gen": 1, "feb": 2, "mar": 3, "apr": 4, "mag": 5,
    "giu": 6, "lug": 7, "ago": 8, "set": 9, "ott": 10, "nov": 11, "dic": 12
}


@dataclass
class Event:
    id: str
    title: str
    subtitle: str
    source: str
    venueName: str
    date: str  # ISO UTC
    bookingURL: str


def make_id(source: str, title: str, date: str) -> str:
    raw = f"{source}:{title}:{date}".lower().strip()
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def parse_italian_date_time(text: str, ref_year: int = 2026) -> Optional[str]:
    """Estrae giorno, mese e ora (es. '28 novembre ore 21:00' o '17 Gennaio 2027 - 17:00')."""
    clean = text.lower().strip()
    
    # Cerca anno esplicito se presente
    year_match = re.search(r"\b(202\d)\b", clean)
    year = int(year_match.group(1)) if year_match else ref_year

    # Cerca ora
    hour, minute = 19, 0  # default
    time_match = re.search(r"(?:ore\s*|-|\b)(\d{1,2})[:.](\d{2})", clean)
    if time_match:
        h, m = int(time_match.group(1)), int(time_match.group(2))
        if 0 <= h <= 23 and 0 <= m <= 59:
            hour, minute = h, m

    # Cerca giorno e mese
    date_match = re.search(r"(\d{1,2})\s+([a-z]+)", clean)
    if date_match:
        day = int(date_match.group(1))
        month = MESI_IT.get(date_match.group(2))
        if month and 1 <= day <= 31:
            try:
                dt = datetime(year, month, day, hour, minute, 0, tzinfo=ROME_TZ)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                return None
    return None


# ==========================================
# ARCHITETTURA A PROVIDER
# ==========================================
class TheaterProvider(ABC):
    @abstractmethod
    def fetch_events(self) -> List[Event]:
        pass


# 1. TEATRO SAN CARLO
class SanCarloProvider(TheaterProvider):
    def __init__(self):
        self.url = "https://www.teatrosancarlofoligno.it/stagioni/2026-27/"
        self.source = "Teatro San Carlo"
        self.venue = "Teatro San Carlo — Foligno"

    def fetch_events(self) -> List[Event]:
        resp = httpx.get(self.url, headers=HEADERS, timeout=15.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        events = []
        
        for card in soup.select(".em-event, .show-grid-item"):
            date_el = card.select_one(".show-date")
            title_el = card.select_one("h2, h3")
            
            if date_el and title_el:
                iso_date = parse_italian_date_time(date_el.get_text(strip=True))
                title = title_el.get_text(strip=True)
                
                if iso_date and len(title) >= 3:
                    ev_id = make_id(self.source, title, iso_date)
                    events.append(
                        Event(
                            id=ev_id,
                            title=title,
                            subtitle="Stagione 26/27",
                            source=self.source,
                            venueName=self.venue,
                            date=iso_date,
                            bookingURL=self.url,
                        )
                    )
        return events


# 2. CIRCUITO TSU (Morlacchi, Clarici, Menotti, Bevagna TSU)
class TSUProvider(TheaterProvider):
    def __init__(self, url: str, default_source: str, default_venue: str, city: str):
        self.url = url
        self.default_source = default_source
        self.default_venue = default_venue
        self.city = city

    def fetch_events(self) -> List[Event]:
        resp = httpx.get(self.url, headers=HEADERS, timeout=15.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        events = []
        
        for card in soup.select(".ellipse-card"):
            title_el = card.select_one("h3.h3")
            date_el = card.select_one(".ellipse-card__date")
            caption_el = card.select_one(".ellipse-card__caption pre")
            
            if title_el and date_el:
                title = title_el.get_text(strip=True)
                # Combina data e caption per avere contesto
                full_text = f"{date_el.get_text()} {card.get_text()}"
                iso_date = parse_italian_date_time(full_text)
                
                # Risoluzione dinamica venue se specificata nella card
                venue = self.default_venue
                source = self.default_source
                if caption_el:
                    cap = caption_el.get_text(strip=True)
                    if "Clarici" in cap:
                        venue = "Teatro Politeama Clarici — Foligno"
                        source = "Teatro Politeama Clarici"
                    elif "San Domenico" in cap or "Auditorium" in cap:
                        venue = "Auditorium San Domenico — Foligno"
                        source = "Auditorium San Domenico"
                    elif "Menotti" in cap:
                        venue = "Teatro Nuovo Gian Carlo Menotti — Spoleto"
                        source = "Teatro Nuovo Gian Carlo Menotti"
                    elif "Melisso" in cap:
                        venue = "Teatro Caio Melisso – Carla Fendi — Spoleto"
                        source = "Teatro Caio Melisso"

                if iso_date and len(title) >= 3:
                    ev_id = make_id(source, title, iso_date)
                    events.append(
                        Event(
                            id=ev_id,
                            title=title,
                            subtitle=f"Stagione TSU {self.city}",
                            source=source,
                            venueName=venue,
                            date=iso_date,
                            bookingURL=self.url,
                        )
                    )
        return events


# 3. TEATRO LYRICK
class LyrickProvider(TheaterProvider):
    def __init__(self):
        self.url = "https://www.teatrolyrick.com/"
        self.source = "Teatro Lyrick"
        self.venue = "Teatro Lyrick — Assisi"

    def fetch_events(self) -> List[Event]:
        resp = httpx.get(self.url, headers=HEADERS, timeout=15.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        events = []
        
        for card in soup.select(".ly-show-card"):
            title_el = card.select_one(".ly-card-title")
            date_el = card.select_one(".ly-card-date")
            
            if title_el and date_el:
                title = title_el.get_text(strip=True)
                iso_date = parse_italian_date_time(date_el.get_text(strip=True))
                
                if iso_date and len(title) >= 3:
                    ev_id = make_id(self.source, title, iso_date)
                    events.append(
                        Event(
                            id=ev_id,
                            title=title,
                            subtitle="Stagione Lyrick",
                            source=self.source,
                            venueName=self.venue,
                            date=iso_date,
                            bookingURL=self.url,
                        )
                    )
        return events


# 4. TEATRO BERTOLT BRECHT
class BrechtProvider(TheaterProvider):
    def __init__(self):
        self.url = "https://www.teatrobrecht.it/"
        self.source = "Teatro Bertolt Brecht"
        self.venue = "Teatro Bertolt Brecht — Perugia"

    def fetch_events(self) -> List[Event]:
        resp = httpx.get(self.url, headers=HEADERS, timeout=15.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        events = []
        
        for card in soup.select(".ipost"):
            date_el = card.select_one("time.datetime")
            # Prende il testo successivo o forte
            title_el = card.find(["strong", "h3", "h4", "a"])
            
            if date_el and title_el:
                iso_date = parse_italian_date_time(date_el.get_text(strip=True), ref_year=2027)
                title = title_el.get_text(strip=True)
                
                if iso_date and len(title) >= 3:
                    ev_id = make_id(self.source, title, iso_date)
                    events.append(
                        Event(
                            id=ev_id,
                            title=title,
                            subtitle="Stagione Brecht",
                            source=self.source,
                            venueName=self.venue,
                            date=iso_date,
                            bookingURL=self.url,
                        )
                    )
        return events


# 5. TEATRO TORTI BEVAGNA (Indipendente)
class TortiBevagnaProvider(TheaterProvider):
    def __init__(self):
        self.url = "https://teatrotortibevagna.it"
        self.source = "Teatro di Bevagna"
        self.venue = "Teatro Francesco Torti — Bevagna"

    def fetch_events(self) -> List[Event]:
        resp = httpx.get(self.url, headers=HEADERS, timeout=15.0)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        events = []
        
        for box in soup.select(".testoc"):
            strong_el = box.select_one("strong")
            if strong_el and "ore" in strong_el.get_text().lower():
                iso_date = parse_italian_date_time(strong_el.get_text(strip=True))
                
                # Cerca il titolo nei div adiacenti o successivi
                # Sul sito Torti i titoli sono in verde/maiuscolo vicino alla data
                parent = box.find_parent("div")
                if parent:
                    # Prendi tutto il testo del blocco, pulisci la data
                    full = parent.get_text(" ", strip=True)
                    # Rimuovi la data
                    title = re.sub(r"\d{1,2}\s+[a-z]+\s+ore\s+\d{2}:\d{2}", "", full, flags=re.IGNORECASE).strip()
                    # Prendi la prima riga utile come titolo
                    title_clean = title.split("\n")[0].split("di ")[0].strip()
                    
                    if iso_date and len(title_clean) >= 3:
                        ev_id = make_id(self.source, title_clean, iso_date)
                        events.append(
                            Event(
                                id=ev_id,
                                title=title_clean,
                                subtitle="Stagione Torti",
                                source=self.source,
                                venueName=self.venue,
                                date=iso_date,
                                bookingURL=self.url,
                            )
                        )
        return events


# ==========================================
# PIPELINE DI ESECUZIONE
# ==========================================
def main():
    providers: List[TheaterProvider] = [
        SanCarloProvider(),
        LyrickProvider(),
        BrechtProvider(),
        TortiBevagnaProvider(),
        TSUProvider(
            url="https://www.teatrostabile.umbria.it/citta-tsu/perugia-stagione-26-27/",
            default_source="Teatro Morlacchi",
            default_venue="Teatro Morlacchi — Perugia",
            city="Perugia"
        ),
        TSUProvider(
            url="https://www.teatrostabile.umbria.it/citta-tsu/foligno-26-27/",
            default_source="Teatro Politeama Clarici",
            default_venue="Teatro Politeama Clarici — Foligno",
            city="Foligno"
        ),
        TSUProvider(
            url="https://www.teatrostabile.umbria.it/citta-tsu/spoleto-26-27/",
            default_source="Teatro Nuovo Gian Carlo Menotti",
            default_venue="Teatro Nuovo Gian Carlo Menotti — Spoleto",
            city="Spoleto"
        ),
        TSUProvider(
            url="https://www.teatrostabile.umbria.it/citta-tsu/bevagna-2026-2027/",
            default_source="Teatro di Bevagna",
            default_venue="Teatro Francesco Torti — Bevagna",
            city="Bevagna"
        ),
    ]

    collected: List[Event] = []

    for provider in providers:
        name = provider.__class__.__name__
        src = getattr(provider, 'source', getattr(provider, 'default_source', ''))
        try:
            print(f"[*] Scraping {name} ({src})...")
            evs = provider.fetch_events()
            print(f"    -> Estratti {len(evs)} eventi.")
            collected.extend(evs)
        except Exception as exc:
            print(f"    -> [ERRORE] {exc}")

    # Deduplicazione per ID e ordinamento cronologico
    unique_events = {e.id: e for e in collected}.values()
    sorted_events = sorted(unique_events, key=lambda x: x.date)

    output_data = [asdict(e) for e in sorted_events]
    OUTPUT_PATH.write_text(
        json.dumps(output_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"\n[SUCCESS] File '{OUTPUT_PATH}' generato con {len(sorted_events)} eventi totali!")


if __name__ == "__main__":
    main()
