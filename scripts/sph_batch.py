#!/usr/bin/env python3
"""视频号批量下载器 —— 复用你自己的元宝登录态，零费用。

用法:
  # 单个视频（元宝点击卡片后跳转的 feed 页 URL）
  python3 sph_batch.py '<feed页URL>' --out-dir ./sph-downloads

  # 批量：每行一个 feed 页 URL 的文本文件
  python3 sph_batch.py urls.txt --out-dir ./sph-downloads --workers 2

  # 只解析不下载（预览标题/时长/直链有效性）
  python3 sph_batch.py '<feed页URL>' --dry-run

API: POST https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info
凭证来自 feed URL 的 token + eid，本脚本不存储凭证。
"""
import sys, os, json, re, time, argparse, urllib.parse, subprocess, concurrent.futures, threading, glob

API = "https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def parse_feed_url(url):
    """从 feed 页 URL 提取 token 和 exportId。返回 (token, eid, 是否sph短链)"""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    token = q.get("token", [""])[0]
    eid = q.get("eid", [""])[0]
    is_sph = "/sph" in urllib.parse.urlparse(url).path
    if not token and not is_sph:
        raise ValueError("URL 缺少 token —— 请用元宝点击视频卡片后跳转的 feed 页 URL")
    if is_sph and not eid:
        short = q.get("id", [""])[0] or urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        return token, short, True
    if not eid:
        raise ValueError("URL 缺少 eid")
    return token, eid, False


def api_post(payload, referer):
    body = json.dumps(payload, ensure_ascii=False)
    cmd = ["curl", "-sS", "--max-time", "40", "-X", "POST", API,
           "-H", "content-type: application/json",
           "-H", "origin: https://channels.weixin.qq.com",
           "-H", f"referer: {referer}", "-H", f"user-agent: {UA}",
           "--data-binary", "@-"]
    out = subprocess.run(cmd, input=body.encode("utf-8"), capture_output=True, check=True).stdout
    return json.loads(out)


def get_info(token, eid, is_sph):
    """调接口拿视频信息。sph 短链用 shortUri，feed 页用 exportId。"""
    payload = {"baseReq": {"generalToken": token}}
    payload["shortUri" if is_sph else "exportId"] = eid
    d = api_post(payload, "https://channels.weixin.qq.com/finder-preview/pages/feed")
    fi = (d.get("data") or {}).get("feedInfo") or {}
    url = ((fi.get("h264VideoInfo") or {}).get("videoUrl")
           or fi.get("videoUrl")
           or (fi.get("h265VideoInfo") or {}).get("videoUrl"))
    return fi, url


def safe_name(s, fallback="video"):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "", str(s or "")).strip()
    s = re.sub(r"\s+", " ", s)
    return s[:80] or fallback


def http_size(url):
    try:
        out = subprocess.run(
            ["curl", "-sS", "-I", "-L", "--max-time", "25", url],
            capture_output=True, check=True).stdout.decode("utf-8", "ignore")
        sizes = re.findall(r"(?i)content-length:\s*(\d+)", out)
        return int(sizes[-1]) if sizes else 0
    except Exception:
        return 0


def download(url, path, quiet=False):
    """断点续传下载。返回 (ok, message)。"""
    expected = http_size(url)
    if os.path.exists(path) and expected and os.path.getsize(path) == expected:
        return True, "已存在且完整，跳过"
    cmd = ["curl", "-sS", "-L", "--retry", "3", "--retry-delay", "2",
           "--max-time", "1800", "-C", "-", url, "-o", path,
           "-w", "%{http_code}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    code = r.stdout.strip()[-3:]
    if r.returncode != 0 or code not in ("200", "206"):
        return False, f"curl失败 code={code} err={r.stderr.strip()[:120]}"
    got = os.path.getsize(path) if os.path.exists(path) else 0
    if expected and got < expected:
        return False, f"文件不完整 {got}/{expected}"
    return True, f"{got/1024/1024:.1f}MB"


def scan_done(out_dir):
    """扫描已有 .meta.json，按 eid 指纹建索引，用于跨次运行去重。"""
    done = {}
    for mf in glob.glob(os.path.join(out_dir, "*.meta.json")):
        try:
            m = json.load(open(mf, encoding="utf-8"))
            eid = m.get("eid")
            vp = os.path.join(out_dir, m.get("file", ""))
            if eid and os.path.exists(vp) and os.path.getsize(vp) > 0:
                done[eid] = vp
        except Exception:
            continue
    return done


def process_one(item, idx, out_dir, dry_run=False, keep_meta=True, done=None, path_lock=None):
    url = item.strip()
    if not url or url.startswith("#"):
        return None
    tag = f"[{idx}]"
    try:
        token, eid, is_sph = parse_feed_url(url)
        if done is not None and eid in done:
            return {"ok": True, "tag": tag, "title": os.path.basename(done[eid]),
                    "msg": "已下载过（eid 指纹命中），跳过", "path": done[eid]}
        fi, video_url = get_info(token, eid, is_sph)
        title = safe_name(fi.get("description"), f"video_{idx:03d}")
        if not video_url:
            if is_sph:
                return {"ok": False, "tag": tag, "title": title,
                        "msg": "短链接口不下发视频流；请在元宝点开视频卡片，用跳转后的 feed 页 URL"}
            return {"ok": False, "tag": tag, "title": title, "msg": "接口未返回 videoUrl（token 可能过期）"}
        if dry_run:
            size = http_size(video_url)
            return {"ok": True, "tag": tag, "title": title, "dry": True,
                    "msg": f"直链有效，预估 {size/1024/1024:.1f}MB"}
        # 临界区：路径分配 + 登记指纹，避免并发重复下载同一视频
        with path_lock:
            if eid in done:
                return {"ok": True, "tag": tag, "title": title,
                        "msg": "已下载过（eid 指纹命中），跳过", "path": done[eid]}
            path = os.path.join(out_dir, f"{title}.mp4")
            n = 2
            while os.path.exists(path) and os.path.getsize(path) > 0:
                path = os.path.join(out_dir, f"{title}_{n}.mp4")
                n += 1
            if keep_meta:
                done[eid] = path  # 先占位，下载失败时不写 meta，下次仍会重试
        ok, msg = download(video_url, path)
        result = {"ok": ok, "tag": tag, "title": title, "msg": msg,
                  "path": os.path.abspath(path) if ok else None}
        if ok and keep_meta:
            meta = {"title": title, "description": fi.get("description"),
                    "createtime": fi.get("createtime"), "file": os.path.basename(path),
                    "eid": eid, "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S")}
            with open(os.path.splitext(path)[0] + ".meta.json", "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        return result
    except Exception as e:
        return {"ok": False, "tag": tag, "msg": f"{type(e).__name__}: {e}"}


def main():
    ap = argparse.ArgumentParser(description="视频号批量下载器（免付费，复用元宝登录态）")
    ap.add_argument("input", help="feed 页 URL，或每行一个 URL 的文本文件")
    ap.add_argument("--out-dir", default="./sph-downloads", help="输出目录")
    ap.add_argument("--workers", type=int, default=2, help="并发数，默认2（过高易触发风控）")
    ap.add_argument("--dry-run", action="store_true", help="只解析不下载")
    ap.add_argument("--no-meta", action="store_true", help="不写 .meta.json")
    args = ap.parse_args()

    if os.path.isfile(args.input):
        with open(args.input, encoding="utf-8") as f:
            urls = [x.strip() for x in f if x.strip() and not x.strip().startswith("#")]
    else:
        urls = [args.input]

    os.makedirs(args.out_dir, exist_ok=True)
    print(f"任务数: {len(urls)} | 输出: {os.path.abspath(args.out_dir)} | 并发: {args.workers}")

    done = {} if args.dry_run or args.no_meta else scan_done(args.out_dir)
    if done:
        print(f"已有 {len(done)} 条带指纹的记录，重复项将自动跳过")
    path_lock = threading.Lock()
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = [ex.submit(process_one, u, i + 1, args.out_dir, args.dry_run,
                          not args.no_meta, done, path_lock)
                for i, u in enumerate(urls)]
        for fut in concurrent.futures.as_completed(futs):
            r = fut.result()
            if r:
                results.append(r)
                icon = "OK" if r["ok"] else "FAIL"
                print(f"{r['tag']} {icon} {r.get('title','')[:36]} :: {r['msg']}")

    okn = sum(1 for r in results if r["ok"])
    print(f"\n完成: {okn}/{len(results)} 成功")
    fails = [r for r in results if not r["ok"]]
    if fails:
        fp = os.path.join(args.out_dir, "failed.txt")
        with open(fp, "w", encoding="utf-8") as f:
            for r in fails:
                f.write(f"{r['tag']} {r.get('title','')} :: {r['msg']}\n")
        print(f"失败清单: {fp}")
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
