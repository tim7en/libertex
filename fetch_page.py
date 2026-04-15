from playwright.sync_api import sync_playwright
import time

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    
    # Try main domain first
    print("Trying main domain...")
    try:
        page.goto('https://libertex.fxclub.org/', timeout=30000)
        print(f"Main domain title: {page.title()}")
    except Exception as e:
        print(f"Main domain error: {e}")
    
    print("Navigating to stock page...")
    try:
        page.goto('https://libertex.fxclub.org/products/stock/?ungrouped=1', timeout=60000)
        time.sleep(5)
        html = page.content()
        with open(r'd:\libertex\page_source.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print(f'Saved {len(html)} bytes')
    except Exception as e:
        print(f"Stock page error: {e}")
    
    browser.close()
