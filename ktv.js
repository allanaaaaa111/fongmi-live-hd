import {Spider, page} from "catvod";

const UA = "Mozilla/5.0 (Linux; Android 9; TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36";
const HEAD = {"User-Agent": UA, "Referer": "https://www.bilibili.com/"};

const CATS = [
    {type_id: "hot", type_name: "🔥 热门KTV", kw: "KTV伴奏 热门"},
    {type_id: "classic", type_name: "经典老歌", kw: "经典老歌 KTV伴奏"},
    {type_id: "duet", type_name: "情歌对唱", kw: "情歌对唱 KTV伴奏"},
    {type_id: "cantonese", type_name: "粤语经典", kw: "粤语经典 KTV伴奏"},
    {type_id: "hokkien", type_name: "闽南语", kw: "闽南语 KTV伴奏"},
    {type_id: "male", type_name: "男声伴奏", kw: "男声 KTV伴奏"},
    {type_id: "female", type_name: "女声伴奏", kw: "女声 KTV伴奏"},
    {type_id: "jay", type_name: "周杰伦", kw: "周杰伦 KTV伴奏"},
    {type_id: "jj", type_name: "林俊杰", kw: "林俊杰 KTV伴奏"},
    {type_id: "eason", type_name: "陈奕迅", kw: "陈奕迅 KTV伴奏"},
    {type_id: "jacky", type_name: "张学友", kw: "张学友 KTV伴奏"},
    {type_id: "andy", type_name: "刘德华", kw: "刘德华 KTV伴奏"},
    {type_id: "teresa", type_name: "邓丽君", kw: "邓丽君 KTV伴奏"},
    {type_id: "faye", type_name: "王菲", kw: "王菲 KTV伴奏"},
    {type_id: "mayday", type_name: "五月天", kw: "五月天 KTV伴奏"},
    {type_id: "80s", type_name: "80后回忆", kw: "80后经典歌曲 KTV"},
    {type_id: "90s", type_name: "90后回忆", kw: "90后经典歌曲 KTV"},
    {type_id: "red", type_name: "红歌", kw: "红歌 KTV伴奏"},
    {type_id: "kids", type_name: "儿歌", kw: "儿歌 KTV伴奏"},
    {type_id: "english", type_name: "英文经典", kw: "英文经典 KTV伴奏"}
];

const CATMAP = {};
for (const c of CATS) CATMAP[c.type_id] = c;

function clean(s) {
    return String(s == null ? "" : s)
        .replace(/<[^>]*>/g, "")
        .replace(/&amp;/g, "&")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&nbsp;/g, " ")
        .trim();
}

function cover(p) {
    p = String(p == null ? "" : p);
    if (p.indexOf("//") === 0) return "https:" + p;
    return p;
}

export default class Ktv extends Spider {
    cache = {};

    init(ext) {}

    async searchApi(kw, pg) {
        const url = "https://api.bilibili.com/x/web-interface/search/type?search_type=video&keyword=" +
            encodeURIComponent(kw) + "&page=" + encodeURIComponent(String(pg || 1)) +
            "&page_size=20&order=totalrank";
        const d = await this.net.json(url, {headers: HEAD, timeout: 10000});
        if (!d || d.code !== 0) throw new Error("KTV搜索失败: " + ((d && d.message) || (d && d.code) || "empty"));
        const arr = (d.data && d.data.result) || [];
        const out = [];
        for (const it of arr) {
            if (!it || !it.bvid) continue;
            out.push({
                vod_id: it.bvid,
                vod_name: clean(it.title),
                vod_pic: cover(it.pic),
                vod_remarks: String(it.duration || "") + (it.author ? " · " + clean(it.author) : ""),
                type_name: clean(it.typename || "")
            });
        }
        return out;
    }

    async homeContent(filter) {
        return {class: CATS.map(c => ({type_id: c.type_id, type_name: c.type_name}))};
    }

    async categoryContent(tid, pg, filter, extend) {
        const c = CATMAP[tid] || CATS[0];
        let kw = c.kw;
        if (extend && extend.kw) kw = c.kw + " " + extend.kw;
        const items = await this.searchApi(kw, pg || 1);
        return page(items, pg || 1, 20);
    }

    async searchContent(key, quick, pg) {
        let k = clean(key);
        if (!k) return page([], pg || 1, 20);
        const kw = /ktv|伴奏|卡拉/i.test(k) ? k : k + " KTV伴奏";
        const items = await this.searchApi(kw, pg || 1);
        return page(items, pg || 1, 20);
    }

    async detailContent(ids) {
        const list = [];
        for (const id of ids) {
            const bvid = String(id || "").split("$").pop().trim();
            if (!bvid) continue;
            let d = this.cache[bvid];
            if (!d) {
                const r = await this.net.json("https://api.bilibili.com/x/web-interface/view?bvid=" + encodeURIComponent(bvid), {headers: HEAD, timeout: 10000});
                if (!r || r.code !== 0 || !r.data) continue;
                d = r.data;
                this.cache[bvid] = d;
            }
            const sec = Number(d.duration || 0);
            const dur = sec ? Math.floor(sec / 60) + "分" + (sec % 60) + "秒" : "";
            list.push({
                vod_id: bvid,
                vod_name: clean(d.title),
                vod_pic: cover(d.pic),
                vod_actor: d.owner ? clean(d.owner.name) : "",
                vod_content: clean(d.desc) || "KTV伴奏 / 卡拉OK视频",
                vod_remarks: dur,
                vod_play_from: "哔哩KTV",
                vod_play_url: "开始演唱$" + bvid
            });
        }
        return {list: list};
    }

    async playerContent(flag, id, vipFlags) {
        const bvid = String(id || "").split("$").pop().trim();
        try {
            let d = this.cache[bvid];
            if (!d) {
                const r = await this.net.json("https://api.bilibili.com/x/web-interface/view?bvid=" + encodeURIComponent(bvid), {headers: HEAD, timeout: 10000});
                if (!r || r.code !== 0 || !r.data) return {parse: 0, msg: "获取视频信息失败"};
                d = r.data;
                this.cache[bvid] = d;
            }
            const u = "https://api.bilibili.com/x/player/playurl?bvid=" + encodeURIComponent(bvid) +
                "&cid=" + encodeURIComponent(String(d.cid)) + "&fnval=0&qn=64&platform=html5&high_quality=1";
            const p = await this.net.json(u, {headers: HEAD, timeout: 10000});
            if (!p || p.code !== 0 || !p.data) return {parse: 0, msg: "获取播放地址失败"};
            let url = "";
            if (p.data.durl && p.data.durl.length) url = p.data.durl[0].url;
            else if (p.data.dash && p.data.dash.video && p.data.dash.video.length) url = p.data.dash.video[0].baseUrl || p.data.dash.video[0].base_url || "";
            if (!url) return {parse: 0, msg: "没有可用播放地址"};
            return {parse: 0, url: url, header: HEAD};
        } catch (e) {
            return {parse: 0, msg: String((e && e.message) || e)};
        }
    }
}