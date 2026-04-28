import asyncio
import json
from playwright.async_api import async_playwright

async def scrape_single_card():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        # Try a known card page
        await page.goto("https://sts2guide.com/cards/hammer_time", wait_until="networkidle")
        await page.wait_for_timeout(2000)
        
        # Get page content
        content = await page.content()
        text = await page.evaluate("() => document.body.innerText")
        print("=== BODY TEXT ===")
        print(text[:2000])
        print("\n=== HTML SAMPLE ===")
        print(content[:2000])
        
        # Try to find card-specific elements
        card_data = await page.evaluate("""() => {
            const title = document.querySelector('h1')?.innerText;
            const desc = document.querySelector('[class*="description"], [class*="effect"], p')?.innerText;
            const stats = Array.from(document.querySelectorAll('li, td, [class*="stat"]')).map(el => el.innerText);
            return {title, desc, stats: stats.slice(0, 20)};
        }""")
        print("\n=== CARD DATA ===")
        print(json.dumps(card_data, indent=2))
        
        await browser.close()

asyncio.run(scrape_single_card())
