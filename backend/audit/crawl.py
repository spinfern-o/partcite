import requests
from bs4 import BeautifulSoup

def normalize(url):
    url = url.strip()
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    return url

def fetch_html(url):
    response = requests.get(url)
    response.raise_for_status()
    return response.text


def snapshot(start_urls, fetch=fetch_html):
    pages = []
    unreachable = []
    for url in start_urls:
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
        title = soup.title.get_text(strip=True) if soup.title else ""
        pages.append({"url": url, "title": title})
        print(soup.prettify())
    error = None
    if pages:
        error = None
    else:
        error = "couldn't read this site"
    

    return {"pages": pages, "unreachable": unreachable, "error": error}

    

