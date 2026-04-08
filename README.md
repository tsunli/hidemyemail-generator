<p align="center"><img width=60% src="docs/header.png"></p>

> Automated generation of Apple's iCloud emails via HideMyEmail v2.

_You do need to have an active iCloud+ subscription to be able to generate iCloud emails..._

<p align="center"><img src="docs/example.png"></p>

## Usage

You can get prebuild binaries for Windows & ARM Macs from the [releases page](https://github.com/rtunazzz/hidemyemail-generator/releases). Follow the guide steps 1 & 2 below if you'd like to run it from source, otherwise you can skip to the 3rd step and set your request headers.

Apple allows you to create 5 * # of people in your iCloud familly emails every 30 mins or so. From my experience, they cap the amount of iCloud emails you can generate at ~700.

## 注意事项

iCloud 订阅才可以创建多个 icloud 隐藏邮箱！！！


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

3. 浏览器访问：https://account.apple.com/account/manage/section/privacy，点击邮件隐藏地址，打开开发者模式，点击添加隐藏邮件，复制请求头。创建 `headers.txt` 文件，将复制的请求头粘贴进去。

   > Headers 可能会失效，最好每次创建邮箱之前重新复制一份。

4. 运行


```bash
uv run main.py
```


# License

Licensed under the MIT License - see the [LICENSE file](./LICENSE) for more details.

Made by **[rtuna](https://twitter.com/rtunazzz)**.
