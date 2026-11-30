"""Lexicons for the rules-based intent parser.

Each entry maps a *surface form* to a canonical lowercase English value for one
intent field. Surfaces that contain CJK characters are matched as literal
substrings; pure-ASCII surfaces are treated as regular expressions and matched
with letter boundaries (so ``men`` does not fire inside ``women``).

Simplified and Traditional variants are listed side by side. Cantonese-specific
vocabulary (波鞋, 褸, 冷衫, 背囊, 高踭, 銀包, 頸巾 ...) is included alongside
Mandarin.

All surfaces are matched against NFKC-normalised, lower-cased text, so write
them in lower case.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Category. A value may be a plain string or (category, {extra attributes}).
# --------------------------------------------------------------------------
CATEGORY: dict[str, list[str]] = {
    "sneakers": [r"sneakers?", r"trainers?", "波鞋", "運動鞋", "运动鞋", "球鞋"],
    "running shoes": [r"running shoes?", r"runners", "跑鞋", "跑步鞋"],
    "boots": [r"boots?", "靴", "靴子", "長靴", "长靴", "短靴"],
    "rain boots": [r"rain ?boots?", r"wellies", "雨靴", "水鞋"],
    "sandals": [r"sandals?", "涼鞋", "凉鞋"],
    "slippers": [r"slippers?", "拖鞋"],
    "heels": [r"high heels?", r"heels", r"pumps", "高跟鞋", "高踭鞋"],
    "shoes": [r"shoes?", "鞋", "鞋子"],
    "dress": [r"dress(?:es)?", "連身裙", "连衣裙", "裙子", "裙", "晚禮服", "晚礼服"],
    "skirt": [r"skirts?", "半身裙", "短裙", "長裙", "长裙"],
    "jeans": [r"jeans", "牛仔褲", "牛仔裤"],
    "leggings": [r"leggings", r"yoga pants", "瑜伽褲", "瑜伽裤", "打底褲", "打底裤"],
    "shorts": [r"shorts", "短褲", "短裤"],
    "pants": [r"pants", r"trousers", r"chinos", "長褲", "长裤", "褲", "裤", "褲子", "裤子"],
    "t-shirt": [r"t-?shirts?", r"tees?", "t恤", "t裇"],
    "shirt": [r"shirts?", r"button-?downs?", "恤衫", "襯衫", "衬衫"],
    "blouse": [r"blouses?"],
    "hoodie": [r"hoodies?", "衛衣", "卫衣", "連帽衫", "连帽衫"],
    "sweater": [r"sweaters?", r"jumpers?", r"pullovers?", r"knitwear", "毛衣", "冷衫", "針織衫", "针织衫"],
    "cardigan": [r"cardigans?", "開胸冷衫", "开衫"],
    "coat": [r"coats?", r"overcoats?", "大衣", "褸", "大褸", "長褸"],
    "jacket": [r"jackets?", "外套", "夾克", "夹克"],
    "rain jacket": [r"rain ?jackets?", r"raincoats?", r"rain coats?", "雨褸", "雨衣"],
    "down jacket": [r"down jackets?", r"puffer(?: jackets?| coats?)?", "羽絨褸", "羽絨服", "羽绒服", "羽絨", "羽绒"],
    "windbreaker": [r"windbreakers?", "風褸", "风衣", "風衣"],
    "suit": [r"suits?", "西裝", "西装"],
    "swimsuit": [r"swimsuits?", r"swimwear", r"bikinis?", "泳衣"],
    "pajamas": [r"pajamas", r"pyjamas", "睡衣"],
    "backpack": [r"backpacks?", r"rucksacks?", "背囊", "背包", "書包", "书包", "雙肩包", "双肩包"],
    "tote bag": [r"totes?(?: bags?)?", "托特包", "tote袋"],
    "handbag": [r"handbags?", r"purses?", "手袋", "手提包", "手提袋"],
    "wallet": [r"wallets?", "銀包", "钱包", "錢包", "荷包"],
    "bag": [r"bags?", "袋", "包包"],
    "suitcase": [r"suitcases?", r"luggage", "行李箱", "喼"],
    "watch": [r"watch(?:es)?", "手錶", "手表"],
    "sunglasses": [r"sunglasses", r"shades", "太陽眼鏡", "太阳镜", "墨鏡", "墨镜"],
    "hat": [r"hats?", r"caps?", "帽", "帽子"],
    "scarf": [r"scarf", r"scarves", "頸巾", "颈巾", "圍巾", "围巾"],
    "gloves": [r"gloves", r"mittens", "手套"],
    "socks": [r"socks", "襪", "袜", "襪子", "袜子"],
    "necklace": [r"necklaces?", "頸鏈", "颈链", "項鍊", "项链", "項鏈"],
    "earrings": [r"earrings?", "耳環", "耳环"],
    "bracelet": [r"bracelets?", "手鏈", "手链", "手鐲", "手镯"],
    "ring": [r"rings?", "戒指"],
    "perfume": [r"perfumes?", r"cologne", "香水"],
    "headphones": [r"headphones", r"earphones", r"earbuds", r"headsets?", "耳機", "耳机"],
    "speaker": [r"speakers?", "喇叭", "音箱"],
    "phone case": [r"phone cases?", "手機殼", "手机壳", "電話殼"],
    "water bottle": [r"water bottles?", r"bottles?", "水樽", "水壺", "水壶", "保溫杯", "保温杯", "水杯"],
    "mug": [r"mugs?", "咖啡杯", "馬克杯", "马克杯"],
    "tent": [r"tents?", "帳篷", "帐篷", "營幕"],
    "yoga mat": [r"yoga mats?", "瑜伽墊", "瑜伽垫"],
    "umbrella": [r"umbrellas?", "雨傘", "雨伞", "雨遮"],
    "towel": [r"towels?", "毛巾"],
    "toy": [r"toys?", "玩具", "公仔"],
    "stroller": [r"strollers?", r"prams?", "嬰兒車", "婴儿车", "bb車"],
    "lipstick": [r"lipsticks?", "口紅", "口红", "唇膏"],
    "skincare": [r"skincare", r"skin care", "護膚品", "护肤品"],
    "candle": [r"candles?", "蠟燭", "蜡烛", "香薰蠟燭"],
    "tie": [r"neckties?", "領呔", "领带", "領帶"],
    # shoes / apparel extras
    "tennis shoes": [r"tennis shoes?", "網球鞋", "网球鞋"],
    "dress shoes": [r"dress shoes?", r"oxfords?"],
    "loafers": [r"loafers?", "樂福鞋", "乐福鞋"],
    "sundress": [r"sun ?dress(?:es)?", "太陽裙", "太阳裙"],
    "sweatpants": [r"sweatpants", r"joggers", "衛褲", "卫裤", "運動褲", "运动裤"],
    "crop top": [r"crop tops?", "短款上衣", "露臍裝"],
    "belt": [r"belts?", "皮帶", "皮带", "腰帶", "腰带"],
    "bra": [r"bras?", r"bralettes?", "胸圍", "胸罩", "文胸", "內衣", "内衣"],
    "beanie": [r"beanies?", "冷帽", "毛線帽", "毛线帽"],
    "clothing": [r"clothing", r"clothes", "衣服", "衫"],
    # beauty
    "sunscreen": [r"sunscreens?", r"sunblock", r"spf lotion", "防曬霜", "防晒霜", "防曬乳", "防晒乳"],
    "moisturizer": [r"moisturi[sz]ers?", r"face cream", "面霜", "保濕霜", "保湿霜", "潤膚霜"],
    "serum": [r"serums?", "精華", "精华"],
    "shampoo": [r"shampoos?", "洗髮水", "洗发水", "洗頭水"],
    "nail polish": [r"nail polish", r"gel polish", "指甲油", "甲油膠", "甲油胶"],
    # home
    "rug": [r"rugs?", r"carpets?", "地毯", "地氈", "地毡"],
    "curtains": [r"curtains?", "窗簾", "窗帘"],
    "blanket": [r"blankets?", r"throw blankets?", "毛毯", "毯子", "蓋毯", "盖毯", "被子"],
    "throw pillow": [r"throw pillows?", r"cushions?", "抱枕", "咕𠱸"],
    "bed sheets": [r"bed ?sheets?", r"sheets?", "床單", "床单"],
    "fitted sheet": [r"fitted sheets?", "床笠"],
    "bath mat": [r"bath mats?", r"bath rugs?", "地墊", "地垫", "浴室墊"],
}

# Category surfaces that also imply an attribute.
CATEGORY_WITH_EXTRAS: list[tuple[str, str, dict]] = [
    ("皮褸", "jacket", {"material": "leather"}),
    ("皮衣", "jacket", {"material": "leather"}),
    ("皮鞋", "shoes", {"material": "leather"}),
    (r"leather jackets?", "jacket", {"material": "leather"}),
    # compound categories that also carry the occasion (kept as one category, as in data/queries.jsonl)
    (r"hiking boots?", "hiking boots", {"occasion": "hiking"}),
    ("登山靴", "hiking boots", {"occasion": "hiking"}),
    ("行山靴", "hiking boots", {"occasion": "hiking"}),
    ("徒步靴", "hiking boots", {"occasion": "hiking"}),
    (r"hiking shoes?", "hiking shoes", {"occasion": "hiking"}),
    ("登山鞋", "hiking shoes", {"occasion": "hiking"}),
    ("行山鞋", "hiking shoes", {"occasion": "hiking"}),
    ("徒步鞋", "hiking shoes", {"occasion": "hiking"}),
    (r"hiking (?:backpacks?|packs?|daypacks?)", "hiking backpack", {"occasion": "hiking"}),
    ("登山包", "hiking backpack", {"occasion": "hiking"}),
    ("行山背囊", "hiking backpack", {"occasion": "hiking"}),
    (r"hiking pants", "hiking pants", {"occasion": "hiking"}),
    ("登山褲", "hiking pants", {"occasion": "hiking"}),
    ("登山裤", "hiking pants", {"occasion": "hiking"}),
    ("行山褲", "hiking pants", {"occasion": "hiking"}),
    (r"wedding (?:dress(?:es)?|gowns?)", "wedding dress", {"occasion": "wedding"}),
    ("婚紗", "wedding dress", {"occasion": "wedding"}),
    ("婚纱", "wedding dress", {"occasion": "wedding"}),
    (r"prom dress(?:es)?", "prom dress", {"occasion": "prom"}),
    (r"work boots?", "work boots", {"occasion": "work"}),
    (r"steel[- ]toe(?:d)? boots?", "work boots", {"occasion": "work"}),
]

# --------------------------------------------------------------------------
COLOR: dict[str, list[str]] = {
    "light blue": [r"light blue", r"baby blue", r"sky blue", "淺藍色", "浅蓝色", "淺藍", "浅蓝", "天藍", "天蓝", "粉藍", "粉蓝"],
    "navy": [r"navy(?: blue)?", "海軍藍", "海军蓝", "深藍色", "深蓝色", "深藍", "深蓝"],
    "light": [r"light(?:-| )?colou?r(?:ed|s)?", r"light tones?", r"pastels?", "淺色", "浅色", "淡色", "淺色系"],
    "dark": [r"dark(?:-| )?colou?r(?:ed|s)?", "深色"],
    "black": [r"black", "黑色", "黑"],
    "white": [r"white", r"off-white", "白色", "白"],
    "red": [r"red", "紅色", "红色", "紅", "红"],
    "blue": [r"blue", "藍色", "蓝色", "藍", "蓝"],
    "green": [r"green", r"olive", "綠色", "绿色", "綠", "绿"],
    "yellow": [r"yellow", "黃色", "黄色", "黃", "黄"],
    "grey": [r"grey", r"gray", "灰色", "灰"],
    "pink": [r"pink", "粉紅色", "粉红色", "粉紅", "粉红", "粉色"],
    "purple": [r"purple", r"lilac", "紫色", "紫"],
    "brown": [r"brown", "啡色", "咖啡色", "棕色", "啡", "棕"],
    "beige": [r"beige", r"cream", "米色", "米白色", "杏色"],
    "khaki": [r"khaki", "卡其色", "卡其"],
    "gold": [r"gold(?:en)?", "金色"],
    "silver": [r"silver", "銀色", "银色"],
    "orange": [r"orange", "橙色", "橙"],
}

MATERIAL: dict[str, list[str]] = {
    "leather": [r"leather", r"genuine leather", "真皮", "皮革", "牛皮", "羊皮"],
    "cotton": [r"cotton", "純棉", "纯棉", "棉質", "棉质", "棉"],
    "wool": [r"wool(?:len)?", r"merino", "羊毛"],
    "cashmere": [r"cashmere", "羊絨", "羊绒", "茄士咩"],
    "linen": [r"linen", "亞麻", "亚麻", "麻質", "麻"],
    "silk": [r"silk", "真絲", "真丝", "絲綢", "丝绸", "絲"],
    "denim": [r"denim", "牛仔布", "牛仔"],
    "polyester": [r"polyester", "聚酯纖維", "聚酯纤维", "聚酯", "涤纶", "滌綸"],
    "nylon": [r"nylon", "尼龍", "尼龙"],
    "canvas": [r"canvas", "帆布"],
    "suede": [r"suede", "麂皮", "絨面", "绒面"],
    "plastic": [r"plastic", "塑膠", "塑胶", "塑料"],
    "fur": [r"fur", r"faux fur", "皮草"],
    "mesh": [r"mesh", "網面", "网面", "網布"],
    "lace": [r"lace", "蕾絲", "蕾丝"],
    "rubber": [r"rubber", "橡膠", "橡胶"],
    "stainless steel": [r"stainless steel", "不鏽鋼", "不锈钢"],
    "wood": [r"wood(?:en)?", "木製", "木制", "木"],
    "ceramic": [r"ceramics?", r"porcelain", "陶瓷"],
    "satin": [r"satin", "緞面", "缎面", "緞", "缎"],
    "latex": [r"latex", "乳膠", "乳胶"],
    "diamond": [r"diamonds?", "鑽石", "钻石"],
    "sterling silver": [r"sterling silver", r"925 silver", "925銀", "925银", "純銀", "纯银"],
    "shearling": [r"shearling", r"sheepskin", "羊皮毛", "羊羔毛"],
    "straw": [r"straw (?:bag|hat)s?", "草編", "草编"],
}

STYLE: dict[str, list[str]] = {
    "minimalist": [r"minimalist", r"minimal", "簡約", "简约", "極簡", "极简"],
    "oversized": [r"oversized?", r"baggy", "寬鬆", "宽松", "大碼款"],
    "vintage": [r"vintage", r"retro", "復古", "复古"],
    "casual": [r"casual", "休閒", "休闲"],
    "formal": [r"formal", "正式"],
    "elegant": [r"elegant", r"classy", "優雅", "优雅", "高雅"],
    "slim fit": [r"slim(?:-| )?fit", r"slim", "修身"],
    "floral": [r"floral", "碎花", "花花"],
    "striped": [r"striped", r"stripes?", "間條", "间条", "條紋", "条纹"],
    "cute": [r"cute", "可愛", "可爱"],
    "sporty": [r"sporty", r"athleisure"],
    "streetwear": [r"streetwear", "街頭", "街头"],
    "korean style": [r"korean(?: style)?", "韓系", "韩系", "韓風", "韩风"],
}

MUST_HAVE: dict[str, list[str]] = {
    "waterproof": [r"waterproof", r"water-proof", "防水"],
    "water resistant": [r"water[- ]resistant", "防潑水", "防泼水"],
    "wireless": [r"wireless", r"cordless", "無線", "无线"],
    "bluetooth": [r"bluetooth", "藍牙", "蓝牙"],
    "noise cancelling": [r"noise[- ]cancell?ing", r"anc", "降噪", "消噪"],
    "hood": [r"hood(?:ed)?", "有帽", "連帽", "连帽"],
    "pockets": [r"pockets?", "有袋", "口袋"],
    "breathable": [r"breathable", "透氣", "透气"],
    "lightweight": [r"light-?weight", "輕便", "轻便", "輕身", "轻身"],
    "warm": [r"warm", "保暖"],
    "insulated": [r"insulated", "保溫", "保温"],
    "non-slip": [r"non-?slip", r"anti-?slip", "防滑"],
    "quick dry": [r"quick[- ]dry(?:ing)?", "速乾", "速干"],
    "uv protection": [r"uv protection", r"upf", "防曬", "防晒"],
    "vegan": [r"vegan"],
    "organic": [r"organic", "有機", "有机"],
    "machine washable": [r"machine[- ]washable", "可機洗", "可机洗"],
    "high waist": [r"high[- ]waist(?:ed)?", "高腰"],
    "long sleeve": [r"long[- ]sleeved?", "長袖", "长袖"],
    "short sleeve": [r"short[- ]sleeved?", "短袖"],
    "adjustable": [r"adjustable", "可調節", "可调节"],
    "large capacity": [r"large capacity", "大容量"],
    "foldable": [r"foldable", r"folding", "摺疊", "折叠", "可摺"],
    "eco-friendly": [r"eco-?friendly", r"sustainable", "環保", "环保"],
}

# Things that normally only make sense after a negation ("no logo").
EXCLUDE_ONLY: dict[str, list[str]] = {
    "logo": [r"logos?", r"branding", "標誌", "标志", "商標", "商标"],
    "fragrance": [r"fragrances?", r"scents?", r"scented", "香味", "香料", "香精"],
    "alcohol": [r"alcohol", "酒精"],
    "sugar": [r"sugar", "糖"],
    "zipper": [r"zippers?", r"zips?", "拉鍊", "拉链"],
    "print": [r"prints?", r"graphics?", "印花", "圖案", "图案"],
    "sequins": [r"sequins?", "亮片"],
    "heels": ["高踭", "高跟", "跟", "踭"],
    "hood": ["帽"],
    "laces": [r"laces", r"shoelaces?", "鞋帶", "鞋带", "綁鞋帶", "绑鞋带"],
    "underwire": [r"underwires?", "鋼圈", "钢圈"],
    "straw": [r"straws?", "吸管", "飲管", "饮管"],
    "lid": [r"lids?", "蓋子", "盖子", "蓋", "盖"],
    "handle": [r"handles?", "把手", "手柄", "耳仔"],
    "platform": [r"platforms?", "厚底"],
    "silicone": [r"silicones?", "硅油", "矽油"],
    "bpa": [r"bpa", "雙酚a", "双酚a"],
    "gold plated": [r"gold[- ]plated", "鍍金", "镀金"],
    "pointed toe": [r"pointed[- ]toe", "尖頭", "尖头"],
    "flowers": [r"flowers", "花"],
    # single-character materials that are too ambiguous to use positively
    "leather": ["皮"],
    "plastic": ["膠", "胶"],
    "fur": ["毛"],
}

AUDIENCE: dict[str, list[str]] = {
    "women": [r"women'?s?", r"woman'?s?", r"ladies'?", r"lady'?s?", r"female", r"for her", r"girlfriend'?s?",
              r"wife'?s?", r"mom'?s?", r"mum'?s?", r"mother'?s?", r"sister'?s?", r"grandma'?s?",
              "女裝", "女装", "女士", "女式", "女款", "女朋友", "女友", "老婆", "太太", "阿媽", "媽媽", "妈妈",
              "母親", "母亲", "媽咪", "妈咪", "老母", "家姐", "姐姐", "妹妹", "女"],
    "men": [r"men'?s?", r"man'?s?", r"male", r"for him", r"boyfriend'?s?", r"husband'?s?", r"dad'?s?",
            r"father'?s?", r"brother'?s?", r"grandpa'?s?",
            "男裝", "男装", "男士", "男式", "男款", "男朋友", "男友", "老公", "阿爸", "爸爸", "父親", "父亲",
            "老豆", "老竇", "哥哥", "弟弟", "男"],
    "kids": [r"kids?'?s?", r"children'?s?", r"child'?s?", r"toddlers?'?", r"boys'?", r"girls'?", r"youth",
             "兒童", "儿童", "童裝", "童装", "小朋友", "細路", "细路", "細路仔", "小孩", "孩子", "囡囡", "仔仔", "童"],
    "baby": [r"bab(?:y|ies)'?s?", r"infants?", r"newborns?", "嬰兒", "婴儿", "寶寶", "宝宝", "bb"],
    "unisex": [r"unisex", "中性", "男女款"],
}

OCCASION: dict[str, list[str]] = {
    "birthday gift": [r"birthday (?:gift|present)s?", "生日禮物", "生日礼物"],
    "birthday": [r"birthday", r"bday", "生日"],
    "gift": [r"gifts?", r"presents?", "禮物", "礼物"],
    "wedding": [r"weddings?", "婚禮", "婚礼", "飲宴", "饮宴", "婚宴", "結婚", "结婚"],
    "hiking": [r"hiking", r"hikes?", r"trekking", "行山", "登山", "爬山", "徒步"],
    "work": [r"(?:for|to) work", r"office", r"workwear", "返工", "上班", "辦公室", "办公室", "通勤"],
    "interview": [r"interviews?", "面試", "面试"],
    "school": [r"school", r"back to school", "返學", "上學", "上学"],
    "gym": [r"gym", r"workouts?", r"training", "健身", "做gym"],
    "travel": [r"travel(?:l?ing)?", r"trips?", r"vacation", "旅行", "旅遊", "旅游"],
    "camping": [r"camping", "露營", "露营"],
    "beach": [r"beach", "沙灘", "沙滩", "海灘", "海滩"],
    "party": [r"party", r"parties", "派對", "派对"],
    "christmas": [r"christmas", r"xmas", r"holiday gift", "聖誕", "圣诞"],
    "graduation": [r"graduation", "畢業", "毕业"],
    "date": [r"date night", r"first date", "約會", "约会", "拍拖"],
    "valentine's day": [r"valentine'?s?(?: day)?", "情人節", "情人节"],
    "mother's day": [r"mother'?s day", "母親節", "母亲节"],
    "father's day": [r"father'?s day", "父親節", "父亲节"],
    "skiing": [r"ski(?:ing)?", r"snowboard(?:ing)?", "滑雪"],
    "anniversary": [r"anniversary", "週年", "周年", "紀念日", "纪念日"],
    "prom": [r"prom", "舞會", "舞会"],
    "halloween": [r"halloween", "萬聖節", "万圣节"],
}

# Occasions that combine with a gift cue into "<occasion> gift" (e.g. "mother's day gift").
GIFTABLE_OCCASIONS = {"birthday", "christmas", "valentine's day", "mother's day", "father's day", "anniversary",
                      "graduation"}

# Words that turn a plain "birthday" into "birthday gift".
GIFT_CUES: list[str] = [r"gifts?", r"presents?", r"for my", "禮物", "礼物", "送俾", "送畀", "送給", "送给", "送"]

# --------------------------------------------------------------------------
# Language detection
# --------------------------------------------------------------------------
CANTONESE_MARKERS = set("嘅唔啲俾咗冇係喺嘢蚊啱佢咁乜嚟囉喎噉睇搵揾畀哋嗰咩嚿揀靚")
CANTONESE_WORDS = ["波鞋", "褸", "冷衫", "背囊", "高踭", "銀包", "頸巾", "返工", "行山", "細路", "老豆", "平啲"]
MANDARIN_MARKERS = set("的了吗嗎呢给給这這那么麼什怎吧")
# Characters whose form differs between scripts (common in shopping queries). Used only as a
# tie-breaker when neither Cantonese nor Mandarin grammatical markers are present.
TRADITIONAL_ONLY = set("裝號碼們這個買賣貴長門東車書說話語時間開關見電視網絡錶顏紅綠藍黃襪褲褸靴袋銀鐵環衛風雙對錢價"
                       "塊條帶戶氈鋼爛輕溫濕澤鍊鏈項鑽絲綢織膠罩圍頸巾鬆寬適婚禮運動檯燈鍋壺聖節膚霜曬髮蠟燭")
SIMPLIFIED_ONLY = set("装号码们这个买卖贵长门东车书说话语时间开关见电视网络表颜红绿蓝黄袜裤靴银铁环卫风双对钱价"
                      "块条带户毡钢烂轻温湿泽链项钻丝绸织胶围颈宽适婚礼运动台灯锅壶圣节肤霜晒发蜡烛")
_COMMON = SIMPLIFIED_ONLY & TRADITIONAL_ONLY
SIMPLIFIED_ONLY -= _COMMON
TRADITIONAL_ONLY -= _COMMON

# Latin tokens that do not make a Chinese sentence "code-mixed".
LATIN_IGNORE = {"xs", "xl", "xxl", "xxxl", "xxs", "bb", "hkd", "cad", "usd", "rmb", "us", "hk", "eu", "uk",
                "cm", "mm", "kg", "ml"}
