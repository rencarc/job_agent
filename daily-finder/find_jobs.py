"""Find recent jobs and write a clickable Markdown shortlist (Python 3.11+)."""
import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
JOBTECH = "https://jobsearch.api.jobtechdev.se/search"
REQUIRED = re.compile(r"\b(required|mandatory|must|fluent|flytande|obehindrat|krävs|krav|måste)\b", re.I)
OPTIONAL = re.compile(r"preferred|meriterande|not required|not mandatory|not necessary|no requirement|inget krav|inte ett krav|krävs inte|\b(or|eller)\b", re.I)
LANGUAGE = re.compile(r"\b(swedish|svenska)\b", re.I)
LICENCE = re.compile(r"körkort|driving licen[cs]e|driver['’]s licen[cs]e", re.I)


def fetch(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "job-agent-daily-finder"})
    with urlopen(request, timeout=12) as response:
        return json.load(response)


def parse_date(value):
    if not value or len(value) < 11:
        return None
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=ZoneInfo("Europe/Stockholm"))


def url_key(value):
    url = urlsplit(value)
    if url.scheme != "https" or not url.netloc:
        return ""
    return url.netloc.lower() + url.path.rstrip("/")


def read_jobtech(terms, start, read=fetch):
    rows = []
    statuses = []
    for term in terms:
        try:
            for offset in range(0, 100, 25):
                query = urlencode({
                    "q": term, "limit": 25, "offset": offset,
                    "published-after": start.strftime("%Y-%m-%dT%H:%M:%S"),
                })
                hits = read(f"{JOBTECH}?{query}")["hits"]
                rows.extend(hits)
                if len(hits) < 25:
                    break
            else:
                statuses.append(f"JobTech [{term}]: reached 100-result limit.")
        except (OSError, ValueError, KeyError) as error:
            statuses.append(f"JobTech [{term}]: {error}")
            if not rows:
                break
    return rows, statuses


def shortlist(rows, settings, now, applied):
    start = now - timedelta(hours=settings["hours"])
    wanted = [term.casefold() for term in settings["keywords"]]
    regions = [place.casefold() for place in settings["regions"]]
    seen = set(applied)
    results = []
    for row in rows:
        title = row.get("headline") or ""
        address = row.get("workplace_address") or {}
        location = ", ".join(dict.fromkeys(address[key] for key in ("municipality", "region", "country") if address.get(key)))
        description = (row.get("description") or {}).get("text") or ""
        published = parse_date(row.get("publication_date"))
        deadline = parse_date(row.get("application_deadline"))
        if not published or not start <= published <= now or row.get("removed") or (deadline and deadline < now):
            continue
        if regions and not any(region in location.casefold() for region in regions):
            continue
        matches = [term for term in wanted if term in title.casefold()]
        if not matches:
            continue
        clauses = re.split(r"[.!?;\n]+", description)
        if any(REQUIRED.search(clause) and not OPTIONAL.search(clause)
               and (LANGUAGE.search(clause) or LICENCE.search(clause)) for clause in clauses):
            continue
        posting = row.get("webpage_url") or ""
        apply = (row.get("application_details") or {}).get("url") or ""
        identities = {url_key(posting), url_key(apply)} - {""}
        if not identities or identities & seen:
            continue
        seen.update(identities)
        employer = (row.get("employer") or {}).get("name") or ""
        results.append((published, title, employer, location, apply if url_key(apply) else posting, matches))
    return sorted(results, key=lambda row: row[0], reverse=True)


def md_text(value):
    return " ".join(value.split()).replace("[", "\\[").replace("]", "\\]").replace("<", "&lt;")


def render(rows, errors, start, now, history_loaded):
    local = ZoneInfo("Europe/Stockholm")
    output = [f"# New jobs · {now.astimezone(local):%Y-%m-%d %H:%M %Z}", "",
              f"Publication window starts {start.astimezone(local):%Y-%m-%d %H:%M %Z}. Dates are from Platsbanken.",
              f"Matches: {len(rows)}. Applied-link history: {'loaded' if history_loaded else 'unavailable'}.",
              ""]
    for date, title, employer, location, link, terms in rows:
        link = link.replace(" ", "%20").replace("<", "%3C").replace(">", "%3E").replace("\n", "")
        output.append(f"- [{md_text(title)}](<{link}>) · {md_text(employer)} · {md_text(location)} · "
                      f"{date.astimezone(local):%Y-%m-%d %H:%M} · {md_text(', '.join(terms))}")
    if errors:
        output.extend(["", "## Incomplete source coverage", "", *["- " + md_text(error) for error in errors]])
    return "\n".join(output) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "settings.json")
    parser.add_argument("--applied", type=Path, help="Local text file with one previously applied URL per line")
    parser.add_argument("--output", type=Path, default=ROOT / "latest.md")
    args = parser.parse_args()
    settings = json.loads(args.config.read_text(encoding="utf-8-sig"))
    if (type(settings.get("hours")) is not int or not 1 <= settings["hours"] <= 168
            or any(not isinstance(settings.get(key), list) or
                   any(not isinstance(item, str) or not item.strip() for item in settings[key])
                   for key in ("keywords", "regions")) or not settings["keywords"]):
        parser.error("Provide hours (1–168), one or more keywords, and a regions list.")
    applied = {url_key(line.strip()) for line in args.applied.read_text(encoding="utf-8-sig").splitlines()} if args.applied else set()
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=settings["hours"])
    rows, errors = read_jobtech(settings["keywords"], start)
    report = render(shortlist(rows, settings, now, applied), errors, start, now, args.applied is not None)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(report, encoding="utf-8")
    temporary.replace(args.output)
    print(args.output)
    return 2 if errors and not rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
