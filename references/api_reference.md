# 视频号下载 API 参考（实测验证 2026-12-09）

## 核心接口

`POST https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info`

必需请求头：
- `content-type: application/json`
- `origin: https://channels.weixin.qq.com`  ← 缺这个会 403 permission verification failed
- `referer: https://channels.weixin.qq.com/finder-preview/pages/feed`
- `user-agent: Chrome 常规 UA`

## 请求体（两种模式）

模式 A — feed 页（能拿直链）：
```json
{"baseReq":{"generalToken":"<token>"},"exportId":"export/UzFf..."}
```

模式 B — sph 短链（只能拿元数据，无直链）：
```json
{"baseReq":{"generalToken":"<token>"},"shortUri":"<短链ID>"}
```

## 凭证来源

用户操作流程（唯一需要人工的步骤）：
1. 浏览器登录 `https://yuanbao.tencent.com`（微信扫码，一次即可，登录态保持数周）
2. 把视频号分享链接 `https://weixin.qq.com/sph/...` 发给元宝
3. 等元宝生成视频卡片，**点击卡片**
4. 浏览器跳转到 `https://channels.weixin.qq.com/finder-preview/pages/feed?...&token=...&eid=...`
5. 复制这个完整 URL —— 里面 `token` 和 `eid` 就是凭证

## 凭证特性（实测）

| 参数 | 作用域 | 说明 |
|------|--------|------|
| token | 账号级 | 一个 token 可配不同 exportId 使用；有失效期，过期需重新点卡片 |
| eid/exportId | 视频级 | 每个视频独有，藏在 feed 页 URL 的 `eid` 参数 |

## 返回字段

`data.feedInfo` 中：

| 字段 | 用途 |
|------|------|
| `h264VideoInfo.videoUrl` | 首选直链，兼容性最好 |
| `videoUrl` | 默认直链 |
| `h265VideoInfo.videoUrl` | H265 直链，体积更小但部分设备不支持 |
| `description` | 视频标题 |
| `createtime` | 发布时间 |
| `picInfo` / `coverUrl` | 封面图 |

视频直链域名 `finder.video.qq.com`，返回 `video/mp4`，支持 `Accept-Ranges: bytes`（断点续传）。

## 不能做的事（已验证失败，别再试）

- 短链 `sph` + token 只能拿标题/封面，**拿不到 videoUrl**
- `sceneInfo.dynamicExportId` 不能当 exportId 换直链（返回空 feedInfo）
- yt-dlp 不支持视频号短链（Unsupported URL）
- 无 token 调接口 → `permission verification failed`
- 缺 `origin` 头 → 403
- 元宝对话让它"解析视频" → 它回复需上传文件，不会给直链

## 边界

- 本技能只下载**你自己有权限观看**的视频，不绕过任何付费墙或平台风控
- token 是用户自己的会话凭证，脚本不存储、不外传
- token 失效时，引导用户重新在元宝点一次卡片拿新 URL
