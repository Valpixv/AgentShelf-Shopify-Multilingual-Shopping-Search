"""Full English rewrite of a shopping request (Phase 1), keeping every qualifier.

The rules parser keeps only the fields it knows (category, colour, price...), so words like
孕妇 (maternity), 破洞 (ripped) or "snow" in "snow pants" were lost before the Catalog search.
This module produces one English sentence that keeps everything:

  1. Cantonese -> Mandarin word map for written Cantonese the MT model doesn't know
     (嘅, 唔, 冇, 個女, 細路, 褸, 波鞋, 蚊 ...), longest match first
  2. Traditional -> Simplified (OpenCC)
  3. a few negations rewritten to the positive product shoppers mean (不用打耳洞 -> 耳夹 clip-on)
  4. a shopping glossary turns known terms straight into English (破洞 -> ripped, 皮 -> leather)
  5. Helsinki-NLP/opus-mt-zh-en (Marian, CPU) translates only the remaining Chinese pieces; English
     pieces of code-mixed text pass through untouched

English-only requests are returned unchanged. Translations are cached on disk.

    python -m intent.translate "個女要 rain boots，粉紅色，size 11"
"""

from __future__ import annotations

import json
import re
import sys
from functools import lru_cache
from pathlib import Path

CACHE = Path(__file__).resolve().parents[1] / ".cache" / "mt" / "zh-en.json"
MODEL = "Helsinki-NLP/opus-mt-zh-en"
CJK = re.compile(r"[㐀-鿿豈-﫿]")

# written Cantonese / HK shopping words -> Mandarin (applied longest first)
YUE_TO_ZH = {
    "細路仔": "小孩", "細路女": "女孩", "細路": "小孩", "小朋友": "儿童", "個女": "女儿", "個仔": "儿子",
    "阿媽": "妈妈", "媽咪": "妈妈", "老婆": "妻子", "老公": "丈夫", "閨蜜": "闺蜜",
    "波鞋": "运动鞋", "長褸": "长外套", "雨褸": "雨衣", "褸": "外套", "冷衫": "毛衣", "唇膏": "口红",
    "銀包": "钱包", "背囊": "背包", "頸巾": "围巾", "拖鞋": "拖鞋", "有踭": "有跟", "踭": "跟",
    "冇拖尾": "没有拖尾", "拖尾": "拖尾", "婚紗": "婚纱", "去飲": "参加婚宴", "飲": "喝",
    "平啲": "便宜一点", "平": "便宜", "靚": "漂亮", "著": "穿", "搵": "找", "俾": "给", "睇": "看",
    "嘅": "的", "唔要": "不要", "唔": "不", "冇": "没有", "係": "是", "咗": "了", "啲": "些", "嗰": "那",
    "呢個": "这个", "邊": "哪", "乜": "什么", "蚊": "元", "碼": "码", "細碼": "小码",
}
# negations that name a product type ("no piercing" earrings are clip-ons)
POSITIVE = {"不用打耳洞": "耳夹", "不打耳洞": "耳夹", "免打耳洞": "耳夹", "不带套": "枕芯", "不要套": "枕芯"}
# shopping terms the general MT model gets wrong; replaced by English before translation
GLOSSARY = {
    "耳夹": " clip-on ", "破洞": " ripped ", "平底": " flat ", "有跟": " heels ", "高跟": " high heels ",
    "爽肤水": " toner ", "敏感肌": " sensitive skin ", "无酒精": " alcohol-free ", "不含酒精": " alcohol-free ",
    "枕芯": " pillow insert ", "拖尾": " train ", "婚纱": " wedding dress ", "孕妇": " maternity ",
    "运动鞋": " sneakers ", "雨靴": " rain boots ", "雪靴": " snow boots ", "雪裤": " snow pants ",
    "口红": " lipstick ", "围巾": " scarf ", "背包": " backpack ", "钱包": " wallet ", "毛衣": " sweater ",
    "羊绒": " cashmere ", "羊毛": " wool ", "真皮": " leather ", "皮": " leather ", "女儿": " girls ",
    "小孩": " kids ", "儿童": " kids ", "女装": " women's ", "男装": " men's ", "女士": " women's ",
    "男士": " men's ", "码": " size ", "元": " dollars ", "加币": " CAD ", "加元": " CAD ", "刀": " dollars ",
    "香薰蜡烛": " scented candle ", "抱枕芯": " pillow insert ", "抱枕": " throw pillow ", "闺蜜": " best friend ", "送": " gift for ",
    # general shopping vocabulary (common e-commerce words, not specific queries)
    "地氈": " rug ", "地毯": " rug ", "地垫": " mat ", "浴室地垫": " bath mat ", "胶底": " rubber backing ", "膠底": " rubber backing ",
    "胶": " plastic ", "膠": " plastic ", "水樽": " water bottle ", "水瓶": " water bottle ", "水壶": " water bottle ",
    "环保": " eco-friendly ", "速干": " quick-dry ", "徒步": " hiking ", "登山": " hiking ", "防水": " waterproof ",
    "防滑": " non-slip ", "轻便": " lightweight ", "保暖": " warm ", "加绒": " fleece-lined ", "纯棉": " cotton ",
    "丝绸": " silk ", "真丝": " silk ", "纯银": " sterling silver ", "镀金": " gold plated ", "耳环": " earrings ",
    "项链": " necklace ", "手链": " bracelet ", "戒指": " ring ", "手表": " watch ", "太阳镜": " sunglasses ",
    "帽子": " hat ", "手套": " gloves ", "袜子": " socks ", "内衣": " bra ", "泳衣": " swimsuit ", "短裤": " shorts ",
    "裙子": " skirt ", "半身裙": " skirt ", "卫衣": " hoodie ", "T恤": " t-shirt ", "衬衫": " shirt ", "靴子": " boots ",
    "凉鞋": " sandals ", "拖鞋": " slippers ", "帐篷": " tent ", "瑜伽垫": " yoga mat ", "窗帘": " curtains ",
    "毯子": " blanket ", "盖毯": " throw blanket ", "床单": " bed sheet ", "床笠": " fitted sheet ", "杯子": " mug ",
    "咖啡杯": " coffee mug ", "精华": " serum ", "面霜": " face cream ", "香水": " perfume ", "礼物": " gift ",
    "生日": " birthday ", "妈妈": " mom ", "妻子": " wife ", "女朋友": " girlfriend ", "男朋友": " boyfriend ", "米白色": " off-white ", "高腰": " high-waisted ", "口袋": " pockets ", "有袋": " with pockets ", "包邮": " free shipping ", "适合": " for ", "圣诞": " christmas ", "婚礼": " wedding ", "派对": " party ", "蜡烛": " candle ", "外套": " coat ", "长外套": " long coat ",
    "睡衣": " pajamas ", "连衣裙": " dress ", "牛仔裤": " jeans ", "打底裤": " leggings ", "防晒霜": " sunscreen ",
}
_GLOSS_KEYS = sorted(GLOSSARY, key=len, reverse=True)
_YUE_KEYS = sorted(YUE_TO_ZH, key=len, reverse=True)


def is_cjk(text: str) -> bool:
    return bool(CJK.search(text))


def _sub_all(text: str, table: dict[str, str]) -> str:
    """Single pass, longest key first, so 平底 (flat) wins over 平 (cheap)."""
    if not table:
        return text
    rx = re.compile("|".join(re.escape(k) for k in sorted(table, key=len, reverse=True)))
    return rx.sub(lambda m: table[m.group(0)], text)


_CN_NUM = {"一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_number(m: re.Match) -> str:
    s, total, cur = m.group(0), 0, 0
    for ch in s:
        if ch in _CN_NUM:
            cur = _CN_NUM[ch]
        elif ch == "十":
            total += (cur or 1) * 10
            cur = 0
        elif ch == "百":
            total += (cur or 1) * 100
            cur = 0
        elif ch in "千仟":
            total += (cur or 1) * 1000
            cur = 0
    return str(total + cur)


# filler that the MT model turns into noise when it is a fragment on its own
_FILLER = re.compile(r"^(?:的|要|了|是|些|我|想要|想买|想|穿|用|可用的|可用|一对|一双|一个|一條|一条|那|给|找|看|啊|呀|喔|吗|呢)+$")


def to_mandarin(text: str) -> str:
    out = _sub_all(text, {**POSITIVE, "平底": " flat ", "没有拖尾": " without train ", "冇拖尾": " without train "})
    out = _sub_all(out, YUE_TO_ZH)
    try:
        import opencc

        out = opencc.OpenCC("t2s").convert(out)
    except ImportError:
        pass
    out = re.sub(r"[一二两兩三四五六七八九十百千仟]+(?=\s*(?:元|块|蚊|刀|加币|加元|美元|以下|以内))", _cn_number, out)
    # price phrases: "100元以下" / "50到100块之间" -> English before the MT model sees them
    out = re.sub(r"(\d+(?:\.\d+)?)\s*(?:到|至|-|~)\s*(\d+(?:\.\d+)?)\s*(?:元|块|蚊|刀|加币|加元)?\s*(?:之间|之內|之内)?",
                 lambda m: f" between {m.group(1)} and {m.group(2)} dollars ", out)
    out = re.sub(r"(\d+(?:\.\d+)?)\s*(元|块|蚊|刀|加币|加元)?\s*(?:以下|以内|之内|内)",
                 lambda m: f" under {m.group(1)} {'CAD' if m.group(2) in ('加币', '加元') else 'dollars'} ", out)
    out = _sub_all(out, {**GLOSSARY, "不要": " no ", "不含": " no ", "预算": " budget "})
    return out


@lru_cache(maxsize=1)
def _model():
    from transformers import MarianMTModel, MarianTokenizer

    tok = MarianTokenizer.from_pretrained(MODEL)
    return tok, MarianMTModel.from_pretrained(MODEL).eval()


def _load_cache() -> dict[str, str]:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _mt(texts: list[str]) -> list[str]:
    import torch

    tok, model = _model()
    with torch.no_grad():
        batch = tok(texts, return_tensors="pt", padding=True, truncation=True, max_length=128)
        gen = model.generate(**batch, num_beams=4, max_new_tokens=96)
    return [tok.decode(g, skip_special_tokens=True) for g in gen]


def _segments(text: str) -> list[tuple[bool, str]]:
    """Split into (is_chinese, piece). Only Chinese pieces go through the MT model."""
    parts = re.findall(r"[㐀-鿿豈-﫿]+(?:[，,、\s]*[㐀-鿿豈-﫿]+)*|[^㐀-鿿豈-﫿]+", text)
    return [(is_cjk(p), p) for p in parts if p.strip(" ，,。、")]


def _tidy(s: str) -> str:
    s = re.sub(r"\s*[，、]\s*", ", ", s)
    s = re.sub(r"\s+([,.])", r"", s)
    return re.sub(r"\s+", " ", s).strip(" ,.")


def rewrite_many(texts: list[str]) -> list[str]:
    cache = _load_cache()
    todo = [t for t in dict.fromkeys(texts) if is_cjk(t) and t not in cache]
    if todo:
        segs = {t: _segments(to_mandarin(t)) for t in todo}
        segs = {t: [(c, p) for c, p in sg if not (c and _FILLER.match(p.strip(" ，,。、")))] for t, sg in segs.items()}
        chinese = list(dict.fromkeys(p for t in todo for c, p in segs[t] if c))
        tr: dict[str, str] = {}
        for i in range(0, len(chinese), 16):
            for src, out in zip(chinese[i : i + 16], _mt(chinese[i : i + 16])):
                tr[src] = out.strip().rstrip(".")
        for t in todo:
            cache[t] = _tidy(" ".join(tr.get(p, p) if c else p for c, p in segs[t]))
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    return [cache.get(t, t) if is_cjk(t) else t for t in texts]


def rewrite(text: str) -> str:
    return rewrite_many([text])[0]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(rewrite(" ".join(sys.argv[1:])))
