import json
import socket
import struct
import base64
import hashlib
import urllib.parse

def send_cdp_command(ws_url, method, params={}):
    url = urllib.parse.urlparse(ws_url)
    host = url.hostname
    port = url.port or 80
    if url.scheme == "https":
        import ssl
        sock = ssl.create_default_context().wrap_socket(socket.socket(), server_hostname=host)
    else:
        sock = socket.socket()
    
    sock.connect((host, port))
    
    # Handshake
    nonce = base64.b64encode(struct.pack('!I', 12345)).decode()
    handshake = (
        f"GET {url.path} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {nonce}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.send(handshake.encode())
    response = sock.recv(1024).decode()
    if "101 Switching Protocols" not in response:
        raise Exception("WebSocket Handshake Failed")
    
    # Send JSON command
    msg = json.dumps({"id": 1, "method": method, "params": params}).encode()
    header = bytearray([0x81])
    length = len(msg)
    if length <= 125:
        header.append(0x80 | length)
    elif length <= 65535:
        header.append(0x80 | 126)
        header.extend(struct.pack('!H', length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack('!Q', length))
    
    mask = bytearray([0, 0, 0, 0])
    header.extend(mask)
    sock.send(header + msg)
    
    # Simple receive
    data = sock.recv(65536)
    # Decode basic frame
    if data[0] & 0x0F == 1: # Text frame
        payload_len = data[1] & 0x7F
        offset = 2
        if payload_len == 126: offset = 4
        elif payload_len == 127: offset = 10
        return json.loads(data[offset:].decode('utf-8', errors='ignore'))
    sock.close()
    return {}

ws_url = "ws://localhost:9222/devtools/page/356C7D8261C52B6E224DD580C1C9F21F"

script = """
(() => {
    if (!window.location.href.includes('/email/private')) {
        window.location.href = 'https://appleid.apple.com/account/manage/email/private';
        return "NAVIGATING";
    }
    const emails = Array.from(new Set(Array.from(document.querySelectorAll('*')).map(e => e.innerText).join(' ').match(/[a-zA-Z0-9._%+-]+@icloud\.com/g) || []));
    return emails;
})()"""

print("正在抓取邮箱列表...")
try:
    res = send_cdp_command(ws_url, "Runtime.evaluate", {"expression": script})
    if "result" in res and "result" in res["result"]:
        val = res["result"]["result"].get("value")
        if val == "NAVIGATING":
            print("页面正在跳转中...")
        elif isinstance(val, list):
            print(f"成功抓取到 {len(val)} 个邮箱地址。")
            with open("emails.txt", "w", encoding="utf-8") as f:
                for email in val: f.write(f"{email}\n")
            print("已更新 emails.txt")
except Exception as e:
    print(f"抓取失败: {e}")

# 获取 Cookies
try:
    print("获取 Cookie...")
    res = send_cdp_command(ws_url, "Network.getCookies", {"urls": ["https://appleid.apple.com"]})
    if "result" in res and "cookies" in res["result"]:
        cookies = res["result"]["cookies"]
        cookie_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies])
        with open("cookie.example.txt", "w") as f: f.write(cookie_str)
        print("已更新 cookie.example.txt")
except Exception as e:
    print(f"Cookie 提取失败: {e}")
