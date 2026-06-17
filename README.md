# McFaithful

“麦门信徒”的英文项目名：**McFaithful**。

这是一个第一版闲鱼麦当劳低价链接搜索器。它会打开闲鱼搜索页，抓取候选商品链接，解析价格，并按价格从低到高输出前 10 个结果。

> 说明：本项目只做个人学习用途的链接搜索与价格整理，不自动下单，不绕过登录、验证码或平台风控。

## 功能

- 输入麦当劳商品关键词
- 自动打开闲鱼搜索页
- 提取商品标题、价格、链接
- 过滤明显无关结果
- 按价格升序排序
- 输出最便宜的 N 个链接

## 安装

```powershell
cd F:\work\xiangmu\agent\McFaithful
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python setup.py develop
```

## 使用

默认会使用系统 Edge 浏览器，所以通常不需要额外下载 Playwright Chromium。第一次建议用有界面模式，方便你手动登录闲鱼：

```powershell
mcfaithful-login
```

或者直接运行：

```powershell
.\login-xianyu.ps1
```

登录状态会优先导出到 `state/xianyu_state.json`，并保留 `.browser/xianyu` 作为浏览器资料目录。登录后可以直接运行：

```powershell
mcfaithful "麦当劳 板烧鸡腿堡 套餐 代下单"
```

也可以参考 `Usagi-org/ai-goofish-monitor` 的做法：用浏览器扩展导出闲鱼登录态 JSON，在 McFaithful 网页里展开“导入闲鱼登录态 JSON”，粘贴后导入。导入后会保存到 `state/xianyu_state.json`，搜索时会优先使用这个文件，不再占用登录用的 Edge profile。

指定结果数量：

```powershell
python -m mcfaithful "麦当劳 麦辣鸡腿堡 套餐" --max-results 10
```

导出 JSON：

```powershell
python -m mcfaithful "麦当劳 板烧鸡腿堡 套餐" --json
```

如果你的机器没有 Edge，可以改用 Chrome：

```powershell
python -m mcfaithful "麦当劳 板烧鸡腿堡 套餐" --browser-channel chrome --headful
```

## 手机网页

启动本地网页服务：

```powershell
mcfaithful-web --host 127.0.0.1 --port 8000
```

或者直接运行：

```powershell
.\start-web-local.ps1
```

电脑浏览器打开：

```text
http://127.0.0.1:8000
```

如果要让同一个 Wi-Fi 下的手机访问，先查电脑局域网 IP：

```powershell
ipconfig
```

然后启动：

```powershell
mcfaithful-web --host 0.0.0.0 --port 8000
```

也可以直接运行：

```powershell
.\start-web-lan.ps1
```

手机浏览器打开：

```text
http://你的电脑局域网IP:8000
```

如果 pip 安装时出现 `check_hostname requires server_hostname`，通常是本地代理地址写成了 `https://127.0.0.1:7890`。7890 常见是 HTTP 代理入口，可以临时这样安装：

```powershell
$env:HTTP_PROXY='http://127.0.0.1:7890'
$env:HTTPS_PROXY='http://127.0.0.1:7890'
python -m pip install --only-binary=:all: -r requirements.txt
```

## 后续可扩展

- 做成 MCP Server 工具：`search_xianyu_deals(keyword, max_results)`
- 增加每日定时监控
- 增加地区、有效期、卖家信用过滤
- 保存历史价格到 SQLite
- 对接微信/邮件提醒
