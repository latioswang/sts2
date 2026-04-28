import asyncio
import json
from playwright.async_api import async_playwright

async def scrape_tools():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        await page.goto("https://sts2tools.com/cards/", wait_until="networkidle")
        await page.wait_for_timeout(3000)
        
        # Extract all visible card data
        cards = await page.evaluate("""() => {
            const results = [];
            const cards = document.querySelectorAll('.card, [class*="card-item"], .bg-card');
            cards.forEach(el => {
                const nameEl = el.querySelector('h3, h4, .font-bold, [class*="name"]');
                const name = nameEl?.innerText?.trim();
                const cost = el.querySelector('[class*="cost"], .text-lg')?.innerText?.trim();
                const type = el.querySelector('[class*="type"]')?.innerText?.trim();
                const text = el.querySelector('p, [class*="desc"]')?.innerText?.trim();
                if (name && name.length < 50) {
                    results.push({name, cost, type, text});
                }
            });
            return results;
        }""")
        
        print(f"Found {len(cards)} cards")
        print(json.dumps(cards[:10], indent=2))
        
        await browser.close()

asyncio.run(scrape_tools())
