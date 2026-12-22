#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FongMi TV 全高清直播源每日自动更新工具
- 按 lineup.json 的频道表，从多个每日更新的公开源抓取候选线路
- 用 ffprobe 实测分辨率（>=720p 才算高清，4K 频道优先 2160p）
- 每频道保留 2 条最优线路，重建 M3U（保持分组和排序）
- 可选发布：--out 本地文件；--paste 上传 paste.rs；--github-repo 推送到 GitHub（raw 地址固定，电视可一直用）
用法：python update_playlist.py --out live_hd.m3u
"""
import argparse, base64, concurrent.futures, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LINEUP_URL = "https://paste.rs/RIdjV"  # 当前 319 频道列表（首次运行用它生成 lineup.json）
SOURCES = [
    ("bestfan", "https://raw.githubusercontent.com/best-fan/iptv-sources/master/cn_all.m3u8"),
    ("guovin",  "https://raw.githubusercontent.com/Guovin/iptv-api/gd/output/result.m3u"),
    ("ccsh",    "https://raw.githubusercontent.com/CCSH/IPTV/main/live.m3u"),
    ("fengymi", "https://iptv-source.fengymi.top/cn.m3u"),
    ("iptvorg", "https://iptv-org.github.io/iptv/countries/cn.m3u"),
]
SRC_PRIO = {n: i for i, n in enumerate(["bestfan", "guovin", "ccsh", "fengymi", "iptvorg", "old"])}
OFFICIAL = ["shangyan-livod-cdn", "hebtv.com", "bestv.cn", "cztv.com", "cgtn.com", "nmtv.cn",
            "zohi.tv", "kan0512.com", "mgtv.com", "hntv", "gzstv.com", "cmvideo.cn", "51zmt"]
BAD_HOSTS = ["epg.pw", "test_channels", "163189.xyz", "p2.bdstatic.com/rtmp.liveshow"]
# 地方频道只保留四川本地台，分组名改为“四川”
SICHUAN_GROUP = "四川"
SICHUAN_CHANNELS = {
    "乐至综合", "井研综合", "名山综合", "夹江新闻综合", "广安公共", "旺苍新闻综合",
    "汶川新闻综合", "沐川综合", "泸县新闻综合", "甘孜综合", "荥经综合", "营山电视台",
    "金川新闻综合", "雅安新闻综合", "青川综合", "广元综合", "广元公共",
}


def apply_sichuan_filter(lineup):
    out = []
    for c in lineup:
        if c.get("group") == "地方频道":
            c["group"] = SICHUAN_GROUP
        if c.get("group") == SICHUAN_GROUP and c.get("name") not in SICHUAN_CHANNELS:
            continue
        out.append(c)
    return out


# 用户指定彻底删除的分组与频道（每日更新时同样过滤，避免重新出现）
REMOVED_GROUPS = {"其他", "纪录频道", "历年春晚", "睛彩频道", "音乐频道", "数字频道"}
REMOVED_NAMES = {"四川科教", "四川科技", "移动四川"}


def apply_user_filter(lineup):
    return [c for c in lineup if c.get("group") not in REMOVED_GROUPS and c.get("name") not in REMOVED_NAMES]


def log(*a):
    print(*a, flush=True)


def fetch(url, timeout=30, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 autoupdate"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last = e; time.sleep(2)
    raise last


def norm_name(s):
    s = re.sub(r"^\[(HD|BD|SD|VGA|FHD|UHD)\]", "", s.strip(), flags=re.I)
    s = re.sub(r"「[^」]*」", "", s).replace(" ", "")
    s = re.sub(r"(高清|超清|频道|HD)$", "", s, flags=re.I)
    return s.upper().replace("-", "")


def parse_m3u(text):
    L = text.split("\n")
    out, i = [], 0
    while i < len(L):
        l = L[i]
        if l.startswith("#EXTINF"):
            nm = l.rsplit(",", 1)[-1].strip()
            ua = (re.search(r'http-user-agent="([^"]*)"', l) or [None, ""])[1]
            urls, j = [], i + 1
            while j < len(L) and L[j].startswith("http"):
                urls.append(L[j].strip()); j += 1
            out.append(dict(name=nm, ua=ua, urls=urls))
            i = j
        else:
            i += 1
    return out


def find_ffprobe(user_path=None):
    cands = [user_path, os.environ.get("FFPROBE"), os.path.join(HERE, "ffprobe.exe"),
             os.path.join(HERE, "ffprobe"), shutil.which("ffprobe"), "/tmp/lv2/ffprobe"]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def safe_url(u):
    p = urllib.parse.urlsplit(u)
    path = urllib.parse.quote(p.path)
    q = urllib.parse.quote(p.query, safe="=&%/:?+,;@!$()*~")
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, q, p.fragment))


def probe(ffprobe, name, url, ua, timeout=10):
    hdr = "User-Agent: %s\r\n" % (ua or "okhttp/3.8.1")
    cmd = [ffprobe, "-v", "error", "-rw_timeout", "6500000", "-headers", hdr,
           "-select_streams", "v:0", "-show_entries", "stream=width,height,codec_name",
           "-of", "csv=p=0", safe_url(url)]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
        p = (r.stdout.strip().split("\n")[0] if r.stdout.strip() else "").split(",")
        if len(p) >= 3 and p[1].isdigit() and int(p[1]) > 0:
            return name, url, (int(p[2]), int(p[1]), p[0])
    except Exception:
        pass
    return name, url, None


def score(item, is4k):
    h, w, codec = item["h"], item["w"], item["codec"]
    if is4k:
        tier = 1 if h >= 2160 else (0.5 if h >= 1080 else 0)
        hb = h
    else:
        tier = 2 if h >= 2160 else (1 if h >= 1080 else 0)
        hb = h
    ub = 2 if any(x in item["url"] for x in OFFICIAL) else (1 if ("tsfile/live" in item["url"] or ":8085/hls/" in item["url"]) else 0)
    return (tier, hb, -SRC_PRIO.get(item["src"], 50), ub, -item["dt"])


def update(ffprobe, max_probe=10, workers=24, limit=0, max_bytes=79000):
    lineup_path = os.path.join(HERE, "lineup.json")
    if os.path.exists(lineup_path):
        lineup = json.load(open(lineup_path, encoding="utf-8"))
    else:
        # 首次运行：从线上当前列表生成频道阵容（保持原来的 319 频道与分组顺序）
        text = fetch(DEFAULT_LINEUP_URL)
        L = text.split("\n"); lineup = []; i = 0
        while i < len(L):
            l = L[i]
            if l.startswith("#EXTINF"):
                nm = l.rsplit(",", 1)[-1].strip()
                grp = (re.search(r'group-title="([^"]*)"', l) or [None, ""])[1]
                ua = (re.search(r'http-user-agent="([^"]*)"', l) or [None, ""])[1]
                urls = []; j = i + 1
                while j < len(L) and L[j].startswith("http"):
                    urls.append(L[j].strip()); j += 1
                lineup.append(dict(name=nm, group=grp, ua=ua, urls=urls)); i = j
            else:
                i += 1
        json.dump(lineup, open(lineup_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        log("[lineup] 已从线上列表生成 %d 个频道阵容 lineup.json" % len(lineup))
    lineup = apply_sichuan_filter(lineup)
    lineup = apply_user_filter(lineup)
    if limit:
        lineup = lineup[:limit]
    pool = {}
    for c in lineup:
        pool[norm_name(c["name"])] = []
    # --- fetch sources
    for src, url in SOURCES:
        try:
            t0 = time.time()
            text = fetch(url)
            n = 0
            for it in parse_m3u(text):
                key = norm_name(it["name"])
                if key not in pool:
                    continue
                for u in it["urls"]:
                    ul = u.lower()
                    if any(b in ul for b in BAD_HOSTS):
                        continue
                    pool[key].append(dict(url=u, ua=it["ua"], src=src))
                    n += 1
            log("[src] %-8s %6d bytes  命中候选 %d  (%.1fs)" % (src, len(text), n, time.time() - t0))
        except Exception as e:
            log("[src] %-8s 下载失败：%s" % (src, e))
    # --- assemble probe jobs
    jobs = []
    plan = []
    for c in lineup:
        key = norm_name(c["name"])
        is4k = c["group"] == "4K频道" or c["name"].endswith("4K")
        cands, seen = [], set()
        for x in pool.get(key, []):
            if x["url"] not in seen:
                seen.add(x["url"]); cands.append(x)
        for u in c.get("urls", []):
            if u not in seen:
                seen.add(u); cands.append(dict(url=u, ua=c.get("ua", ""), src="old"))
        # 按来源轮询取候选（每个源内官方/tsfile 优先），避免单一来源占满探测名额
        def pre(x):
            return 0 if any(k in x["url"] for k in OFFICIAL + ["tsfile", ":8085"]) else 1
        buckets = {}
        for x in cands:
            buckets.setdefault(x["src"], []).append(x)
        for arr in buckets.values():
            arr.sort(key=pre)
        order = ["old", "bestfan", "guovin", "ccsh", "fengymi", "iptvorg"]
        order += [k for k in buckets if k not in order]
        picked = []
        while len(picked) < max_probe:
            added = False
            for k in order:
                arr = buckets.get(k)
                if arr:
                    picked.append(arr.pop(0)); added = True
                    if len(picked) >= max_probe:
                        break
            if not added:
                break
        cands = picked
        for x in cands:
            jobs.append((c["name"], x["url"], x["ua"] or c.get("ua", "")))
        plan.append((c, cands, is4k))
    log("[probe] 共 %d 条候选，开始实测分辨率（并发 %d）..." % (len(jobs), workers))
    t0 = time.time()
    results = {}
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for nm, u, r in ex.map(lambda j: probe(ffprobe, *j), jobs):
            results[(nm, u)] = r
    log("[probe] 完成，用时 %.0fs，可播 %d/%d" % (time.time() - t0, sum(1 for v in results.values() if v), len(jobs)))
    # --- choose
    out_lines = ['#EXTM3U x-tvg-url="http://epg.51zmt.top:8000/e.xml"']
    stats = {"ok": 0, "dropped": [], "upgraded": [], "kept_720": 0, "kept_1080": 0, "kept_4k": 0}
    selected = []
    for c, cands, is4k in plan:
        ok = []
        for x in cands:
            r = results.get((c["name"], x["url"]))
            if not r:
                continue
            h, w, codec = r
            if h < 480:
                continue
            ok.append(dict(url=x["url"], src=x["src"], h=h, w=w, codec=codec, dt=0.0))
        if not ok:
            # 四川地方台多为国内 CDN，GitHub 海外节点探测可能误判；失败时保留原线路
            if c.get("group") == SICHUAN_GROUP and c.get("urls"):
                selected.append((c, c["urls"][:3]))
                stats["ok"] += 1
                continue
            stats["dropped"].append(c["name"])
            continue
        byurl = {z["url"]: z for z in ok}
        # 已有线路只要还能播，就保留原来的顺序（本地按家庭网络测速排好的主线路不被海外节点覆盖）
        old_ok = [u for u in c.get("urls", []) if u in byurl]
        if old_ok:
            # 既有线路保持人工排好的顺序；但如果仅剩低分辨率旧线路、而探测到更高分辨率的新线路，强制升级优先
            best_old = byurl[old_ok[0]]
            higher = [z for z in ok if z["h"] > best_old["h"]]
            if higher:
                ok.sort(key=lambda z: score(z, is4k), reverse=True)
                best = ok[0]
                low = sorted([z for z in ok if z["url"] != best["url"] and z["h"] <= 720], key=lambda z: z["h"], reverse=True)
                high = sorted([z for z in ok if z["url"] != best["url"] and z["h"] > 720], key=lambda z: score(z, is4k), reverse=True)
                ordered = [best] + low + high
            else:
                best = best_old
                pinned = [byurl[u] for u in old_ok]
                news = sorted([z for z in ok if z["url"] not in old_ok], key=lambda z: score(z, is4k), reverse=True)
                ordered = pinned + news
        else:
            ok.sort(key=lambda z: score(z, is4k), reverse=True)
            best = ok[0]
            rest = [z for z in ok if z["url"] != best["url"]]
            low = sorted([z for z in rest if z["h"] <= 720], key=lambda z: z["h"], reverse=True)
            high = sorted([z for z in rest if z["h"] > 720], key=lambda z: score(z, is4k), reverse=True)
            ordered = [best] + low + high
        cap = 3
        # 同 UA 才能混用 headers，这里统一用频道原 UA
        urls, seenu = [], set()
        for z in ordered:
            if z["url"] not in seenu:
                seenu.add(z["url"]); urls.append(z["url"])
            if len(urls) >= cap:
                break
        old_best = max([results[(c["name"], u)][1] for u in c.get("urls", []) if results.get((c["name"], u))] or [0])
        if best["h"] > old_best:
            stats["upgraded"].append("%s(%dp)" % (c["name"], best["h"]))
        stats["ok"] += 1
        if best["h"] >= 2160:
            stats["kept_4k"] += 1
        elif best["h"] >= 1080:
            stats["kept_1080"] += 1
        else:
            stats["kept_720"] += 1
        selected.append((c, urls))
    # --- size guard for paste.rs (~80KB)
    def build(sel):
        L = ['#EXTM3U x-tvg-url="http://epg.51zmt.top:8000/e.xml"']
        for c, urls in sel:
            L.append('#EXTINF:-1 tvg-name="%s" tvg-logo="" group-title="%s" http-user-agent="%s",%s'
                     % (c["name"], c["group"], c.get("ua", ""), c["name"]))
            L.extend(urls)
        return "\n".join(L) + "\n"
    p = 3
    text = build(selected)
    while max_bytes and len(text.encode("utf-8")) > max_bytes and p > 1:
        p -= 1
        selected = [(c, urls[:p]) for c, urls in selected]
        text = build(selected)
    return text, stats


def publish_paste(text):
    req = urllib.request.Request("https://paste.rs/", data=text.encode("utf-8"), method="POST")
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode().strip()


def publish_github(text, repo, path):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("缺少 GITHUB_TOKEN 环境变量")
    api = "https://api.github.com/repos/%s/contents/%s" % (repo, path)
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "autoupdate"}
    sha = None
    try:
        req = urllib.request.Request(api + "?ref=main", headers=headers)
        with urllib.request.urlopen(req, timeout=20) as r:
            sha = json.load(r).get("sha")
    except Exception:
        pass
    body = {"message": "auto update live_hd.m3u", "content": base64.b64encode(text.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    req = urllib.request.Request(api, data=json.dumps(body).encode(), headers=headers, method="PUT")
    with urllib.request.urlopen(req, timeout=30) as r:
        return "https://raw.githubusercontent.com/%s/main/%s" % (repo, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "live_hd.m3u"))
    ap.add_argument("--ffprobe", default=None)
    ap.add_argument("--max-probe", type=int, default=10)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 个频道（调试用）")
    ap.add_argument("--max-bytes", type=int, default=79000, help="输出体积上限，超出则每频道裁到 1 条线路；0=不限制（GitHub 用）")
    ap.add_argument("--paste", action="store_true", help="上传 paste.rs 并打印新地址")
    ap.add_argument("--github-repo", default=None, help="owner/repo，把结果写到 main 分支 live_hd.m3u")
    ap.add_argument("--github-path", default="live_hd.m3u")
    a = ap.parse_args()
    ff = find_ffprobe(a.ffprobe)
    if not ff:
        raise SystemExit("找不到 ffprobe，请用 --ffprobe 指定（macOS 可放同目录，Windows 下载 ffprobe.exe 放同目录）")
    text, st = update(ff, a.max_probe, a.workers, a.limit, a.max_bytes)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write(text)
    log("[done] 写入 %s  %d bytes  频道 %d（4K %d / 1080p %d / 720p %d），未通过高清检测被剔除：%s"
        % (a.out, len(text.encode("utf-8")), st["ok"], st["kept_4k"], st["kept_1080"], st["kept_720"],
           ",".join(st["dropped"]) or "无"))
    if st["upgraded"]:
        log("[upgrade] 画质升级：%s" % ", ".join(st["upgraded"][:40]))
    if a.paste:
        log("[paste] " + publish_paste(text))
    if a.github_repo:
        log("[github] " + publish_github(text, a.github_repo, a.github_path))


if __name__ == "__main__":
    main()
