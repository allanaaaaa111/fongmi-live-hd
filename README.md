# FongMi 高清直播源 · 每日自动更新（乘风TV源）

**电视 FongMi TV 直播源固定地址（永远不变）：**

```
https://raw.githubusercontent.com/allanaaaaa111/fongmi-live-hd/main/live_hd.m3u
```

## FongMi 点播配置

```
https://raw.githubusercontent.com/allanaaaaa111/fongmi-live-hd/main/vod.json
```

- 已移除 KTV 点歌站点和 `ktv.js`
- 只保留精选影视源、官方源、短剧、动漫、本地播放
- 已清理实测失效的直连源，以及网盘/磁力/体育/听书/教育等非观影杂项
- `spider` 使用 qist 最新 jar，md5 已写入配置
- `lives` 只保留乘风TV直播源

## 影视仓 · 王二小点播镜像（自动同步）

```
https://raw.githubusercontent.com/allanaaaaa111/fongmi-live-hd/main/wang2xiao.json
```

- 每天北京时间 **05:10** 自动抓取王二小放牛娃配置，校验 JSON 有 `sites` 后再覆盖
- 抓取或校验失败就保留上一份可用文件，不会把坏内容提交上去
- 影视仓线路切换里填这个固定地址，线路名字可叫 `王二小-GitHub`
- 电视启动影视仓或刷新线路时会自动拉取这份文件，不用再改电视地址

## 更新方式

- GitHub Actions 每周日北京时间 **04:40** 自动运行
- 自动下载并解密乘风TV频道表 zip → 删除广告频道/广告线路 → 只保留 HTTP/HTTPS 线路
- 分组：央视+卫视→「省级频道」，其余省份→「地方频道」（四川在前）
- 已删除全部失效的斗鱼直播间线路（`120.26.72.137` 代理实测全部 404），不再输出「电视频道」
- 央视按台号合并去重（如 `CCTV-1HD` / `CCTV-1综合` → `CCTV-1`），只保留实测清晰度最高的线路（见 `cctv_quality.json`，17 个台为 1080p，CCTV-15 为当前源最高 800x600）
- 地方频道应用 `local_quality.json` 质量名单（已实测可用的线路）
- 额外补充「龙华」系列：电影/经典/偶像/日韩/戏剧/洋片 6 个置顶到「电影频道」，龙华卡通置顶到「儿童频道」
- 额外合并 `广东iptv频道/` 目录：把 130 个高清频道和 9 个 4K 频道统一追加为「广东iptv频道」分组，排在所有乘风分组之后，自动更新不会覆盖
- 更新后自动 commit 回仓库，电视上的 FongMi 使用固定 raw 地址，打开/刷新即可拿到最新内容

## 手动更新

仓库 **Actions** → `daily-update-live-hd` → **Run workflow**；或本地：

```bash
python3 build_cf_playlist.py --download --out live_hd.m3u --list-out 乘风TV频道清单.txt
```

## 文件

| 文件 | 作用 |
|---|---|
| `live_hd.m3u` | 电视使用的当前节目表 |
| `build_cf_playlist.py` | 下载乘风TV源、去广告、分组、应用质量名单 |
| `local_quality.json` | 地方频道实测保留的频道与对应可用线路 |
| `cctv_quality.json` | 央视频道实测最高清晰度线路（按台号去重） |
| `乘风TV频道清单.txt` | 可读频道清单 |
| `广东iptv频道/` | 广东移动 IPTV 高清/4K 源文件，自动合并为「广东iptv频道」分组 |
| `.github/workflows/daily-update.yml` | 每周日自动更新并提交 |
| `wang2xiao.json` | 影视仓「王二小」点播配置镜像 |
| `.github/workflows/sync-wang2xiao.yml` | 每天自动同步王二小配置并提交 |
| `sc_mobile_proxy_test.py` | 四川移动代理/组播实测脚本（`SC_MOBILE_PROXY=http://ip:port` 可指定代理） |

旧版 `update_playlist.py`、`lineup.json` 保留归档，不再由 Actions 调用。
