import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

OUTPUT_PATH = Path("events.json")

SOURCES = [
    {
        "source": "Teatro San Carlo",
        "city": "Foligno",
        "venueName": "Teatro San Carlo — Foligno",
        "url": "[https://www.teatrosancarlofoligno.it/](https://www.teatrosancarlofoligno.it/)",
    },
    {
        "source": "Teatro Lyrick",
        "city": "Assisi",
        "venueName": "Teatro Lyrick — Assisi",
        "url": "[https://www.teatrolyrick.com/](https://www.teatrolyrick.com/)",
    },
    {
        "source": "Politeama Clarici",
        "city": "Foligno",
        "venueName": "Politeama Clarici — Foligno",
        "url": "[https://www.cinemaclarici.it/](https://www.cinemaclarici.it/)",
    },
    {
        "source": "Teatro di Bevagna",
        "city": "Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "url": "[https://teatrotortibevagna.it/](https://teatrotortibevagna.it/)",
    },
    {
        "source": "Teatro Stabile dell'Umbria",
        "city": "Umbria",
        "venueName": "Circuito TSU — Umbria",
        "url": "[https://teatrostabile.umbria.it/calendario/](https://teatrostabile.umbria.it/calendario/)",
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
        "bookingURL": "[https://www.teatrosancarlofoligno.it/](https://www.teatrosancarlofoligno.it/)",
    },
    {
        "id": "lyrick-salemme-2026",
        "title": "...e fuori nevica!",
        "subtitle": "Stagione Teatrale 2026 / 2027",
        "source": "Teatro Lyrick",
        "venueName": "Teatro Lyrick — Assisi",
        "date": "2026-11-27T21:15:00Z",
        "bookingURL": "[https://www.teatrolyrick.com/](https://www.teatrolyrick.com/)",
    },
    {
        "id": "clarici-prossimamente-2026",
        "title": "Programmazione Sale Clarici",
        "subtitle": "Politeama e Supercinema",
        "source": "Politeama Clarici",
        "venueName": "Politeama Clarici — Foligno",
        "date": "2026-12-03T17:30:00Z",
        "bookingURL": "[https://www.cinemaclarici.it/](https://www.cinemaclarici.it/)",
    },
    {
        "id": "bevagna-torti-2026",
        "title": "Stagione Teatrale 26/27",
        "subtitle": "Teatro Francesco Torti",
        "source": "Teatro di Bevagna",
        "venueName": "Teatro Francesco Torti — Bevagna",
        "date": "2027-02-07T18:00:00Z",
        "bookingURL": "[https://teatrotortibevagna.it/](https://teatrotortibevagna.it/)",
    },
    {
        "id": "tsu-bubaro-2026",
        "title": "Bùbaro dei Bùbari",
        "subtitle": "Circuito Teatro Stabile dell'Umbria",
        "source": "Teatro Stabile dell'Umbria",
        "venueName": "Circuito TSU — Umbria",
        "date": "2026-12-01T21:00:00Z",
        "bookingURL": "[https://teatrostabile.umbria.it/calendario/](https://teatrostabile.umbria.it/calendario/)",
    },
]


def make_id(source_name: str, title: str) -> str:
    digest = hashlib.sha1(f"{source_name}:{title}".encode("utf-8")).hexdigest()[:10]
    return f"{digest}"


def parse_candidates_from_html(html: str, src: dict) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    found = []
    seen_titles = set()

    for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
        text = " ".join(heading.get_text(" ", strip=True).split())
        if len(text) < 4 or len(text) > 90:
            continue
        lower = text.lower()
        if any(skip in lower for skip in ["cookie", "privacy", "menu", "contatti", "biglietteria", "cerca"]):
            continue
        if text in seen_titles:
            continue
        seen_titles.add(text)

        found.append(
            {
                "id": make_id(src["source"], text),
                "title": text,
                "subtitle": f"Aggiornato da {src['source']}",
                "source": src["source"],
                "venueName": src["venueName"],
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT21:00:00Z"),
                "bookingURL": src["url"],
            }
        )
        if len(found) >= 8:
            break

    return found


def load_existing_events() -> list[dict]:
    if OUTPUT_PATH.exists():
        try:
            data = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                return data
        except Exception:
            pass
    return FALLBACK_EVENTS


def main() -> None:
    existing = load_existing_events()
    by_source_existing: dict[str, list[dict]] = {}
    for item in existing:
        by_source_existing.setdefault(item.get("source", ""), []).append(item)

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    }
    collected: list[dict] = []

    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        for src in SOURCES:
            parsed: list[dict] = []
            try:
                resp = client.get(src["url"])
                if resp.status_code == 200:
                    parsed = parse_candidates_from_html(resp.text, src)
            except Exception:
                parsed = []

            if parsed:
                collected.extend(parsed)
            else:
                collected.extend(by_source_existing.get(src["source"], []))

    if not collected:
        collected = FALLBACK_EVENTS

    OUTPUT_PATH.write_text(
        json.dumps(collected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Scritti {len(collected)} eventi in {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
    