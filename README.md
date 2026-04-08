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

3. 浏览器访问：<https://account.apple.com/account/manage/section/privacy>，点击邮件隐藏地址，打开开发者模式，点击添加隐藏邮件，复制请求头。创建 `headers.txt` 文件，将复制的请求头粘贴进去。

![alt text](docs/images/1775640606717.png)

   > Headers 可能会失效，最好每次创建邮箱之前重新复制一份。

4. 运行

```bash
uv run main.py
```

# License

Licensed under the MIT License - see the [LICENSE file](./LICENSE) for more details.

Made by **[rtuna](https://twitter.com/rtunazzz)**.
