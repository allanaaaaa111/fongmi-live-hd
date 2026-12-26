#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把乘风TV的 zztv_all_gdyd.txt 转成 FongMi 可用的 M3U（预览版）。
- 保留乘风分类顺序，合并重复的 #genre# 分段
- 删除广告频道/广告线路（ad.m3u8、818.m3u8）
- 只保留 HTTP/HTTPS 线路（FongMi 不支持 kdsvod/rtmp/htmlplay）
- 分组：央视+卫视 -> 省级频道；其余省份 -> 地方频道（四川优先）；
        斗鱼直播间代理已失效，当前全部不输出
"""
import argparse, collections, re, json, os, urllib.request, zipfile, shutil, tempfile

CFTV_ZIP_URL = 'http://205.185.127.175:88/api/zip/zipzztv/202609301135/zztv_all_gdyd_62af6dc25d9c841aa039976b1e638938.zip'
CFTV_ZIP_PASSWORD = 'DDs@libkajkDJ#xktv'

AD_NAMES = re.compile(r'^(休闲推荐|日用百货|随心看|热门推荐|今日热销|乐享好物|猜你喜欢|新品特惠|跟我学养生|精品推荐)\d*$')
AD_URL_PARTS = ('/ad.m3u8', '/ad.', '?id=ad', '&id=ad', 'live.enai1.cn/playlist/818.m3u8')
CCTV_NAME_RE = re.compile(r'^CCTV[- ]?(\d{1,2})(\+)?', re.I)

# 额外补充频道：龙华系列（独立 HLS 源，放在对应分组最前面）
EXTRA_CHANNELS = [
    ('电影频道', '龙华电影', ['https://8.fast.hidns.vip/163189/lhdy']),
    ('电影频道', '龙华经典', ['https://8.fast.hidns.vip/163189/lhjd']),
    ('电影频道', '龙华偶像', ['https://8.fast.hidns.vip/163189/lhox']),
    ('电影频道', '龙华日韩', ['https://8.fast.hidns.vip/163189/lhrh']),
    ('电影频道', '龙华戏剧', ['https://8.fast.hidns.vip/163189/lhxj']),
    ('电影频道', '龙华洋片', ['https://8.fast.hidns.vip/163189/lhyp']),
    ('儿童频道', '龙华卡通', ['https://8.fast.hidns.vip/163189/lhkt']),
]

GD_IPTV_GROUP = '广东iptv频道'
GD_IPTV_FILES = (
    '广东移动IPTV_央视+卫视+广东高清.m3u',
    '广东移动IPTV_4K频道.m3u',
)

# 斗鱼代理 120.26.72.137 已全部返回 404，暂时不再输出斗鱼直播间
ENABLE_DOUYU = False


def cctv_key(name):
    """把 CCTV-1HD / CCTV-1综合 / CCTV-13新闻 统一成 CCTV-1 / CCTV-13。"""
    m = CCTV_NAME_RE.match(name.strip())
    if not m:
        return None
    num = int(m.group(1))
    if not 1 <= num <= 17:
        return None
    return 'CCTV-5+' if num == 5 and m.group(2) else f'CCTV-{num}'


def load_cctv_quality(path):
    if not path or not os.path.exists(path):
        return {}
    raw = json.load(open(path, encoding='utf-8'))
    out = {}
    for key, val in raw.items():
        urls = val.get('urls', []) if isinstance(val, dict) else val
        out[key] = [clean_url(u) for u in urls if u]
    return out

KID_KW = ['儿童','少儿','动画','动漫','卡通','儿歌','宝宝','亲子','早教','益智','童年','海绵宝宝',
          '灌篮','樱木花道','奥特曼','哆啦','蜡笔小新','猫和老鼠','熊出没','小猪佩奇','汪汪队',
          '超级飞侠','宝宝巴士','米小圈','贝乐虎','托马斯','巴布','朵拉','小马宝莉','二次元','补番',
          '番剧','萌小鬼','动漫画']
TV_KW = ['电视剧','剧集','连续剧','国产剧','港剧','美剧','韩剧','老剧','神剧','武侠剧','古装剧',
         '剧场','电视剧场']
MOVIE_KW = ['电影','影院','大片','影视','影评','看片','片荒','片片','港片','西片','动作片','喜剧片',
            '恐怖片','科幻片','爱情片','战争片','悬疑片','犯罪片','说电影','侃大片','看电影','聊电影',
            '电影最top','电影世界','电影黑匣子','电影推荐','好片','佳片','片单','院线','丧尸片',
            '僵尸片','武侠片','纪录片','解说']

def is_direct(u):
    u = u.strip()
    if not (u.startswith('http://') or u.startswith('https://')):
        return False
    if '@@' in u:
        u = u.split('@@', 1)[0].strip()
    if any(p in u for p in AD_URL_PARTS):
        return False
    return not any(ch.isspace() for ch in u)

def clean_url(u):
    return u.split('@@', 1)[0].strip()


DOUYU_BLOCK = ['主播','直播间','日常','生活','聊天','情感','交友','相亲','颜值','美女','帅哥','御姐','声优',
    '唱歌','听歌','点歌','音乐','mv','舞蹈','跳舞','瑜伽','健身','训练','篮球','足球','体育','户外','旅游',
    '旅行','骑行','摩旅','房车','床车','赶海','钓鱼','垂钓','捕鱼','美食','做饭','吃播','探店','逛吃','宠物',
    '萌宠','搞笑','段子','娱乐','八卦','明星','时尚','穿搭','美妆','护肤','教学','课堂','英语','科普','知识',
    '读书','小说','故事','职场','商业','财经','股票','数码','科技','汽车','摩托车','农村','乡村','随拍','vlog',
    '生存','露营','徒步','探险','游戏','王者','荣耀','英雄联盟','吃鸡','和平精英','穿越火线','地下城','原神',
    '梦幻西游','dota','刀塔','桌游','麻将','斗地主']

def is_douyu_keep(name):
    low = name.lower()
    if any(k.lower() in low for k in DOUYU_BLOCK):
        return False
    if any(k.lower() in low for k in KID_KW):
        return True
    if any(k.lower() in low for k in TV_KW):
        return True
    if any(k.lower() in low for k in MOVIE_KW):
        return True
    if '解说' in name:
        return True
    if any(k in name for k in ['三国','神剧','经典剧','老剧','顺才少爷','海绵']):
        return True
    return False

def classify_douyu(name):
    if any(k in name for k in KID_KW):
        return '儿童频道'
    if any(k in name for k in TV_KW):
        return '电视频道'
    if any(k.lower() in name.lower() for k in MOVIE_KW):
        return '电影频道'
    return '电视频道'

def download_source(workdir=None, url=None):
    """下载并解密乘风TV最新频道表 zip，返回解压后的 txt 路径。"""
    url = url or os.environ.get('CFTV_ZIP_URL') or CFTV_ZIP_URL
    workdir = workdir or os.path.join(tempfile.gettempdir(), 'cf_tv_auto')
    os.makedirs(workdir, exist_ok=True)
    zpath = os.path.join(workdir, 'cftv.zip')
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=90) as r, open(zpath, 'wb') as f:
        shutil.copyfileobj(r, f)
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.txt') and not n.startswith('__MACOSX')]
        if not names:
            raise RuntimeError('zip 里没有 txt 频道表')
        data = z.read(names[0], pwd=CFTV_ZIP_PASSWORD.encode('utf-8'))
    out = os.path.join(workdir, 'zztv_all_gdyd.txt')
    open(out, 'wb').write(data)
    return out, len(data)

def parse_source(path):
    cats = collections.OrderedDict()   # category -> ordered names
    urls = collections.OrderedDict()   # (category, name) -> URLs
    current = None
    removed_ads = skipped_other = 0
    with open(path, encoding='utf-8', errors='ignore') as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.endswith('#genre#'):
                current = line[:-7].rstrip(',').strip()
                cats.setdefault(current, [])
                continue
            if ',' not in line or current is None:
                continue
            name, url = line.split(',', 1)
            name, url = name.strip(), url.strip()
            if not name or not url:
                continue
            if AD_NAMES.match(name) or any(p in url for p in AD_URL_PARTS):
                removed_ads += 1
                continue
            if not is_direct(url):
                skipped_other += 1
                continue
            key = (current, name)
            if name not in cats[current]:
                cats[current].append(name)
            lst = urls.setdefault(key, [])
            cu = clean_url(url)
            if cu not in lst:
                lst.append(cu)
    return cats, urls, removed_ads, skipped_other

def regroup(cats, urls, cctv_quality=None):
    """返回新的 groups: group -> [(channel_name, [urls])]"""
    groups = collections.OrderedDict()
    cctv_quality = cctv_quality or {}

    def add(group, name, us):
        if us:
            groups.setdefault(group, []).append((name, us))

    # 1) 央视 + 卫视 -> 省级频道
    # 央视按台号合并（CCTV-1HD / CCTV-1综合 -> CCTV-1），再用实测最高清晰度线路替换。
    cctv_order = []
    cctv_urls = collections.OrderedDict()
    other_top = []
    for cat in ('央视', '卫视'):
        for name in cats.get(cat, []):
            us = urls.get((cat, name), [])
            if not us:
                continue
            key = cctv_key(name)
            if not key:
                other_top.append((name, us))
                continue
            if key not in cctv_urls:
                cctv_order.append(key)
                cctv_urls[key] = []
            for u in us:
                if u not in cctv_urls[key]:
                    cctv_urls[key].append(u)

    for key in cctv_order:
        merged = cctv_urls[key]
        preferred = cctv_quality.get(key)
        selected = [u for u in preferred if u in merged] if preferred else []
        add('省级频道', key, selected or merged)
    for name, us in other_top:
        add('省级频道', name, us)

    # 2) 地方频道：四川最先，其余省份按原顺序
    province_cats = [c for c in cats if c not in ('央视', '卫视', '斗鱼')]
    if '四川' in province_cats:
        province_cats.remove('四川')
        province_cats.insert(0, '四川')
    seen_local = set()
    for cat in province_cats:
        for name in cats.get(cat, []):
            if name in seen_local:  # 合并后同名只保留第一次出现
                continue
            seen_local.add(name)
            add('地方频道', name, urls.get((cat, name), []))

    # 3) 斗鱼 -> 电视频道 / 电影频道 / 儿童频道（当前代理失效，ENABLE_DOUYU=False 时不输出）
    buckets = collections.OrderedDict((k, []) for k in ('电视频道', '电影频道', '儿童频道'))
    if ENABLE_DOUYU:
        for name in cats.get('斗鱼', []):
            us = urls.get(('斗鱼', name), [])
            if not us or not is_douyu_keep(name):
                continue
            buckets[classify_douyu(name)].append((name, us))
    # 额外频道放在对应分组最前面；同名已存在时不重复添加
    extra_by_group = collections.defaultdict(list)
    for group, name, us in EXTRA_CHANNELS:
        if group in buckets:
            extra_by_group[group].append((name, us))
    for g, items in extra_by_group.items():
        existing = {name for name, _ in buckets[g]}
        buckets[g] = [it for it in items if it[0] not in existing] + buckets[g]
    for g in ('电视频道', '电影频道', '儿童频道'):
        if buckets[g]:
            groups[g] = buckets[g]
    return groups

def load_gd_iptv_channels(dir_path):
    """读取独立目录里的广东移动 IPTV M3U，统一合并到「广东iptv频道」分组。"""
    channels = collections.OrderedDict()
    if not dir_path or not os.path.isdir(dir_path):
        return []
    for filename in GD_IPTV_FILES:
        path = os.path.join(dir_path, filename)
        if not os.path.exists(path):
            continue
        current = None
        urls = []

        def flush():
            nonlocal current, urls
            if current and urls:
                existing = channels.setdefault(current, [])
                for u in urls:
                    if u not in existing:
                        existing.append(u)
            current, urls = None, []

        with open(path, encoding='utf-8', errors='ignore') as f:
            for raw in f:
                line = raw.strip()
                if not line:
                    continue
                if line.startswith('#EXTINF'):
                    flush()
                    current = line.rsplit(',', 1)[-1].strip()
                    if not current:
                        current = (re.search(r'tvg-name="([^"]*)"', line) or [None, ''])[1].strip() or None
                elif not line.startswith('#') and current:
                    urls.append(line)
        flush()
    return [(name, us) for name, us in channels.items() if us]


def write_m3u(groups, out_path):
    ch = ln = 0
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('#EXTM3U x-tvg-url="http://epg.51zmt.top:8000/e.xml"\n')
        for group, items in groups.items():
            for name, us in items:
                ch += 1; ln += len(us)
                f.write(f'#EXTINF:-1 tvg-name="{name}" tvg-logo="" group-title="{group}" http-user-agent="",{name}\n')
                for u in us:
                    f.write(u + '\n')
    return ch, ln

def write_list(groups, out_path):
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('乘风TV节目表 · 预览清单\n（括号内为该频道线路数）\n\n')
        for group, items in groups.items():
            f.write(f'【{group}】{len(items)} 个频道 / {sum(len(us) for _,us in items)} 条线路\n')
            f.write('、'.join(f'{n}({len(us)})' for n, us in items) + '\n\n')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input', nargs='?', default='/tmp/cf_new/zztv_all_gdyd.txt')
    ap.add_argument('--download', action='store_true', help='自动下载并解密乘风TV源 zip')
    ap.add_argument('--out', default='乘风TV节目表_预览.m3u')
    ap.add_argument('--list-out', default='乘风TV频道清单_预览.txt')
    ap.add_argument('--quality', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'local_quality.json'))
    ap.add_argument('--cctv-quality', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cctv_quality.json'))
    ap.add_argument('--gd-iptv-dir', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '广东iptv频道'))
    args = ap.parse_args()
    input_path = args.input
    if args.download:
        input_path, nbytes = download_source()
        print('已下载乘风TV源:', input_path, nbytes, 'bytes')
    cats, urls, removed_ads, skipped = parse_source(input_path)
    groups = regroup(cats, urls, load_cctv_quality(args.cctv_quality))
    if os.path.exists(args.quality):
        q = json.load(open(args.quality, encoding='utf-8'))
        kept, dropped = [], 0
        for name, us in groups.get('地方频道', []):
            good = q.get(name)
            if good:
                kept.append((name, good))
            else:
                dropped += 1
        groups['地方频道'] = kept
        print('地方频道质量过滤: 保留', len(kept), '删除打不开/过慢频道', dropped)
    gd_items = load_gd_iptv_channels(args.gd_iptv_dir)
    if gd_items:
        groups[GD_IPTV_GROUP] = gd_items
        print('广东iptv频道: 合并', len(gd_items), '个频道 /', sum(len(us) for _, us in gd_items), '条线路')
    ch, ln = write_m3u(groups, args.out)
    write_list(groups, args.list_out)
    print('删广告条目:', removed_ads, '跳过非HTTP条目:', skipped)
    print('输出:', ch, '个频道 /', ln, '条线路')
    for g, items in groups.items():
        print(f'  {g}: {len(items)} 个频道 / {sum(len(us) for _,us in items)} 条线路')
    # 线路数分布
    dist = collections.Counter(len(us) for items in groups.values() for _, us in items)
    print('每频道线路数分布:', dict(sorted(dist.items())[:10]), '... 最多', max(dist))

if __name__ == '__main__':
    main()
