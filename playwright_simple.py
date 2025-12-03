#!/usr/bin/env python3
"""
简化版：只打开浏览器、等待、截图
"""

import asyncio
import time
import sys
import shutil
import configparser
from pathlib import Path
from urllib.parse import urlparse

# 读取配置文件
CONFIG_FILE = Path(__file__).parent / 'config.ini'
config = configparser.ConfigParser()
config.read(CONFIG_FILE, encoding='utf-8')

TESTLINK_FILE = sys.argv[1] if len(sys.argv) > 1 else config.get('settings', 'testlink_file', fallback='testlink.txt')
LOOPS = config.getint('settings', 'loops', fallback=1)
WAIT_TIME = config.getint('settings', 'wait_time', fallback=5)
SCREENSHOT_WAIT = config.getint('settings', 'screenshot_wait', fallback=0)

# 读取链接
LINKS = []
testlink_file = Path(__file__).parent / TESTLINK_FILE
with open(testlink_file, 'r', encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if line:
            LINKS.append(line)

async def visit_links():
    """使用 Playwright 访问链接并截图"""
    from playwright.async_api import async_playwright
    
    # 创建截图目录
    screenshot_dir = Path(__file__).parent / 'screenshots'
    if screenshot_dir.exists():
        shutil.rmtree(screenshot_dir)
    screenshot_dir.mkdir(exist_ok=True)
    
    print(f"找到 {len(LINKS)} 个链接\n")
    
    async with async_playwright() as p:
        print("正在启动浏览器...")
        browser = await p.chromium.launch(
            headless=False,
            channel="chrome"
        )
        
        try:
            for loop in range(1, LOOPS + 1):
                print(f"\n{'='*60}")
                print(f"第 {loop} 轮 (共 {LOOPS} 轮)")
                print(f"{'='*60}\n")
                
                context = await browser.new_context(
                    viewport={'width': 1920, 'height': 1080}
                )
                page = await context.new_page()
                
                for idx, url in enumerate(LINKS, 1):
                    domain = urlparse(url).netloc
                    print(f"[循环 {loop}/{LOOPS}] [{idx}/{len(LINKS)}] 访问: {domain}")
                    
                    try:
                        # 打开页面
                        print("  打开页面...")
                        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
                        
                        # 等待渲染
                        print(f"  等待 {WAIT_TIME} 秒...")
                        await asyncio.sleep(WAIT_TIME)
                        
                        # 等待截图
                        if SCREENSHOT_WAIT > 0:
                            print(f"  等待 {SCREENSHOT_WAIT} 秒后截图...")
                            await asyncio.sleep(SCREENSHOT_WAIT)
                        
                        # 截图
                        timestamp = time.strftime('%Y%m%d_%H%M%S')
                        safe_domain = domain.replace('.', '_').replace('/', '_')
                        screenshot_file = screenshot_dir / f"loop{loop}_{idx}_{safe_domain}_{timestamp}.png"
                        
                        print(f"  当前页面 URL: {page.url}")
                        await page.screenshot(path=str(screenshot_file), full_page=False)
                        print(f"  ✓ 截图已保存: {screenshot_file.name}")
                        
                    except Exception as e:
                        print(f"  ✗ 访问失败: {e}")
                        continue
                
                print(f"\n第 {loop} 轮完成，关闭浏览器窗口...")
                await context.close()
                
                if loop < LOOPS:
                    print("等待2秒后开始下一轮...")
                    await asyncio.sleep(2)
            
            print(f"\n{'='*60}")
            print("所有测试完成！")
            print(f"截图保存在: {screenshot_dir}")
            print("\n浏览器将保持打开 10 秒...")
            await asyncio.sleep(10)
            
        finally:
            await browser.close()
            print("浏览器已关闭")

if __name__ == "__main__":
    asyncio.run(visit_links())
