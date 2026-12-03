"""One public-page structural diagnostic. No event extraction or raw HTML persistence."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

ROBOTS = "https://www.forexfactory.com/robots.txt"
PAGE = "https://www.forexfactory.com/calendar?month=jan.2023"
AGENT = "ALGIN-Structure-Diagnostic/1.0"
LIMIT = 4_000_000

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def get(url):
    try:
        with build_opener(NoRedirect()).open(Request(url, headers={"User-Agent": AGENT,
                "Accept": "text/plain" if url == ROBOTS else "text/html"}), timeout=20) as res:
            b = res.read(LIMIT + 1)
            report = {"http_status": res.status, "content_type": res.headers.get_content_type(),
                      "bytes_received": len(b)}
            if len(b) > LIMIT:
                report["result"] = "SIZE_LIMIT"
                return report, None
            return report, b
    except HTTPError as e:
        return {"http_status": e.code, "result": "HTTP_STOP"}, None
    except (URLError, OSError, TimeoutError):
        return {"result": "NETWORK_STOP"}, None

def allowed(report, body):
    if report.get("http_status") != 200 or body is None or report.get("content_type") != "text/plain":
        return False
    try:
        txt = body.decode("utf-8-sig")
    except UnicodeError:
        return False
    if not any(line.split(":", 1)[0].strip().lower() == "user-agent" for line in txt.splitlines()):
        return False
    rules = RobotFileParser(ROBOTS)
    rules.parse(txt.splitlines())
    return rules.can_fetch(AGENT, PAGE)

class Structure(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.classes = Counter()
        self.attributes = Counter()
        self.tags = Counter()
        self.more_markers = 0
    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        d = dict(attrs)
        relevant = [c for c in (d.get("class") or "").split()
                    if c.startswith("calendar__") or c.startswith("calendar-")]
        self.classes.update(relevant)
        if relevant:
            self.attributes.update(k for k,v in attrs if k.startswith("data-") or k in ("datetime", "href", "id"))
        if any("more" in c.lower() for c in relevant):
            self.more_markers += 1

def inspect(body):
    p = Structure()
    p.feed(body.decode("utf-8", errors="replace"))
    return {"calendar_classes": dict(p.classes), "calendar_attribute_names": dict(p.attributes),
            "table_count": p.tags["table"], "script_count": p.tags["script"],
            "more_class_markers": p.more_markers, "calendar_row_count": p.classes["calendar__row"]}

def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out", type=Path, required=True)
    args = a.parse_args()
    r, b = get(ROBOTS)
    result = {"robots": r, "calendar_requested": False, "raw_html_saved": False,
              "economic_data_extracted": False, "result": "ROBOTS_NOT_CONFIRMED_OR_DISALLOWED"}
    if allowed(r,b):
        result["calendar_requested"] = True
        meta, html = get(PAGE)
        result["calendar"] = meta
        result["result"] = "CALENDAR_ACCESS_STOP"
        if html is not None and meta.get("http_status") == 200 and meta.get("content_type") == "text/html":
            structure = inspect(html)
            result["structure"] = structure
            result["result"] = ("STRUCTURE_OBSERVED" if structure["calendar_row_count"]
                                else "NO_CALENDAR_ROWS_OBSERVED")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, sort_keys=True, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
