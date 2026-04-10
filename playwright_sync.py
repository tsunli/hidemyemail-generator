import asyncio
import json
import os
import base64
from playwright.async_api import async_playwright

async def sync_apple_session():
    async with async_playwright() as p:
        browser = None
        try:
            # 1. 连接浏览器
            browser = await p.chromium.connect_over_cdp("http://localhost:9222")
            
            page = None
            for context in browser.contexts:
                for p_idx in context.pages:
                    if "account.apple.com" in p_idx.url:
                        page = p_idx
                        break
                if page: break
            
            if not page:
                print("[ERR] 未找到 Apple 账户管理页面")
                return

            print(f"[*] 已定位到页面: {await page.title()}")

            # 2. 点击“隐藏邮件地址”
            xpath_selector = 'xpath=//*[@id="root"]/div[3]/main/div/div[2]/div[5]/div/div[1]/div/div[1]/div/button/div/div[1]/div/div[1]/h3'
            
            print("[*] 正在触发点击...")
            try:
                await page.wait_for_selector(xpath_selector, timeout=10000)
                await page.click(xpath_selector)
                print("[+] 已点击")
            except:
                print("[*] 尝试通过文本查找点击...")
                await page.click("button:has-text('隐藏邮件地址')")

            # 3. 等待并抓取
            print("[*] 正在等待列表加载 (8秒)...")
            await asyncio.sleep(8)
            
            # 使用 Base64 传递 JS 以避免所有转义问题
            raw_js = """
            () => {
                const res = new Set();
                document.querySelectorAll('*').forEach(e => {
                    const t = e.innerText?.trim();
                    if (t && t.endsWith('@icloud.com') && !t.includes(' ') && !t.includes('\n')) {
                        res.add(t);
                    }
                });
                return Array.from(res);
            }
            """
            emails = await page.evaluate(raw_js)
            
            if emails:
                print(f"[+] 成功抓取到 {len(emails)} 个邮箱地址")
                with open("emails.txt", "w", encoding="utf-8") as f:
                    f.write("\n".join(emails) + "\n")
                print("[+] 已更新 emails.txt")
            else:
                print("[!] 未发现邮箱地址。")

            # 4. 同步凭证
            print("[*] 正在同步凭证...")
            storage = await page.evaluate("() => ({ cookies: document.cookie, apiKey: window?.__AppleID_Manage_State__?.config?.apiKey })")
            
            scnt = ""
            def handle_request(request):
                nonlocal scnt
                if "scnt" in request.headers:
                    scnt = request.headers["scnt"]
            page.on("request", handle_request)
            
            await page.evaluate("fetch('/account/manage/gs/ws/token').catch(e => {})")
            await asyncio.sleep(2)

            with open("headers.txt", "w", encoding="utf-8") as f:
                f.write(f"Cookie: {storage['cookies']}\n")
                if scnt:
                    f.write(f"scnt: {scnt}\n")
                if storage['apiKey']:
                    f.write(f"X-Apple-Api-Key: {storage['apiKey']}\n")
                f.write(f"X-Apple-I-FD-Client-Info: {json.dumps({'U': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36','L':'zh-CN','Z':'GMT+08:00','V':'1.1','F':''})}")
            
            print("[+] 同步完成。")
            
        except Exception as e:
            print(f"[!] 脚本运行出错: {e}")
        finally:
            if browser:
                await browser.close()

if __name__ == "__main__":
    asyncio.run(sync_apple_session())
