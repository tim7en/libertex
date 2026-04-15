"""
Extract stock symbols from Libertex platform (hybrid approach).

Opens a real browser window so you can:
  1. Pass Cloudflare challenge manually
  2. Log in (credentials auto-filled from .env)
  3. Navigate to stocks page & click "Show more" etc.
  4. Press ENTER in the terminal when the table is fully loaded

The script then parses all stock links from the page.

Usage:
    python extract_symbols.py                        # Print to terminal
    python extract_symbols.py --output symbols.csv   # Save as CSV
    python extract_symbols.py --output symbols.json  # Save as JSON
"""

import argparse
import json
import csv
import os
import re
import sys
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

LOGIN = os.getenv("LOGIN")
PASSWORD = os.getenv("PASSWORD")
BASE_URL = "https://libertex.fxclub.org"
STOCK_URL = f"{BASE_URL}/products/stock/?ungrouped=1"

if not LOGIN or not PASSWORD:
    print("ERROR: LOGIN and PASSWORD must be set in .env file")
    sys.exit(1)


def wait_for_user(prompt):
    """Pause and wait for user to press ENTER."""
    print(f"\n>>> {prompt}")
    print(">>> Press ENTER in this terminal when ready...")
    input()


def try_autofill_login(page):
    """Try to auto-fill login credentials if form is visible."""
    for sel in ['input[name="login"]', 'input[type="email"]', 'input[name="email"]',
                'input[name="username"]', 'input[placeholder*="mail"]']:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1000):
                el.fill(LOGIN)
                print(f"  Auto-filled email into: {sel}")
                break
        except Exception:
            continue

    for sel in ['input[type="password"]', 'input[name="password"]']:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1000):
                el.fill(PASSWORD)
                print(f"  Auto-filled password into: {sel}")
                break
        except Exception:
            continue


def extract_symbols_from_page(page):
    """Extract stock symbol data from all links on the page."""
    symbols = []

    # Strategy 1: Find all links matching /products/stock/SYMBOL/
    links = page.eval_on_selector_all(
        'a[href*="/products/stock/"]',
        """elements => elements.map(el => {
            const href = el.getAttribute('href') || '';
            const match = href.match(/\\/products\\/stock\\/([A-Za-z0-9_.]+)/);
            return {
                symbol: match ? match[1] : null,
                text: el.textContent.trim(),
                href: href
            };
        }).filter(item => item.symbol)"""
    )

    if links:
        seen = set()
        for item in links:
            sym = item["symbol"].upper()
            if sym not in seen:
                seen.add(sym)
                # Clean up the display name (remove extra whitespace)
                name = " ".join(item["text"].split())
                symbols.append({
                    "symbol": sym,
                    "name": name,
                    "url": item["href"],
                })

    # Strategy 2: Also scan for links in iframes (if any)
    if not symbols:
        try:
            for frame in page.frames:
                frame_links = frame.eval_on_selector_all(
                    'a[href*="/products/stock/"]',
                    """elements => elements.map(el => {
                        const href = el.getAttribute('href') || '';
                        const match = href.match(/\\/products\\/stock\\/([A-Za-z0-9_.]+)/);
                        return {
                            symbol: match ? match[1] : null,
                            text: el.textContent.trim(),
                            href: href
                        };
                    }).filter(item => item.symbol)"""
                )
                if frame_links:
                    seen = set()
                    for item in frame_links:
                        sym = item["symbol"].upper()
                        if sym not in seen:
                            seen.add(sym)
                            name = " ".join(item["text"].split())
                            symbols.append({"symbol": sym, "name": name, "url": item["href"]})
        except Exception:
            pass

    # Strategy 3: Parse raw HTML as fallback
    if not symbols:
        html = page.content()
        pattern = r'/products/stock/([A-Za-z0-9_.]+)/?'
        matches = set(re.findall(pattern, html))
        for sym in sorted(matches):
            sym_upper = sym.upper()
            symbols.append({"symbol": sym_upper, "name": "", "url": f"/products/stock/{sym}/"})

    return symbols


def deduplicate_symbols(symbols):
    """Remove duplicates, keep entry with longest name."""
    seen = {}
    for s in symbols:
        key = s["symbol"]
        if key not in seen or len(s.get("name", "")) > len(seen[key].get("name", "")):
            seen[key] = s
    return sorted(seen.values(), key=lambda x: x["symbol"])


def output_symbols(symbols, output_path=None):
    """Output symbols to terminal, CSV, or JSON."""
    if not symbols:
        print("\nNo symbols found!")
        return

    print(f"\n{'='*60}")
    print(f"  Found {len(symbols)} unique symbols")
    print(f"{'='*60}\n")

    if output_path is None:
        print(f"{'#':<5} {'Symbol':<20} {'Name'}")
        print("-" * 70)
        for i, s in enumerate(symbols, 1):
            print(f"{i:<5} {s['symbol']:<20} {s.get('name', '')[:50]}")

    elif output_path.endswith(".csv"):
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["symbol", "name", "url"])
            writer.writeheader()
            writer.writerows(symbols)
        print(f"Saved to {output_path}")

    elif output_path.endswith(".json"):
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(symbols, f, indent=2, ensure_ascii=False)
        print(f"Saved to {output_path}")

    else:
        print(f"Unknown format: {output_path}. Use .csv or .json")


def main():
    parser = argparse.ArgumentParser(description="Extract stock symbols from Libertex (hybrid)")
    parser.add_argument("--output", "-o", help="Output file (.csv or .json)")
    args = parser.parse_args()

    print("=" * 60)
    print("  Libertex Stock Symbol Extractor (Hybrid Mode)")
    print("=" * 60)
    print(f"  Target: {STOCK_URL}")
    print(f"  Login:  {LOGIN}")
    print()

    with sync_playwright() as pw:
        # Launch a VISIBLE browser the user can interact with
        browser = pw.chromium.launch(headless=False, slow_mo=100)
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        page = context.new_page()

        # --- Step 1: Navigate to Libertex ---
        print("[Step 1] Opening Libertex...")
        try:
            page.goto(BASE_URL, timeout=30000, wait_until="domcontentloaded")
        except Exception as e:
            print(f"  Initial load error (may be Cloudflare): {e}")

        wait_for_user(
            "A browser window opened. Complete the Cloudflare check if needed.\n"
            "    Once the Libertex homepage loads, press ENTER here."
        )

        # --- Step 2: Auto-fill login ---
        print("[Step 2] Looking for login form...")
        current_url = page.url
        print(f"  Current URL: {current_url}")

        # Try to find and click login link
        for sel in ['a:has-text("Log in")', 'a:has-text("Login")', 'a[href*="login"]',
                     'button:has-text("Log in")', '.login-link']:
            try:
                el = page.locator(sel).first
                if el.is_visible(timeout=1500):
                    print(f"  Clicking login link: {sel}")
                    el.click()
                    page.wait_for_load_state("domcontentloaded", timeout=10000)
                    break
            except Exception:
                continue

        try_autofill_login(page)

        wait_for_user(
            "Credentials have been auto-filled (if the form was found).\n"
            "    Complete login manually if needed (CAPTCHA, 2FA, etc.).\n"
            "    Once you are LOGGED IN, press ENTER here."
        )

        # --- Step 3: Navigate to stock page ---
        print(f"[Step 3] Navigating to: {STOCK_URL}")
        try:
            page.goto(STOCK_URL, timeout=30000, wait_until="domcontentloaded")
        except Exception as e:
            print(f"  Navigation error: {e}")

        wait_for_user(
            "The stock listing page should be loading.\n"
            "    Click 'Show more' or scroll to load ALL stocks.\n"
            "    Once the FULL table/list is visible, press ENTER here."
        )

        # --- Step 4: Extract symbols ---
        print("[Step 4] Extracting symbols from page...")
        symbols = extract_symbols_from_page(page)
        symbols = deduplicate_symbols(symbols)

        # Save debug HTML
        debug_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_page.html")
        with open(debug_path, "w", encoding="utf-8") as f:
            f.write(page.content())
        print(f"  Debug HTML saved to: {debug_path}")

        # If first attempt got nothing, let user try again
        if not symbols:
            print("\n  No symbols found yet!")
            wait_for_user(
                "No stock links found. The page may still be loading.\n"
                "    Make sure you can see stock names/links on the page.\n"
                "    Try scrolling or clicking 'Show more', then press ENTER."
            )
            symbols = extract_symbols_from_page(page)
            symbols = deduplicate_symbols(symbols)

        # Output results
        output_symbols(symbols, args.output)

        # Keep browser open briefly so user can verify
        if symbols:
            wait_for_user("Done! Press ENTER to close the browser.")

        browser.close()


if __name__ == "__main__":
    main()
