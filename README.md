# 视频号批量下载器 · WorkBuddy Skill

把微信视频号的分享链接批量下载成 MP4，**完全免费**——复用你自己的腾讯元宝登录态换取视频直链，不装系统证书、不用第三方付费解析、不求人。

> 适合：内容创作者备份素材、培训讲师留存课程回放、自媒体运营批量采集。
> 只下载你自己有权观看的视频，不绕过任何平台付费墙或风控。

## 它解决什么

视频号没有官方"保存到本地"按钮。市面上的方案要么让你装根证书抓包（有安全顾虑），要么收 ¥1/次代你解析（卖的是它养好的登录态）。

这个 Skill 的思路是：**你有自己的元宝账号，那就用你自己的登录态**。一次扫码登录，一个 token 全局复用，之后批量下载零成本。

## 安装

### 方式 A：作为 WorkBuddy Skill 安装

把整个仓库目录放到你的 skills 目录：

```bash
# macOS / Linux
git clone https://github.com/Nic186186/sph-batch-downloader.git ~/.workbuddy/skills/sph-batch-downloader
```

重启 WorkBuddy 后，直接说「用视频号下载技能把这几条链接下了」即可触发。

### 方式 B：当普通命令行工具用

```bash
git clone https://github.com/Nic186186/sph-batch-downloader.git
cd sph-batch-downloader
python3 scripts/sph_batch.py --help
```

依赖：Python 3.9+、`curl`、`ffprobe`（可选，用于核对文件）。

## 首次准备（一次性，约 1 分钟）

凭证来自你自己的元宝会话，脚本不存储、不外传：

1. 浏览器打开 https://yuanbao.tencent.com ，微信扫码登录
2. 把视频号分享链接（`https://weixin.qq.com/sph/...`）发给元宝
3. 等它生成视频卡片，**点一下卡片**
4. 复制浏览器地址栏的完整 URL（形如 `channels.weixin.qq.com/finder-preview/pages/feed?...&token=...&eid=...`）

这条 URL 里的 `token` 和 `eid` 就是下载凭证。`token` 是账号级，一次获取可复用数周；`eid` 是每条视频独有。

## 使用

### 单个视频

```bash
python3 scripts/sph_batch.py '<feed页URL>' --out-dir ./sph-downloads
```

### 批量下载

新建 `urls.txt`，每行一条 feed 页 URL（`#` 开头是注释）：

```
# 我最喜欢的几条视频号
https://channels.weixin.qq.com/finder-preview/pages/feed?...&token=...&eid=...
https://channels.weixin.qq.com/finder-preview/pages/feed?...&token=...&eid=...
```

然后：

```bash
python3 scripts/sph_batch.py urls.txt --out-dir ./sph-downloads --workers 2
```

### 只预览不下（防止下到 1GB 大文件）

```bash
python3 scripts/sph_batch.py '<feed页URL>' --dry-run
```

## 特性

- **免费**：不依赖付费解析服务
- **批量**：URL 列表一次跑完，并发可配（默认 2，避免触发风控）
- **断点续传**：中断后原样重跑即可接上
- **指纹去重**：用 `eid` 识别同一视频，跨次运行自动跳过已下载的
- **元数据**：每条视频旁生成 `.meta.json`（标题/时间/文件名，不含凭证）
- **失败清单**：失败项写入 `failed.txt`，方便重试

## 在 WorkBuddy 里怎么用（推荐）

装好 Skill 后，直接用自然语言：

- 「把这条视频号视频下载下来：`<feed页URL>`」
- 「批量下载 urls.txt 里的视频号视频」
- 「先看看这条视频多大，再决定要不要下」

Skill 会自动判断输入类型、调用脚本、核对文件并交付路径。

## 边界与常见问题

| 现象 | 原因 | 处理 |
|------|------|------|
| 只给了短链，没拿到视频 | 短链本身不下发视频流 | 按上面"首次准备"点一次卡片拿 feed URL |
| `permission verification failed` | token 过期或缺 `origin` 头 | 重新点卡片拿新 URL |
| 提示 token 可能过期 | 会话失效 | 重新扫码登录元宝 |
| 文件不完整 | 网络中断 | 原样重跑，断点续传会接上 |

**不能做的事**（已实测，别再试）：短链 + token 只能拿元数据；`dynamicExportId` 不能换直链；yt-dlp 不支持视频号短链。详见 [references/api_reference.md](references/api_reference.md)。

## 许可

MIT —— 随便用，改了记得也开源。

## 致谢

接口行为通过实测还原，感谢开源社区对视频号预览页的分析。
