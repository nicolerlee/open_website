#!/usr/bin/env python3
"""
使用 Playwright 访问链接、验证 Remote Address 并截图
循环访问 testlink.txt 中的所有链接，每个链接等待5秒，重复5轮
每轮结束后关闭浏览器并重新打开
"""

import asyncio
import time
import sys
import shutil
import configparser
import os
from pathlib import Path
from urllib.parse import urlparse
import subprocess

# 读取配置文件
CONFIG_FILE = Path(__file__).parent / 'config.ini'
if not CONFIG_FILE.exists():
    print(f"错误: 找不到配置文件 {CONFIG_FILE}")
    print("请创建 config.ini 文件")
    sys.exit(1)

config = configparser.ConfigParser()
config.read(CONFIG_FILE, encoding='utf-8')

# 从配置文件读取参数
TARGET_IP = config.get('settings', 'target_ip', fallback='8.130.164.90')
TESTLINK_FILE = sys.argv[1] if len(sys.argv) > 1 else config.get('settings', 'testlink_file', fallback='testlink.txt')
LOOPS = config.getint('settings', 'loops', fallback=1)
WAIT_TIME = config.getint('settings', 'wait_time', fallback=5)
SCREENSHOT_WAIT = config.getint('settings', 'screenshot_wait', fallback=0)

# 读取链接
LINKS = []
testlink_file = Path(__file__).parent / TESTLINK_FILE
if not testlink_file.exists():
    print(f"错误: 找不到文件 {testlink_file}")
    print(f"请确保 {TESTLINK_FILE} 文件存在，或通过命令行参数指定文件路径")
    sys.exit(1)

with open(testlink_file, 'r', encoding='utf-8') as f:
    for line in f:
        line = line.strip()
        if line:
            LINKS.append(line)

if not LINKS:
    print(f"错误: {testlink_file} 文件中没有找到链接")
    sys.exit(1)

# 验证结果文件
RESULT_FILE = Path(__file__).parent / f'verify_results_{time.strftime("%Y%m%d_%H%M%S")}.txt'

async def get_remote_address(url):
    """获取实际连接的 IP 地址（绕过代理）"""
    from urllib.parse import urlparse
    import socket
    
    domain = urlparse(url).netloc
    
    # 方法1: 使用 socket 直接连接获取实际 IP（最可靠，会读取 /etc/hosts）
    try:
        # socket.gethostbyname 会读取 /etc/hosts
        ip = socket.gethostbyname(domain)
        if ip:
            return ip
    except Exception as e:
        pass
    
    # 方法2: 使用 curl 获取，但绕过代理（使用 --noproxy 或设置环境变量）
    try:
        # 设置环境变量禁用代理
        env = os.environ.copy()
        env.pop('http_proxy', None)
        env.pop('https_proxy', None)
        env.pop('HTTP_PROXY', None)
        env.pop('HTTPS_PROXY', None)
        env.pop('ALL_PROXY', None)
        
        result = subprocess.run(
            ['curl', '-s', '-o', '/dev/null', '-w', '%{remote_ip}',
             '--noproxy', '*',  # 禁用所有代理
             '--connect-timeout', '5', '--max-time', '10', url],
            capture_output=True,
            text=True,
            timeout=15,
            env=env
        )
        remote_ip = result.stdout.strip()
        if remote_ip:
            return remote_ip
    except Exception:
        pass
    
    # 方法3: 使用 ping 解析（会读取 /etc/hosts）
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', '1', domain],
            capture_output=True,
            text=True,
            timeout=5
        )
        for line in result.stdout.split('\n'):
            if 'PING' in line and '(' in line:
                ip = line.split('(')[1].split(')')[0]
                return ip
    except Exception:
        pass
    
    return None

async def get_domain_ip(domain):
    """使用 ping 解析域名（会读取 /etc/hosts）"""
    try:
        result = subprocess.run(
            ['ping', '-c', '1', '-W', '1', domain],
            capture_output=True,
            text=True,
            timeout=5
        )
        # 从输出中提取 IP
        for line in result.stdout.split('\n'):
            if 'PING' in line and '(' in line:
                ip = line.split('(')[1].split(')')[0]
                return ip
        return None
    except Exception as e:
        return None

async def visit_links_with_playwright():
    """使用 Playwright 访问链接并截图"""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("错误: 未安装 Playwright")
        print("请运行: pip install playwright")
        print("然后运行: playwright install chromium")
        return
    
    # 创建截图目录并清空旧文件
    screenshot_dir = Path(__file__).parent / 'screenshots'
    if screenshot_dir.exists():
        print(f"清空截图目录: {screenshot_dir}")
        shutil.rmtree(screenshot_dir)
    screenshot_dir.mkdir(exist_ok=True)
    
    # 清空之前的结果文件
    result_dir = Path(__file__).parent
    old_result_files = list(result_dir.glob('verify_results_*.txt'))
    if old_result_files:
        print(f"删除 {len(old_result_files)} 个旧的结果文件...")
        for old_file in old_result_files:
            try:
                old_file.unlink()
                print(f"  已删除: {old_file.name}")
            except Exception as e:
                print(f"  删除失败 {old_file.name}: {e}")
    
    # 初始化验证结果统计
    total_tests = 0
    success_count = 0
    fail_count = 0
    results = []
    
    # 写入结果文件头部
    with open(RESULT_FILE, 'w', encoding='utf-8') as f:
        f.write(f"Remote Address 验证结果\n")
        f.write(f"{'='*60}\n")
        f.write(f"测试文件: {TESTLINK_FILE}\n")
        f.write(f"目标 IP: {TARGET_IP}\n")
        f.write(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"循环次数: {LOOPS}\n")
        f.write(f"链接数量: {len(LINKS)}\n")
        f.write(f"{'='*60}\n\n")
    
    print(f"使用测试文件: {testlink_file}")
    print(f"找到 {len(LINKS)} 个链接")
    print(f"结果将保存到: {RESULT_FILE.name}\n")
    
    async with async_playwright() as p:
        # 启动浏览器（显示窗口），添加反检测参数
        print("正在启动浏览器...")
        browser = await p.chromium.launch(
            headless=False,
            channel="chrome" if hasattr(p.chromium, 'executable_path') else None,
            args=[
                '--disable-blink-features=AutomationControlled',  # 禁用自动化控制特征
                '--disable-dev-shm-usage',
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-web-security',
                '--disable-features=IsolateOrigins,site-per-process'
            ]
        )
        
        try:
            for loop in range(1, LOOPS + 1):
                print(f"\n{'='*60}")
                print(f"第 {loop} 轮 (共 {LOOPS} 轮)")
                print(f"{'='*60}\n")
                
                # 创建新上下文（相当于新浏览器会话），添加反检测措施
                context = await browser.new_context(
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    locale='zh-CN',
                    timezone_id='Asia/Shanghai',
                    permissions=['geolocation', 'notifications']
                )
                page = await context.new_page()
                
                # 添加反检测脚本（隐藏自动化特征）
                await page.add_init_script("""
                    // 隐藏 webdriver 属性
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                    
                    // 覆盖 plugins 属性
                    Object.defineProperty(navigator, 'plugins', {
                        get: () => [1, 2, 3, 4, 5]
                    });
                    
                    // 覆盖 languages 属性
                    Object.defineProperty(navigator, 'languages', {
                        get: () => ['zh-CN', 'zh', 'en']
                    });
                    
                    // 覆盖 permissions 属性
                    const originalQuery = window.navigator.permissions.query;
                    window.navigator.permissions.query = (parameters) => (
                        parameters.name === 'notifications' ?
                            Promise.resolve({ state: Notification.permission }) :
                            originalQuery(parameters)
                    );
                    
                    // 覆盖 chrome 对象
                    window.chrome = {
                        runtime: {}
                    };
                    
                    // 添加真实的属性
                    Object.defineProperty(navigator, 'platform', {
                        get: () => 'MacIntel'
                    });
                    
                    Object.defineProperty(navigator, 'hardwareConcurrency', {
                        get: () => 8
                    });
                    
                    Object.defineProperty(navigator, 'deviceMemory', {
                        get: () => 8
                    });
                """)
                
                # 创建 CDP 会话用于监听网络请求
                cdp_session = await context.new_cdp_session(page)
                await cdp_session.send('Network.enable')
                
                # 存储网络请求信息（特别是 CSS 资源）
                network_requests = {}
                
                # 存储页面导航日志（用于调试 about:blank 问题）
                navigation_log = []
                
                # 监听网络响应事件
                def handle_response(event):
                    """处理网络响应事件"""
                    try:
                        # CDP 事件格式: {'method': 'Network.responseReceived', 'params': {...}}
                        params = event.get('params', {})
                        request_id = params.get('requestId')
                        response = params.get('response', {})
                        url = response.get('url', '')
                        remote_ip = response.get('remoteIPAddress')
                        mime_type = response.get('mimeType', '')
                        
                        # 记录 CSS 资源
                        if 'text/css' in mime_type or url.endswith('.css'):
                            network_requests[request_id] = {
                                'url': url,
                                'remote_ip': remote_ip,
                                'mime_type': mime_type,
                                'status': response.get('status', 0)
                            }
                    except Exception as e:
                        pass  # 忽略处理错误
                
                # 监听 CDP 事件（使用正确的事件名称）
                cdp_session.on('Network.responseReceived', handle_response)
                
                for idx, url in enumerate(LINKS, 1):
                    domain = urlparse(url).netloc
                    print(f"[循环 {loop}/{LOOPS}] [{idx}/{len(LINKS)}] 访问: {domain}")
                    print(f"URL: {url}")
                    
                    # 清空导航日志，准备记录新的导航事件
                    navigation_log.clear()
                    
                    try:
                        total_tests += 1
                        result_entry = {
                            'loop': loop,
                            'index': idx,
                            'url': url,
                            'domain': domain,
                            'expected_ip': None,
                            'actual_ip': None,
                            'is_correct': False,
                            'load_time': 0,
                            'status': 'unknown',
                            'error': None
                        }
                        
                        # 1. 获取期望的 IP（从 /etc/hosts）
                        expected_ip = await get_domain_ip(domain)
                        result_entry['expected_ip'] = expected_ip
                        print(f"  期望 IP (从 /etc/hosts): {expected_ip or '未配置'}")
                        
                        # 2. 访问链接并等待页面加载完成
                        print("  等待页面加载...")
                        start_time = time.time()
                        
                        await page.goto(
                            url,
                            wait_until='networkidle',  # 等待网络空闲（页面加载完成）
                            timeout=30000  # 超时时间（毫秒）
                        )
                        
                        load_time = time.time() - start_time
                        result_entry['load_time'] = load_time
                        print(f"  ✓ 页面加载完成 (耗时: {load_time:.2f}秒)")
                        
                        # 3. 等待一下让页面资源加载
                        await asyncio.sleep(2)
                        
                        # 4. 获取 CSS 资源的 Remote Address
                        css_resources = []
                        for req_id, req_info in network_requests.items():
                            if 'text/css' in req_info.get('mime_type', '') or req_info['url'].endswith('.css'):
                                css_resources.append(req_info)
                        
                        # 5. 获取主文档的实际连接 IP（使用 socket，会读取 /etc/hosts）
                        actual_ip = await get_remote_address(url)
                        result_entry['actual_ip'] = actual_ip
                        print(f"  主文档解析 IP: {actual_ip or '无法获取'}")
                        
                        # 6. 显示 CSS 资源的 Remote Address
                        if css_resources:
                            print(f"  找到 {len(css_resources)} 个 CSS 资源:")
                            css_ips = []
                            for css_req in css_resources[:3]:  # 只显示前3个
                                css_url = css_req['url']
                                css_remote_ip = css_req.get('remote_ip', '未知')
                                css_ips.append(css_remote_ip)
                                css_domain = urlparse(css_url).netloc if css_url.startswith('http') else domain
                                print(f"    - {css_domain}: {css_remote_ip}")
                            
                            # 使用 CSS 资源的 Remote Address 进行验证（如果有）
                            if css_ips and css_ips[0] and css_ips[0] != '未知':
                                actual_ip = css_ips[0]  # 使用第一个 CSS 资源的 IP
                                result_entry['actual_ip'] = actual_ip
                                result_entry['css_remote_ip'] = css_ips[0]
                                print(f"  使用 CSS 资源 Remote Address: {actual_ip}")
                        else:
                            print(f"  ⚠ 未找到 CSS 资源，使用主文档 IP")
                        
                        # 7. 验证 IP 是否正确
                        if actual_ip:
                            if actual_ip == TARGET_IP:
                                result_entry['is_correct'] = True
                                result_entry['status'] = 'success'
                                success_count += 1
                                print(f"  ✓ Remote Address 正确: {actual_ip}")
                            else:
                                result_entry['status'] = 'failed'
                                fail_count += 1
                                print(f"  ✗ Remote Address 错误: {actual_ip} (期望: {TARGET_IP})")
                        else:
                            result_entry['status'] = 'error'
                            result_entry['error'] = '无法获取 IP'
                            fail_count += 1
                            print(f"  ✗ 无法获取 Remote Address")
                        
                        # 清空网络请求记录，准备下一个链接
                        network_requests.clear()
                        
                        # 5. 等待指定时间确保页面完全渲染（定期检查页面 URL）
                        print(f"  等待 {WAIT_TIME} 秒确保页面完全渲染...")
                        check_interval = 1  # 每秒检查一次
                        checks = max(1, WAIT_TIME // check_interval)
                        for i in range(checks):
                            await asyncio.sleep(check_interval)
                            current_url = page.url
                            if current_url == 'about:blank':
                                timestamp = time.strftime('%H:%M:%S')
                                nav_info = f"[{timestamp}] 检测到页面被导航到 about:blank"
                                if nav_info not in navigation_log:
                                    navigation_log.append(nav_info)
                                    print(f"  ⚠ {nav_info}")
                        
                        # 6. 等待截图前的时间
                        print(f"  等待 {SCREENSHOT_WAIT} 秒后截图...")
                        for i in range(SCREENSHOT_WAIT):
                            await asyncio.sleep(1)
                            current_url = page.url
                            if current_url == 'about:blank':
                                timestamp = time.strftime('%H:%M:%S')
                                nav_info = f"[{timestamp}] 检测到页面被导航到 about:blank"
                                if nav_info not in navigation_log:
                                    navigation_log.append(nav_info)
                                    print(f"  ⚠ {nav_info}")
                        
                        # 7. 截图浏览器窗口
                        timestamp = time.strftime('%Y%m%d_%H%M%S')
                        safe_domain = domain.replace('.', '_').replace('/', '_')
                        screenshot_file = screenshot_dir / f"loop{loop}_{idx}_{safe_domain}_{timestamp}.png"
                        
                        # 最终检查当前页面 URL
                        current_url = page.url
                        if current_url == 'about:blank':
                            print(f"  ⚠ 警告: 截图时页面 URL 为 about:blank")
                            result_entry['warning'] = '页面被导航到 about:blank'
                            if navigation_log:
                                result_entry['navigation_log'] = navigation_log
                        
                        await page.screenshot(path=str(screenshot_file), full_page=False)
                        result_entry['screenshot'] = str(screenshot_file)
                        print(f"  ✓ 浏览器窗口截图已保存: {screenshot_file}")
                        
                        # 保存结果到列表
                        results.append(result_entry)
                        
                        # 实时写入结果到文件
                        with open(RESULT_FILE, 'a', encoding='utf-8') as f:
                            status_icon = '✓' if result_entry['is_correct'] else '✗'
                            f.write(f"[循环 {loop}/{LOOPS}] [{idx}/{len(LINKS)}] {status_icon} {domain}\n")
                            f.write(f"  URL: {url}\n")
                            f.write(f"  当前页面 URL: {current_url}\n")
                            f.write(f"  期望 IP: {expected_ip or '未配置'}\n")
                            f.write(f"  实际 IP: {actual_ip or '无法获取'}\n")
                            if 'css_remote_ip' in result_entry:
                                f.write(f"  CSS 资源 Remote Address: {result_entry['css_remote_ip']}\n")
                            f.write(f"  验证结果: {'正确' if result_entry['is_correct'] else '错误'}\n")
                            f.write(f"  加载耗时: {load_time:.2f}秒\n")
                            f.write(f"  截图: {screenshot_file.name}\n")
                            if 'warning' in result_entry:
                                f.write(f"  警告: {result_entry['warning']}\n")
                            if 'navigation_log' in result_entry:
                                f.write(f"  导航日志:\n")
                                for log_entry in result_entry['navigation_log']:
                                    f.write(f"    - {log_entry}\n")
                            if result_entry['error']:
                                f.write(f"  错误: {result_entry['error']}\n")
                            f.write(f"\n")
                        
                    except Exception as e:
                        result_entry['status'] = 'error'
                        result_entry['error'] = str(e)
                        fail_count += 1
                        print(f"  ✗ 访问失败: {e}")
                        
                        # 保存错误结果
                        results.append(result_entry)
                        with open(RESULT_FILE, 'a', encoding='utf-8') as f:
                            f.write(f"[循环 {loop}/{LOOPS}] [{idx}/{len(LINKS)}] ✗ {domain}\n")
                            f.write(f"  URL: {url}\n")
                            f.write(f"  错误: {str(e)}\n\n")
                        continue
                
                # 关闭 CDP 会话
                await cdp_session.send('Network.disable')
                
                # 关闭当前上下文（相当于关闭浏览器窗口）
                print(f"\n第 {loop} 轮完成，关闭浏览器窗口...")
                await context.close()
                
                if loop < LOOPS:
                    print("等待2秒后开始下一轮...")
                    await asyncio.sleep(2)
            
            # 写入最终统计结果
            with open(RESULT_FILE, 'a', encoding='utf-8') as f:
                f.write(f"\n{'='*60}\n")
                f.write(f"测试统计\n")
                f.write(f"{'='*60}\n")
                f.write(f"总测试数: {total_tests}\n")
                f.write(f"成功: {success_count}\n")
                f.write(f"失败: {fail_count}\n")
                if total_tests > 0:
                    success_rate = (success_count / total_tests) * 100
                    f.write(f"成功率: {success_rate:.2f}%\n")
                else:
                    f.write(f"成功率: 0.00%\n")
                f.write(f"\n详细结果:\n")
                f.write(f"- 截图保存在: {screenshot_dir}\n")
                f.write(f"- 结果文件: {RESULT_FILE}\n")
            
            print(f"\n{'='*60}")
            print("所有测试完成！")
            print(f"{'='*60}")
            print(f"\n测试统计:")
            print(f"  总测试数: {total_tests}")
            print(f"  成功: {success_count}")
            print(f"  失败: {fail_count}")
            if total_tests > 0:
                success_rate = (success_count / total_tests) * 100
                print(f"  成功率: {success_rate:.2f}%")
            print(f"\n截图保存在: {screenshot_dir}")
            print(f"验证结果保存在: {RESULT_FILE}")
            
            # 保持浏览器打开一段时间
            print("\n浏览器将保持打开 10 秒，方便您查看结果...")
            await asyncio.sleep(10)
            
        finally:
            await browser.close()
            print("浏览器已关闭")

if __name__ == "__main__":
    asyncio.run(visit_links_with_playwright())

