<p align="center"><img width=60% src="docs/header.png"></p>

<p align="center"><img src="docs/example.png"></p>

基于 [tunazzz/hidemyemail-generator](https://github.com/rtunazzz/hidemyemail-generator) 改造。

## 说明

你需要有一个iCloud+订阅才能生成iCloud电子邮件！！！

苹果允许你每 1 小时左右在你的iCloud家庭邮件中创建 20 * #人。根据我的经验，他们限制你在iCloud上可以生成 700 封邮件。

## 启动

> Python 3.12+ is required!

1. 克隆项目

```bash
git clone https://github.com/poneding/hidemyemail-generator
cd hidemyemail-generator
```

2. 初始化

```bash
uv sync
```

也可以直接用：

```bash
make install
```

3. 自动登录方式

准备 `accounts.txt`，每行一组：

```text
appleid@example.com password
```

首次登录时程序会进入 <https://account.apple.com/account/manage/section/privacy>，点击“隐藏邮件地址”，自动抓取会话和邮箱列表。

如果 Apple 要求双重认证，有三种无人值守输入方式，按优先级选择：

```bash
export APPLE_2FA_CODE=123456
export APPLE_2FA_CODE_FILE=/path/to/otp.txt
export APPLE_2FA_CODE_CMD='security find-generic-password ...'
```

如果这三者都没配，程序会等待你直接在浏览器页面里手工输入验证码。

登录时会使用临时浏览器上下文，不复用旧 Chrome profile。
这样可以避免卡在“恢复标签页”或旧会话残留状态里。

4. 兼容旧方式

如果你仍想手工维护 `headers.txt`，也可以浏览器访问：<https://account.apple.com/account/manage/section/privacy>，点击邮件隐藏地址，打开开发者模式，点击添加隐藏邮件，复制请求头。创建 `headers.txt` 文件，将复制的请求头粘贴进去。

![alt text](docs/images/1775640606717.png)

   > Headers 可能会失效，最好每次创建邮箱之前重新复制一份。

5. 运行

```bash
make generate10
```

常用命令：

```bash
make login
make sync
make generate10
make generate COUNT=5
```

等价的底层命令仍然可用：

```bash
uv run main.py login
uv run main.py sync
uv run main.py generate --count 10
```

# License

Licensed under the MIT License - see the [LICENSE file](./LICENSE) for more details.

Made by **[rtuna](https://twitter.com/rtunazzz)**.
