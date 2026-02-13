import urllib.request
import xml.etree.ElementTree as ET


def fetch_recent_post_links(naver_id: str, limit=3):
    if not naver_id:
        return []
    url = f"https://rss.blog.naver.com/{naver_id}.xml"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        xml_text = resp.read().decode("utf-8", errors="ignore")

    root = ET.fromstring(xml_text)
    out = []
    for item in root.findall(".//item")[: max(0, limit)]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if link:
            out.append({"title": title, "url": link})
    return out
