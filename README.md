# FongMi 高清直播源 · 每日自动更新

**电视 FongMi TV 直播源固定地址（永远不变）：**

```
https://raw.githubusercontent.com/allanaaaaa111/fongmi-live-hd/main/live_hd.m3u
```

## 工作原理

- GitHub Actions 每天北京时间 **04:40** 自动运行 `update_playlist.py`
- 抓取多个每日更新的公开直播源 → 用 ffprobe 实测每条线路分辨率 → 只保留 ≥720p（4K 频道优先 2160p）→ 按 `lineup.json` 的 319 个频道阵容重建 `live_hd.m3u`（每频道最多 2 条线路，保持原分组和排序）
- 更新后自动 commit 回仓库，raw 地址内容随之变化
- 家里电视上的 FongMi TV 只要打开（冷启动）或直播页菜单点「刷新」，就会从上面的固定地址拉到当天最新列表，不用再改地址

## 文件说明

| 文件 | 作用 |
|---|---|
| `live_hd.m3u` | 当前可用的 319 频道全高清直播列表（每日自动覆盖更新） |
| `update_playlist.py` | 主程序：抓源、测分辨率、重建 M3U |
| `lineup.json` | 频道阵容表（319 频道；可手动增删频道名/分组/保留线路/UA） |
| `.github/workflows/daily-update.yml` | 定时任务：每天 04:40（北京时间）自动运行并提交 |

## 手动触发 / 手动更新

- 网页：仓库 **Actions** → `daily-update-live-hd` → **Run workflow**
- 本地（需要 ffprobe）：

```bash
python3 update_playlist.py --out live_hd.m3u --max-probe 10 --workers 24 --max-bytes 0
```

## 规则

- 分辨率 ≥720p 才算高清；4K 频道组优先 2160p
- 每个频道保留最多 2 条最优线路（不同线路可切换）
- 内置抓取源：best-fan、Guovin/iptv-api、CCSH/IPTV、fengymi、iptv-org
- 想固定某个频道/增加频道：编辑 `lineup.json`（name/group/ua/urls），提交后下次运行按新阵容生成
