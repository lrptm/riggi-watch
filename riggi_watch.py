import json
import os
import re
import time
from datetime import datetime, timezone, timedelta
from urllib.request import urlopen, Request
from xml.sax.saxutils import escape as xml_escape

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(SCRIPT_DIR, "seen.json")
RSS_FILE = os.path.join(SCRIPT_DIR, "riggi_feed.xml")

FOOTBALL_TERMS = [
    "football", "soccer", "fifa", "efootball",
    "messi", "ronaldo", "mbappe", "haaland", "neymar",
    "argentina", "spain", "world cup", "euros", "copa america",
    "penalty", "referee", "ballon", "clasico",
]

HIGH_CONFIDENCE_TERMS = [
    "riggi",
    "football", "soccer", "fifa", "efootball",
    "messi", "ronaldo", "mbappe", "world cup", "euros",
    "copa america", "ballon", "clasico",
]

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"seen": []}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

def fetch_url(url):
    req = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; RiggiWatch/1.0)"
    })
    try:
        with urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        print(f"Failed to fetch {url}: {e}")
        return ""

def search_riggi():
    url = "https://arch.b4k.dev/v/search/text/riggi/"
    html = fetch_url(url)
    if not html:
        return []

    thread_nos = set()
    for match in re.finditer(r'/v/thread/(\d+)/', html):
        thread_nos.add(int(match.group(1)))

    return list(thread_nos)

def fetch_thread(thread_no):
    url = f"https://arch.b4k.dev/v/thread/{thread_no}/"
    html = fetch_url(url)
    if not html:
        return None

    subject = ""
    subject_match = re.search(r'class="subject"[^>]*>(.*?)</span>', html, re.DOTALL)
    if subject_match:
        subject = re.sub(r'<[^>]+>', '', subject_match.group(1)).strip()

    text = re.sub(r'<[^>]+>', ' ', html)
    text = re.sub(r'\s+', ' ', text)

    thread_time = None
    date_match = re.search(r'Date\s*End.*?(\d{4}-\d{2}-\d{2})', html)
    if not date_match:
        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html)
    if date_match:
        try:
            thread_time = datetime.strptime(date_match.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            pass

    if not thread_time:
        ts_match = re.search(r'data-date="(\d+)"', html)
        if ts_match:
            thread_time = datetime.fromtimestamp(int(ts_match.group(1)), tz=timezone.utc)

    return {
        "no": thread_no,
        "subject": subject,
        "text": text,
        "time": thread_time,
        "url": f"https://boards.4chan.org/v/thread/{thread_no}/",
    }

def is_football_thread(thread):
    all_text = thread["subject"] + " " + thread["text"]
    all_text_lower = all_text.lower()
    matches = []
    has_high_confidence = False
    for term in FOOTBALL_TERMS:
        if term.strip().lower() in all_text_lower:
            matches.append(term.strip())
            if term.strip().lower() in [t.lower() for t in HIGH_CONFIDENCE_TERMS]:
                has_high_confidence = True
    if len(matches) >= 3 or has_high_confidence:
        return matches
    return []

def check():
    state = load_state()
    seen = set(state.get("seen", []))
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    print("Searching arch.b4k.dev for 'riggi'...")
    thread_nos = search_riggi()
    print(f"Found {len(thread_nos)} threads mentioning 'riggi'")

    new_threads = []
    for no in thread_nos:
        if no in seen:
            continue

        print(f"  Checking thread {no}...")
        thread = fetch_thread(no)
        if not thread:
            continue

        if thread["time"] and thread["time"] < cutoff:
            print(f"    SKIPPED: older than 7 days ({thread['time'].strftime('%Y-%m-%d')})")
            seen.add(no)
            continue

        matches = is_football_thread(thread)
        seen.add(no)

        if matches:
            new_threads.append({
                "id": no,
                "title": thread["subject"] or f"Thread {no}",
                "url": thread["url"],
                "time": int(time.time()),
                "preview": thread["text"][:500] if thread["text"] else "",
                "matched": ", ".join(matches),
            })
            print(f"    FOOTBALL: matched {matches}")
        else:
            print(f"    SKIPPED: no football context")

    if new_threads:
        save_state({"seen": list(seen)})

    generate_rss(new_threads)
    return new_threads

def generate_rss(new_threads):
    existing = ""
    if os.path.exists(RSS_FILE):
        with open(RSS_FILE, "r") as f:
            existing = f.read()

    now = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    items = []

    for t in new_threads:
        pub_date = datetime.fromtimestamp(t["time"], tz=timezone.utc).strftime(
            "%a, %d %b %Y %H:%M:%S +0000"
        )
        desc = xml_escape(t["preview"][:500]) if t["preview"] else "Football-related Riggi thread"
        items.append(f"""    <item>
      <title>{xml_escape(t["title"])}</title>
      <link>{xml_escape(t["url"])}</link>
      <guid isPermaLink="true">{xml_escape(t["url"])}</guid>
      <pubDate>{pub_date}</pubDate>
      <description>{desc}</description>
    </item>""")

    if not new_threads:
        if existing:
            return
        items.append(f"""    <item>
      <title>No threads yet</title>
      <link>https://arch.b4k.dev/v/search/text/riggi/</link>
      <guid>riggi-watch-start</guid>
      <pubDate>{now}</pubDate>
      <description>No football-related Riggi threads found yet.</description>
    </item>""")

    all_items = "\n".join(items)
    repo_url = "https://raw.githubusercontent.com/lrptm/riggi-watch/main/riggi_feed.xml"

    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>Football Riggi Threads on /v/</title>
    <link>https://arch.b4k.dev/v/search/text/riggi/</link>
    <description>Football-related threads mentioning 'Riggi' on 4chan /v/, checked every 30 minutes</description>
    <language>en-us</language>
    <lastBuildDate>{now}</lastBuildDate>
    <atom:link href="{repo_url}" rel="self" type="application/rss+xml"/>
{all_items}
  </channel>
</rss>"""

    with open(RSS_FILE, "w") as f:
        f.write(feed)

if __name__ == "__main__":
    try:
        new = check()
        if new:
            print(f"\nFound {len(new)} football-related Riggi thread(s):")
            for t in new:
                print(f"  {t['title']} - {t['url']}")
        else:
            print("\nNo new football-related Riggi threads found.")
    except Exception as e:
        print(f"Error: {e}")
