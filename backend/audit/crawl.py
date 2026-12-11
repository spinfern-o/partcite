import hashlib
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse, urljoin
import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent.parent

def normalize(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    return url

def get_company_folder_name(url):
    domain = urlparse(url).netloc
    return domain.replace("www.", "")


def fetch_html(url):
    response = requests.get(url)
    response.raise_for_status()
    return response.text

def extract_passages(soup, page_id):
    for tag in soup(['script', 'style', 'noscript']):
        tag.decompose()
    passages=[]

    for i, element in enumerate(soup.find_all(['p', 'h1', 'h2', 'h3', 'li'])):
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

def snapshot(start_urls, fetch=fetch_html, hop=0):
    pages = []
    unreachable = []
    for index, url in enumerate(start_urls, start=1):
        url = normalize(url)
        try:
            html = fetch(url)
        except requests.exceptions.HTTPError as e:
            unreachable.append({"url": url, "reason": e.response.status_code})
            continue
        except requests.exceptions.RequestException as e:
            unreachable.append({"url": url, "reason": "timeout or connection error"})
            continue
        
        soup = BeautifulSoup(html, 'html.parser')

        page_id = f"page_{index:03d}"
        title = soup.title.get_text(strip=True) if soup.title else ""
        passages = extract_passages(soup, page_id)
        links = extract_links(soup, url)
        content_hash = compute_hash(passages)

        pages.append({
            "id": page_id,
            "url": url,
            "title": title,
            "fetched_on": date.today().isoformat(),
            "hop": hop,
            "passages": passages,
            "links": links,
            "hash": content_hash
        })

    if pages:
        company_name = get_company_folder_name(pages[0]["url"])
        output_dir = BASE_DIR/"data"/company_name

        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir/"pages.json"

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(pages, f, indent=4, ensure_ascii=False)
        
    error = None if pages else "couldn't read this site"
    return {"pages": pages, "unreachable": unreachable, "error": error}

    

