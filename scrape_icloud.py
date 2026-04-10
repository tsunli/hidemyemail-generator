import json
import websocket
import sys

def run_cdp_command(ws_url, method, params={}):
    ws = websocket.create_connection(ws_url)
    command = {"id": 1, "method": method, "params": params}
    ws.send(json.dumps(command))
    result = ws.recv()
    ws.close()
    return json.loads(result)

ws_url = "ws://localhost:9222/devtools/page/356C7D8261C52B6E224DD580C1C9F21F"

# 1. 抓取页面文本内容以寻找邮箱
script = """
(() => {
    // 强制跳转到隐藏邮件列表页（确保数据已加载）
    if (!window.location.href.includes('/email/private')) {
        window.location.href = 'https://appleid.apple.com/account/manage/email/private';
        return "NAVIGATING";
    }
    
    // 尝试寻找所有包含 @icloud.com 的文本
    const texts = Array.from(document.querySelectorAll('*')).map(e => e.innerText);
    const emails = [];
    texts.forEach(t => {
        const matches = t.match(/[a-zA-Z0-9._%+-]+@icloud\.com/g);
        if (matches) emails.push(...matches);
    });
    return Array.from(new Set(emails));
})()
"""

print("正在抓取邮箱列表...")
res = run_cdp_command(ws_url, "Runtime.evaluate", {"expression": script})

if "result" in res and "value" in res["result"]:
    val = res["result"]["value"]
    if val == "NAVIGATING":
        print("页面正在跳转中，请稍等几秒后再试。")
    elif isinstance(val, list):
        print(f"成功抓取到 {len(val)} 个邮箱地址。")
        with open("emails.txt", "w", encoding="utf-8") as f:
            for email in val:
                f.write(f"{email}\n")
        print("已更新 emails.txt")
    else:
        print(f"未抓取到有效列表，返回值为: {val}")

# 2. 抓取 Cookie (用于 headers.txt)
print("正在提取 Cookie...")
cookie_res = run_cdp_command(ws_url, "Network.getCookies", {"urls": ["https://appleid.apple.com"]})
if "result" in cookie_res and "cookies" in cookie_res["result"]:
    cookies = cookie_res["result"]["cookies"]
    cookie_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies])
    with open("cookie.example.txt", "w", encoding="utf-8") as f:
        f.write(cookie_str)
    print("已更新 cookie.example.txt (您可以将其复制到 headers.txt)")

