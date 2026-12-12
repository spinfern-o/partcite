import hashlib
import json
from collections import deque
from datetime import date
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag
import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent

def normalize(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    url = urldefrag(url).url  # page#reviews is the same page as page
    if urlparse(url).path == '':
        url += '/'
    return url

def get_company_folder_name(url):
    domain = urlparse(url).netloc
    return domain.removeprefix("www.")


def fetch_html(url):
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    if get_company_folder_name(response.url) != get_company_folder_name(url):
        raise ValueError("redirected to another domain")
    if "text/html" not in response.headers.get("Content-Type", ""):
        raise ValueError("not an html page")
    return response.text

def extract_passages(soup, page_id):
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    passages=[]

    for element in soup.find_all(['p', 'h1', 'h2', 'h3', 'li']):
        text = element.get_text(" ", strip=True)
        if text:
            passages.append({
                "id":  f"{page_id}_p{len(passages)}",
                "text": text
            })
    return passages

def extract_links(soup, base_url):
    links=[]
    for a in soup.find_all('a', href=True):
        href = a['href'].strip()
        if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            continue
        full_url=urljoin(base_url, href)
        anchor=a.get_text(" ", strip=True)
        links.append({
            "to_url": full_url,
            "anchor": anchor
        })
    return links

def compute_hash(passages):
    combined_text = "\n".join(p["text"] for p in passages)
    return hashlib.sha256(combined_text.encode('utf-8')).hexdigest()

def snapshot(start_urls, max_pages=40, max_hops=3, fetch=fetch_html):
    pages = []
    unreachable = []
    start_urls = [normalize(u) for u in start_urls]
    site = get_company_folder_name(start_urls[0]) if start_urls else ""

    # breadth-first: every hop-1 page is fetched before any hop-2 page
    queue = deque((url, 0) for url in start_urls)
    seen = set(start_urls)

    while queue and len(pages) < max_pages:
        url, hop = queue.popleft()
        try:
            html = fetch(url)
        except requests.exceptions.HTTPError as e:
            unreachable.append({"url": url, "reason": e.response.status_code})
            continue
        except requests.exceptions.RequestException:
            unreachable.append({"url": url, "reason": "timeout or connection error"})
            continue
        except ValueError as e:
            unreachable.append({"url": url, "reason": str(e)})
            continue

        soup = BeautifulSoup(html, 'html.parser')

        page_id = f"page_{len(pages) + 1:03d}"
        title = soup.title.get_text(strip=True) if soup.title else ""
        passages = extract_passages(soup, page_id)
        if not passages:
            unreachable.append({"url": url, "reason": "no text"})
            continue
        links = extract_links(soup, url)

        pages.append({
            "id": page_id,
            "url": url,
            "title": title,
            "fetched_on": date.today().isoformat(),
            "hop": hop,
            "passages": passages,
            "links": links,
            "hash": compute_hash(passages)
        })

        if hop < max_hops:
            for link in links:
                next_url = normalize(link["to_url"])
                if next_url.startswith("http") and get_company_folder_name(next_url) == site and next_url not in seen:
                    seen.add(next_url)
                    queue.append((next_url, hop + 1))

    if pages:
        company_name = get_company_folder_name(pages[0]["url"])
        output_dir = BASE_DIR/"data"/company_name

        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir/"pages.json"

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(pages, f, indent=4, ensure_ascii=False)
        
    error = None if pages else "couldn't read this site"
    return {"pages": pages, "unreachable": unreachable, "error": error}
