import os
import time

import niquests
from patchright.sync_api import sync_playwright

# starting from -10 to handle the case where the first page might be behind a captcha
# TODO: 19 google result pages are currently hardcoded, maybe check last page result if they still change?
URLS_FILE = "urls.txt"
M4A_URLS_FILE = "urls_m4a.txt"
OUTPUT_DIR = "soundgasm"
GOOGLE_PAGE_START = -10
GOOGLE_PAGE_END = 200
GOOGLE_PAGE_STEP = 10
USER_PATH = "https://soundgasm.net/u/alekirser/"


# -----------------------------
# file helpers
# -----------------------------


def load_lines(path: str) -> list:
    """Load lines from a file."""
    if not os.path.exists(path):
        return []

    with open(path, "r", encoding="utf-8") as file:
        return [line.strip() for line in file if line.strip()]


def save_lines(path: str, items: list) -> None:
    """Save lines to a file."""
    with open(path, "w", encoding="utf-8") as file:
        for item in items:
            file.write(f"{item}\n")


# -----------------------------
# crawling
# -----------------------------


def wait_for_captcha(page) -> None:
    """Wait until the captcha is gone."""
    while True:
        content = page.content()

        if (
            "In order to continue, please enable javascript on your web browser."
            in content
        ):
            print("Captcha detected. Please solve it in the browser window.")
            time.sleep(5)
            continue

        return


def collect_soundgasm_urls() -> list:
    """Collect soundgasm page urls from google."""
    saved_urls = load_lines(URLS_FILE)
    if saved_urls:
        return saved_urls

    found_urls = set()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        page = browser.new_page()

        for start in range(GOOGLE_PAGE_START, GOOGLE_PAGE_END, GOOGLE_PAGE_STEP):
            if start >= 0:
                print(f"Processing page {start // 10 + 1}...")

            # TODO: currently hardcoded user search
            google_url = (
                "https://www.google.com/search"
                f"?q=site%3Asoundgasm.net%2Fu%2Falekirser%2F&start={start}"
            )

            page.goto(google_url)
            wait_for_captcha(page)

            for link in page.query_selector_all("a"):
                href = link.get_attribute("href")
                if href and href.startswith(USER_PATH):
                    print(href)
                    found_urls.add(href)

            print()

        browser.close()

    urls = sorted(found_urls)
    save_lines(URLS_FILE, urls)
    return urls


# -----------------------------
# m4a extraction
# -----------------------------


def extract_m4a_url(page_url: str) -> str | None:
    """Extract the m4a url from a soundgasm page."""
    content = niquests.get(page_url).text

    for line in content.splitlines():
        if "m4a: " in line:
            return line.split("m4a: ", 1)[1].replace('"', "").strip()

    return None


def collect_m4a_entries(soundgasm_urls: list) -> list:
    """Collect page and m4a url pairs."""
    saved_m4a_urls = load_lines(M4A_URLS_FILE)
    if saved_m4a_urls:
        return [{"page_url": "", "m4a_url": url} for url in saved_m4a_urls]

    entries = []
    seen = set()

    for index, page_url in enumerate(soundgasm_urls, start=1):
        m4a_url = extract_m4a_url(page_url)
        if not m4a_url or m4a_url in seen:
            continue

        print(f"[{index}/{len(soundgasm_urls)}]: {m4a_url}")
        entries.append({"page_url": page_url, "m4a_url": m4a_url})
        seen.add(m4a_url)

    print()

    save_lines(M4A_URLS_FILE, [entry["m4a_url"] for entry in entries])
    return entries


# -----------------------------
# download
# -----------------------------


def get_artist_name(page_url: str) -> str:
    """Get the artist name from a soundgasm page url."""
    parts = page_url.rstrip("/").split("/")
    if len(parts) >= 5:
        return parts[4]
    return "unknown"


def download_file(url: str, output_path: str) -> None:
    """Download a file to disk."""
    response = niquests.get(url, stream=True)

    with open(output_path, "wb") as file:
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                file.write(chunk)


def download_m4a_files(entries: list) -> None:
    """Download all m4a files."""
    for index, entry in enumerate(entries, start=1):
        m4a_url = entry["m4a_url"]
        page_url = entry["page_url"]

        filename = m4a_url.split("/")[-1]
        artist = get_artist_name(page_url) if page_url else "unknown"

        output_path = os.path.join(OUTPUT_DIR, artist, filename)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        print(f"[{index}/{len(entries)}]: Downloading {filename}...")

        if os.path.exists(output_path):
            print(f"SKIP {filename}")
            continue

        try:
            print(f"DOWN {filename}...")
            download_file(m4a_url, output_path)
        except Exception as error:
            print(f"Failed to download {m4a_url}: {error}")

        print()


# -----------------------------
# main
# -----------------------------


def main() -> None:
    """Run the script."""
    soundgasm_urls = collect_soundgasm_urls()
    print(f"Total URLs found: {len(soundgasm_urls)}")

    # TODO: should be done while on browser page instead
    m4a_entries = collect_m4a_entries(soundgasm_urls)
    print(f"Total m4a URLs found: {len(m4a_entries)}")

    download_m4a_files(m4a_entries)


if __name__ == "__main__":
    main()
