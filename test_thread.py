from urllib.request import urlopen, Request
import re

url = "https://arch.b4k.dev/v/thread/743694707/"
req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
html = urlopen(req, timeout=30).read().decode("utf-8", errors="replace")

text = re.sub(r"<[^>]+>", " ", html)
text = re.sub(r"\s+", " ", text).lower()

terms = ["football", "soccer", "fifa", "messi", "ronaldo", "argentina", "spain", "world cup", "penalty", "var"]
for t in terms:
    print(f"{t}: {'YES' if t in text else 'no'}")

# Also show a snippet around "riggi"
idx = text.find("riggi")
if idx >= 0:
    print(f"\nContext around 'riggi': ...{text[max(0,idx-100):idx+100]}...")
