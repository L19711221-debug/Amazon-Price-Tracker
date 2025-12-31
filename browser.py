import asyncio
import random
import logging
from playwright.async_api import async_playwright

class AmazonBrowser:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        
    async def start(self):
        logging.info("Starting browser engine...")
        self.playwright = await async_playwright().start()

        #启动 chromium
        self.browser = await self.playwright.chromium.launch(
            headless = True,
            args = [
                '--disable-blink-features=AutomationControlled', 
                '--no-sandbox',
                '--disable-infobars'
            ]
        )

        #伪装上下文
        self.context = await self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1920, 'height': 1080},
            locale='en-US'
        )

        #加入JS脚本
        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)
        logging.info("Browser started in stealth mode.")

    async def close(self):
        #关闭资源
        if self.context: await self.context.close()
        if self.browser: await self.browser.close()
        if self.playwright: await self.playwright.stop()
        logging.info("Browser closed.")

    async def simulate_human(self, page):
        if not page: return

        for _ in range(random.randint(2,4)):
            await page.mouse.move(
                random.randint(100, 1000),
                random.randint(100, 800),
                steps=random.randint(10, 20)
            )
            await asyncio.sleep(random.uniform(0.2, 0.5))

        # 滚轮滚动
        await page.mouse.wheel(0, random.randint(300, 700))
        await asyncio.sleep(random.uniform(1.0, 2.0))
        
        # 偶尔回滚
        if random.choice([True, False]):
            await page.mouse.wheel(0, -random.randint(100, 300))
            await asyncio.sleep(random.uniform(0.5, 1.0))

    async def fetch_price_text(self, url):
        #访问页面并提取价格部分的原始文本
        if not self.context:
            logging.error("Page not initialized!")
            return None
        
        page = await self.context.new_page()
        
        try:
            # 如果不加f就会直接访问字符串  而不会将code代换成变量内内容
            # 浏览器去访问这个地址  在文字内容显现的时候反馈结果
            # domcontentloaded 意味着文字内容显示  默认模式为load(所有的图片广告已经加载完毕)
            logging.info(f"Navigating to {url}...")
            await page.goto(url, wait_until = 'domcontentloaded', timeout=60000)

            # 拟人操作
            await self.simulate_human(page)

            # 寻找价格元素
            price_section = page.locator(".a-price .a-offscreen").first

            # 如果主要选择器未找到， 尝试备用选择器
            if await price_section.count() == 0:
                logging.warning("Primary selector faild, trying backup...")

                # 尝试抓取可见的整数部分
                price_section = page.locator(".a-price-whole").first

            if await price_section.count() > 0:
                text = await price_section.inner_text()
                return text
            else:
                logging.warning("Price element not found on page.")
                # 截图调试
                await page.screenshot(path=f"error_{random.randint(1000,9999)}.png")
                return None
            
        except Exception as e:
            logging.error(f"Error fetching page: {e}")
            return None
        
        finally:
            await page.close()