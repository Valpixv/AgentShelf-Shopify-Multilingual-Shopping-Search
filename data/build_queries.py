"""One-off generator for data/queries.jsonl + data/starter60.jsonl (kept for provenance).

After native-speaker review, queries.jsonl is the source of truth: do NOT re-run this over reviewed data.
usage: python data/build_queries.py <shopping_queries_dataset_examples.parquet> data
The ESCI parquet (~51 MB) is from https://github.com/amazon-science/esci-data (Apache-2.0).
English rows are ESCI queries (text pulled from the parquet by query_id and asserted).
"""
import sys, json, copy
import pyarrow.parquet as pq


def I(cat, color=None, size=None, material=None, style=None, pmin=None, pmax=None,
      cur=None, aud=None, occ=None, must=(), excl=()):
    if (pmin is not None or pmax is not None) and cur is None:
        cur = "CAD"
    return {"category": cat,
            "attributes": {"color": color, "size": size, "material": material, "style": style},
            "price_min": pmin, "price_max": pmax, "currency": cur, "audience": aud,
            "occasion": occ, "must_have": list(must), "exclude": list(excl), "language": None}

# ---------------------------------------------------------------- English (ESCI)
EN = [
 (21857, "camelbak backpack under $40", I("backpack", pmax=40, must=["camelbak"])),
 (101483, "tennis shoes for women under 25", I("tennis shoes", aud="women", pmax=25)),
 (99680, "sweater crop tops for teens under 10", I("crop top", style="sweater knit", pmax=10)),
 (85595, "rapunzel dress women under 30", I("dress", style="rapunzel costume", aud="women", pmax=30, occ="costume")),
 (30872, "curtains under 5 dollars", I("curtains", pmax=5)),
 (42183, "formal dress wedding under 30", I("dress", style="formal", pmax=30, occ="wedding")),
 (25119, "cheap swimsuits for women under 10 dollars", I("swimsuit", aud="women", pmax=10)),
 (88620, "rose gold ring moonstone under $35", I("ring", color="rose gold", pmax=35, must=["moonstone"])),
 (19778, "bridesmaid gifts under $20", I("bridesmaid gift", pmax=20, aud="women", occ="wedding")),
 (114753, "yankee swap gifts under 25", I("gift", pmax=25, occ="gift exchange")),
 (112915, "womens clothing under 20 dollars", I("clothing", aud="women", pmax=20)),
 (45203, "gift for women under 20 dollars", I("gift", aud="women", pmax=20, occ="gift")),
 (99709, "sweatpants for women under $9", I("sweatpants", aud="women", pmax=9)),
 (111108, "white fitted sheet twin under $20", I("fitted sheet", color="white", size="twin", pmax=20)),
 (59592, "ladies watches on clearance prime under 20", I("watch", aud="women", pmax=20)),
 (112477, "women bathing suit under $10 free shipping", I("swimsuit", aud="women", pmax=10, must=["free shipping"])),
 (104364, "tote bag for women vegan", I("tote bag", aud="women", must=["vegan"])),
 (86510, "red tote bag for women", I("tote bag", color="red", aud="women")),
 (50615, "hiking boots women waterproof lightweight", I("hiking boots", aud="women", occ="hiking", must=["waterproof", "lightweight"])),
 (85373, "rain jacket mens waterproof with hood", I("rain jacket", aud="men", must=["waterproof", "hood"])),
 (114890, "yellow rain jacket for kids", I("rain jacket", color="yellow", aud="kids")),
 (27989, "columbia rain jacket women", I("rain jacket", aud="women", must=["columbia"])),
 (111362, "white throw blanket for couch", I("throw blanket", color="white")),
 (74687, "number candle for birthday", I("candle", style="number", occ="birthday")),
 (43541, "funny coffee mug for women", I("coffee mug", style="funny", aud="women")),
 (24387, "ceramic coffee mug without handle", I("coffee mug", material="ceramic", excl=["handle"])),
 (71457, "mug without handle", I("mug", excl=["handle"])),
 (38844, "extra long yoga mat for tall men", I("yoga mat", size="extra long", aud="men")),
 (1429, "100 spf sunscreen without oxybenzone", I("sunscreen", must=["spf 100"], excl=["oxybenzone"])),
 (103291, "tinted moisturizer without spf", I("tinted moisturizer", excl=["spf"])),
 (108942, "vitamin c serum without phenoxyethanol", I("serum", must=["vitamin c"], excl=["phenoxyethanol"])),
 (39199, "face moisturizer without petroleum", I("face moisturizer", excl=["petroleum"])),
 (39234, "face sunscreen for sensitive skin", I("face sunscreen", must=["sensitive skin"])),
 (115710, "zinc sunscreen waterproof", I("sunscreen", must=["zinc", "waterproof"])),
 (43648, "fuschia lipstick for women", I("lipstick", color="fuchsia", aud="women")),
 (48375, "hair perfume without alcohol", I("hair perfume", excl=["alcohol"])),
 (44774, "gel nail polish without uv light needed", I("gel nail polish", excl=["uv lamp"])),
 (76664, "outdoor rug without rubber backing", I("outdoor rug", excl=["rubber backing"])),
 (3649, "30x45 rug without latex backing", I("rug", size="30x45", excl=["latex backing"])),
 (12705, "balcony outdoor rug waterproof", I("outdoor rug", must=["waterproof"])),
 (16299, "black and white bath rug for bathroom", I("bath mat", color="black and white")),
 (88762, "round rug for kids", I("rug", style="round", aud="kids")),
 (22268, "candle jars without lids", I("candle jar", excl=["lid"])),
 (102923, "throw pillows without covers", I("throw pillow", excl=["cover"])),
 (26057, "christmas throw pillows", I("throw pillow", occ="christmas")),
 (30875, "curtains without drilling", I("curtains", excl=["drilling"])),
 (58366, "king size sheets not microfiber", I("bed sheets", size="king", excl=["microfiber"])),
 (18540, "boots without heels for women", I("boots", aud="women", excl=["heels"])),
 (112643, "women shoes without laces", I("shoes", aud="women", excl=["laces"])),
 (42194, "formal shoes for men without lace", I("dress shoes", style="formal", aud="men", excl=["laces"])),
 (61199, "leggings with pockets not high waisted", I("leggings", must=["pockets"], excl=["high waisted"])),
 (19273, "boys shorts without pockets", I("shorts", aud="kids", excl=["pockets"])),
 (113062, "womens leather belts for jeans without buckle", I("belt", material="leather", aud="women", excl=["buckle"])),
 (15034, "best bra without underwire", I("bra", excl=["underwire"])),
 (99241, "sunglasses without nose pads", I("sunglasses", excl=["nose pads"])),
 (103803, "toddler water bottle without straw", I("water bottle", aud="kids", excl=["straw"])),
 (1413, "100 oz water bottle bpa free", I("water bottle", size="100 oz", excl=["bpa"])),
 (16617, "black latex gloves not nitrile", I("gloves", color="black", material="latex", excl=["nitrile"])),
 (36443, "earrings for men without piercing", I("earrings", aud="men", excl=["piercing"])),
 (28303, "compression socks without feet women", I("compression socks", style="footless", aud="women", excl=["feet"])),
 (110430, "wedding dress without train", I("wedding dress", occ="wedding", excl=["train"])),
 (112023, "winter gloves without fingertips women", I("gloves", style="fingerless", aud="women", occ="winter", excl=["fingertips"])),
 (1282, "10 person without mesh tent", I("tent", size="10 person", excl=["mesh"])),
 (809, "1 man tent without poles", I("tent", size="1 person", excl=["poles"])),
 (113212, "womens sandals size 9", I("sandals", size="9", aud="women")),
 (67855, "mens shearling slippers size 12", I("slippers", size="12", material="shearling", aud="men")),
 (86639, "reef sandals boys size 4", I("sandals", size="4", aud="kids", must=["reef"])),
 (81593, "plus size yellow plaid skirt", I("skirt", color="yellow", size="plus", style="plaid")),
 (113044, "womens jeans size 14", I("jeans", size="14", aud="women")),
 (112594, "women petite cocktail dress", I("cocktail dress", size="petite", aud="women", occ="cocktail party")),
 (41553, "flowy white dress plus size", I("dress", color="white", size="plus", style="flowy")),
 (112614, "women s black tennis shoes size 8", I("tennis shoes", color="black", size="8", aud="women")),
 (67579, "mens dress shoes size 6.5", I("dress shoes", size="6.5", aud="men")),
 (114622, "xxl club dress", I("dress", size="XXL", occ="night out")),
 (81497, "plus size dress for cruise", I("dress", size="plus", occ="cruise")),
 (99135, "sun dresses for wedding guest women", I("sundress", aud="women", occ="wedding")),
 (35475, "dresses to wear to a wedding", I("dress", occ="wedding")),
 (32974, "diamond necklace for women wedding", I("necklace", material="diamond", aud="women", occ="wedding")),
 (56650, "juniors prom dress", I("prom dress", occ="prom")),
 (112718, "women's christmas dresses", I("dress", aud="women", occ="christmas")),
 (3992, "3x mens christmas pajamas", I("pajamas", size="3XL", aud="men", occ="christmas")),
 (48631, "halloween pajamas for toddlers 3t girl", I("pajamas", size="3T", aud="kids", occ="halloween")),
 (113031, "womens hiking tees", I("t-shirt", aud="women", occ="hiking")),
 (50618, "hiking leggings women winter", I("leggings", aud="women", occ="hiking", must=["winter"])),
 (113201, "womens running shoes 10.5", I("running shoes", size="10.5", aud="women", occ="running")),
 (112964, "womens durable work shoes", I("work shoes", aud="women", occ="work", must=["durable"])),
 (67862, "mens short sleeve beach shirt", I("shirt", style="short sleeve", aud="men", occ="beach")),
 (113952, "woven beach blanket", I("beach blanket", style="woven", occ="beach")),
 (60165, "large travel backpack for men", I("backpack", size="large", aud="men", occ="travel")),
 (55659, "jean jacket women riped", I("denim jacket", material="denim", style="ripped", aud="women")),
 (47515, "grey wool men beanie", I("beanie", color="grey", material="wool", aud="men")),
 (62245, "light blue ripped jeans for women", I("jeans", color="light blue", style="ripped", aud="women")),
 (46422, "gold hoop earrings for women chunky", I("hoop earrings", color="gold", style="chunky", aud="women")),
 (30990, "cute black sandals for women", I("sandals", color="black", style="cute", aud="women")),
 (113001, "womens gold loafers", I("loafers", color="gold", aud="women")),
 (23727, "casual party dress for women", I("dress", style="casual", aud="women", occ="party")),
 (47180, "gray and white sweater for women", I("sweater", color="grey and white", aud="women")),
 (58886, "knit shorts for women high waisted", I("shorts", material="knit", style="high waisted", aud="women")),
 (97890, "steel toe boots for men", I("work boots", aud="men", must=["steel toe"])),
 (53098, "indoor tanning lotion without bronzer", I("tanning lotion", excl=["bronzer"])),
]

# ---------------------------------------------------------------- Mandarin
# translated: (esci_id of English source, zh text, overrides)
ZH_TR = [
 (101483, "女士网球鞋，25刀以内", {}),
 (85595, "长发公主连衣裙 女款 30块以下", {}),
 (30872, "5块钱以下的窗帘", {}),
 (42183, "参加婚礼穿的正式礼服裙，30加元以内", {}),
 (25119, "女士泳衣 便宜点 10刀以下", {}),
 (19778, "伴娘礼物 20块以内", {}),
 (112915, "女装 20加币以下", {}),
 (45203, "送女生的礼物 20块以内", {}),
 (99709, "女士卫裤 9刀以下", {}),
 (111108, "白色单人床床笠 20块以内", {}),
 (112477, "女士泳衣 10刀以下 包邮", {}),
 (86510, "红色女士托特包", {}),
 (50615, "女款防水轻便登山靴", {}),
 (85373, "男士防水带帽雨衣", {}),
 (114890, "儿童黄色雨衣", {}),
 (111362, "沙發用白色蓋毯", {}),
 (74687, "生日数字蜡烛", {}),
 (43541, "送女生的搞笑咖啡杯", {}),
 (24387, "无把手陶瓷咖啡杯", {}),
 (38844, "适合高个子男生的加长瑜伽垫", {}),
 (1429, "SPF100防晒霜 不含氧苯酮", {}),
 (103291, "不带SPF的有色面霜", {}),
 (108942, "不含苯氧乙醇的维C精华", {}),
 (39199, "不含凡士林的面霜", {}),
 (39234, "敏感肌用的面部防晒", {}),
 (43648, "女士紫紅色口紅", {}),
 (48375, "不含酒精的头发香水", {}),
 (44774, "不用UV灯的甲油胶", {}),
 (76664, "户外地毯 不要橡胶底的", {}),
 (22268, "不带盖子的蜡烛杯", {}),
 (102923, "不带套的抱枕芯", {}),
 (26057, "圣诞节抱枕", {}),
 (58366, "特大号床单，不要超细纤维的", {}),
 (18540, "女士平底靴 不要带跟的", {}),
 (112643, "女鞋 不要鞋带的", {}),
 (61199, "带口袋的打底裤 不要高腰", {}),
 (19273, "男童短裤 不要口袋", {}),
 (15034, "无钢圈文胸", {}),
 (103803, "幼儿水杯 不要吸管", {}),
 (16617, "黑色乳胶手套，不要丁腈的", {}),
 (36443, "男士耳环 不用打耳洞的", {}),
 (110430, "沒有拖尾的婚紗", {}),
 (113212, "女士凉鞋 9码", {}),
 (67855, "男士羊皮毛一体拖鞋 12码", {}),
 (81593, "大码黄色格子半身裙", {}),
 (113044, "女士牛仔裤 14码", {}),
 (112594, "小个子女生穿的鸡尾酒裙", {}),
 (112614, "女款黑色网球鞋 8码", {}),
 (99135, "去参加婚礼穿的女士太阳裙", {}),
 (32974, "婚禮用的女士鑽石項鍊", {}),
 (3992, "男士圣诞睡衣 3XL", {}),
 (48631, "小女孩万圣节睡衣 3T", {}),
 (113201, "女士跑步鞋 10.5码", {}),
 (60165, "男士大容量旅行背包", {}),
 (47515, "男士灰色羊毛毛線帽", {}),
 (62245, "女士浅蓝色破洞牛仔裤", {}),
 (46422, "女士金色粗款圈圈耳环", {}),
 (23727, "女士休闲派对连衣裙", {}),
 (97890, "男士鋼頭工作靴", {}),
 (113952, "編織沙灘毯", {}),
]

ZH_OR = [
 ("适合婚礼穿的香槟色缎面长裙，预算200加币以内", I("dress", color="champagne", material="satin", style="long", aud="women", occ="wedding", pmax=200)),
 ("给老公买的生日礼物，真皮钱包，100块以内", I("wallet", material="leather", aud="men", occ="birthday gift", pmax=100)),
 ("零下二十度能穿的长款羽绒服，女款，M码", I("down jacket", size="M", style="long", aud="women", occ="winter", must=["extra warm"])),
 ("不含香精的婴儿沐浴露", I("body wash", aud="baby", excl=["fragrance"])),
 ("小白鞋 女 37码 不要厚底", I("sneakers", color="white", size="37", aud="women", excl=["platform"])),
 ("50到100块之间的香薰蜡烛 送闺蜜", I("candle", pmin=50, pmax=100, aud="women", occ="gift", must=["scented"])),
 ("适合露营的双人帐篷，防水，300刀以内", I("tent", size="2 person", occ="camping", pmax=300, must=["waterproof"])),
 ("男士纯棉白T恤 XL 不要印花", I("t-shirt", color="white", size="XL", material="cotton", aud="men", excl=["print"])),
 ("情人节送女朋友的项链，925银，不要镀金的", I("necklace", material="sterling silver", aud="women", occ="valentine's day gift", excl=["gold plated"])),
 ("儿童防水雪地靴 30码", I("snow boots", size="30", aud="kids", must=["waterproof"])),
 ("敏感肌可用的无酒精爽肤水", I("toner", must=["sensitive skin"], excl=["alcohol"])),
 ("宽松款卫衣 灰色 男女同款", I("hoodie", color="grey", style="oversized", aud="unisex")),
 ("羊绒围巾 驼色 150加币以下", I("scarf", color="camel", material="cashmere", pmax=150)),
 ("上班穿的低跟黑色单鞋 女 38码", I("heels", color="black", size="38", style="low heel", aud="women", occ="work")),
 ("毕业典礼穿的西装外套 女款", I("blazer", aud="women", occ="graduation")),
 ("无硅油洗发水", I("shampoo", excl=["silicone"])),
 ("有机棉婴儿连体衣 6-12个月", I("onesie", size="6-12m", material="organic cotton", aud="baby")),
 ("跑马拉松用的轻量跑鞋 男 42码", I("running shoes", size="42", aud="men", occ="marathon", must=["lightweight"])),
 ("北欧风陶瓷花瓶 不要塑料的", I("vase", material="ceramic", style="nordic", excl=["plastic"])),
 ("母亲节礼物 丝巾 预算80块", I("scarf", material="silk", aud="women", occ="mother's day gift", pmax=80)),
 ("适合徒步的速干裤 女 S码", I("hiking pants", size="S", aud="women", occ="hiking", must=["quick dry"])),
 ("四季通用的双人被子 不要羽绒的", I("comforter", size="double", must=["all season"], excl=["down"])),
 ("油皮适用的哑光粉底液 30块以下", I("foundation", style="matte", pmax=30, must=["oily skin"])),
 ("万圣节儿童恐龙服装", I("costume", style="dinosaur", aud="kids", occ="halloween")),
 ("不要羊毛的保暖袜子", I("socks", must=["warm"], excl=["wool"])),
 ("圣诞节交换礼物 25刀以内", I("gift", pmax=25, occ="christmas gift exchange")),
 ("适合海边度假的草编包", I("bag", material="straw", occ="beach vacation")),
 ("高腰阔腿牛仔裤 女 26码 浅色", I("jeans", color="light", size="26", style="high waisted wide leg", aud="women")),
 ("不含双酚A的保温杯 500毫升", I("insulated bottle", size="500 ml", excl=["bpa"])),
 ("送爸爸的父亲节礼物 皮带", I("belt", aud="men", occ="father's day gift")),
 ("夏天穿的孕妇连衣裙 M码", I("maternity dress", size="M", aud="women", occ="summer")),
 ("結婚紀念日送老婆的手鍊", I("bracelet", aud="women", occ="anniversary gift")),
 ("轻便的防水登山包 30升", I("hiking backpack", size="30L", occ="hiking", must=["waterproof", "lightweight"])),
 ("纯棉床品四件套 灰色 1.8米床", I("bedding set", color="grey", size="1.8m", material="cotton")),
 ("男士冬季加绒牛仔裤", I("jeans", aud="men", occ="winter", must=["fleece lined"])),
 ("女童公主裙 生日派对穿 120码", I("dress", size="120", style="princess", aud="kids", occ="birthday party")),
 ("无香味的护手霜", I("hand cream", excl=["fragrance"])),
 ("復古風皮質斜背包 女", I("crossbody bag", material="leather", style="vintage", aud="women")),
 ("适合送男生的香水 不要太甜的 200块以内", I("perfume", aud="men", occ="gift", pmax=200, excl=["sweet scent"])),
 ("办公室穿的真丝衬衫 白色 女 不要透的", I("blouse", color="white", material="silk", aud="women", occ="work", excl=["sheer"])),
]

# ---------------------------------------------------------------- Cantonese / mixed
# translated: (esci_id, text, language)
YUE_TR = [
 (18540, "女裝平底靴，唔要有踭", "yue"),
 (112643, "女裝鞋 唔要綁鞋帶嘅", "yue"),
 (61199, "有袋嘅 leggings 唔要高腰", "mixed"),
 (19273, "男仔短褲 唔要袋", "yue"),
 (15034, "冇鋼圈嘅胸圍", "yue"),
 (103803, "幼兒水樽，唔要有飲管嘅", "yue"),
 (110430, "冇拖尾嘅婚紗", "yue"),
 (113212, "女裝涼鞋 9號", "yue"),
 (81593, "大碼黃色格仔半截裙", "yue"),
 (113044, "女裝牛仔褲 14碼", "yue"),
 (50615, "女裝防水輕身行山靴", "yue"),
 (85373, "男裝防水有帽雨褸", "yue"),
 (114890, "小朋友黃色雨褸", "yue"),
 (111362, "梳化用嘅白色毛毯", "yue"),
 (74687, "生日用嘅數字蠟燭", "yue"),
 (24387, "冇耳仔嘅陶瓷咖啡杯", "yue"),
 (1429, "SPF100 防曬，唔要含 oxybenzone", "mixed"),
 (108942, "唔含 phenoxyethanol 嘅維C精華", "mixed"),
 (39234, "敏感肌用嘅面部防曬", "yue"),
 (43648, "女裝紫紅色唇膏", "yue"),
 (76664, "戶外地氈 唔要膠底", "yue"),
 (58366, "King size 床單 唔要 microfiber", "mixed"),
 (36443, "男仔耳環 唔使穿耳嗰啲", "yue"),
 (67855, "男裝羊皮毛拖鞋 12號", "yue"),
 (112614, "女裝黑色網球鞋 8號", "yue"),
 (99135, "去飲 wedding 著嘅女裝 sundress", "mixed"),
 (3992, "男裝聖誕睡衣 3XL", "yue"),
 (48631, "細路女萬聖節睡衣 3T", "yue"),
 (113201, "女裝跑鞋 10.5號", "yue"),
 (60165, "男裝大容量旅行背囊", "yue"),
 (62245, "女裝淺藍色爛牛仔褲", "yue"),
 (46422, "女裝金色粗身圈圈耳環", "yue"),
 (97890, "男裝鋼頭工作靴", "yue"),
 (101483, "女裝 tennis shoes，25蚊以下", "mixed"),
 (30872, "5蚊以下嘅窗簾", "yue"),
 (42183, "去飲 wedding 著嘅 formal dress，budget 30 蚊", "mixed"),
 (19778, "伴娘禮物 under $20", "mixed"),
 (111108, "白色單人床床笠 20蚊以內", "yue"),
 (112477, "女裝泳衣 10蚊以下 包運費", "yue"),
 (23727, "女裝 casual 派對裙", "mixed"),
]

YUE_OR = [
 ("黑色波鞋 平啲嘅 100蚊以下", "yue", I("sneakers", color="black", pmax=100)),
 ("送俾阿媽嘅生日禮物，頸巾，50蚊以內", "yue", I("scarf", aud="women", occ="birthday gift", pmax=50)),
 ("冬天著嘅長褸 女裝 M碼 唔要羊毛", "yue", I("coat", size="M", style="long", aud="women", occ="winter", excl=["wool"])),
 ("行山用嘅防水褸 男裝 L碼", "yue", I("rain jacket", size="L", aud="men", occ="hiking", must=["waterproof"])),
 ("啱返工著嘅黑色平底鞋 女 37碼", "yue", I("flats", color="black", size="37", aud="women", occ="work")),
 ("有冇純棉嘅BB連身衣？3至6個月", "yue", I("onesie", size="3-6m", material="cotton", aud="baby")),
 ("結婚週年送俾老婆嘅手鏈，200蚊以內", "yue", I("bracelet", aud="women", occ="anniversary gift", pmax=200)),
 ("唔要有酒精嘅爽膚水", "yue", I("toner", excl=["alcohol"])),
 ("細路仔防水雪靴", "yue", I("snow boots", aud="kids", must=["waterproof"])),
 ("灰色衛衣 男女都啱著 寬身", "yue", I("hoodie", color="grey", style="oversized", aud="unisex")),
 ("真皮銀包 男裝 黑色", "yue", I("wallet", color="black", material="leather", aud="men")),
 ("有冇平啲嘅瑜伽墊，厚身啲，唔要有膠味嗰啲", "yue", I("yoga mat", must=["thick"], excl=["rubber smell"])),
 ("聖誕節交換禮物，100蚊以內", "yue", I("gift", occ="christmas gift exchange", pmax=100)),
 ("母親節禮物，唔要花", "yue", I("gift", aud="women", occ="mother's day gift", excl=["flowers"])),
 ("去海邊戴嘅草帽", "yue", I("hat", material="straw", occ="beach")),
 ("唔要鋼圈嘅運動胸圍 中碼", "yue", I("sports bra", size="M", excl=["underwire"])),
 ("女裝高腰闊腳褲 卡其色", "yue", I("wide-leg pants", color="khaki", style="high waisted", aud="women")),
 ("二百蚊到三百蚊嘅香水 送男朋友", "yue", I("perfume", aud="men", occ="gift", pmin=200, pmax=300)),
 ("防滑嘅浴室地墊", "yue", I("bath mat", must=["non-slip"])),
 ("細碼羊絨冷衫 米白色", "yue", I("sweater", color="off-white", size="S", material="cashmere")),
 ("唔要膠嘅環保水樽", "yue", I("water bottle", must=["eco-friendly"], excl=["plastic"])),
 ("想搵對返工著得嘅皮鞋，男裝 42碼，唔要尖頭", "yue", I("dress shoes", size="42", material="leather", aud="men", occ="work", excl=["pointed toe"])),
 ("畢業禮著嘅連身裙", "yue", I("dress", occ="graduation")),
 ("露營用嘅睡袋，零度都夠暖嗰啲", "yue", I("sleeping bag", occ="camping", must=["rated 0c"])),
 ("加拿大冬天著得嘅羽絨，買俾老豆", "yue", I("down jacket", aud="men", occ="winter", must=["extra warm"])),
 # code-mixed (Cantonese + English)
 ("black 波鞋 under $100", "mixed", I("sneakers", color="black", pmax=100)),
 ("送俾阿媽嘅 birthday gift, budget 50", "mixed", I("gift", aud="women", occ="birthday gift", pmax=50)),
 ("想搵件 waterproof 嘅 rain jacket，男裝 size M", "mixed", I("rain jacket", size="M", aud="men", must=["waterproof"])),
 ("有冇 vegan leather 嘅 tote bag？唔要真皮", "mixed", I("tote bag", material="vegan leather", excl=["genuine leather"])),
 ("wedding guest dress 唔要白色，$150 以下", "mixed", I("dress", occ="wedding", pmax=150, excl=["white"])),
 ("買條 jeans 俾個仔，size 10，唔要 ripped 嘅", "mixed", I("jeans", size="10", aud="kids", excl=["ripped"])),
 ("我要 high waist 嘅 leggings，有 pocket，size S", "mixed", I("leggings", size="S", style="high waisted", must=["pockets"])),
 ("平啲嘅 hiking boots，女裝 size 7", "mixed", I("hiking boots", size="7", aud="women", occ="hiking")),
 ("想買 scented candle 送 colleague，$30 以內", "mixed", I("candle", occ="gift", pmax=30, must=["scented"])),
 ("有冇 fragrance-free 嘅 moisturizer 啱 sensitive skin", "mixed", I("moisturizer", must=["sensitive skin"], excl=["fragrance"])),
 ("真皮銀包 男裝 唔要有 logo", "mixed", I("wallet", material="leather", aud="men", excl=["logo"])),
 ("Christmas party 著嘅 sequin dress，金色", "mixed", I("dress", color="gold", material="sequin", occ="christmas party")),
 ("求推介 oversized hoodie，灰色，unisex", "mixed", I("hoodie", color="grey", style="oversized", aud="unisex")),
 ("個女要 rain boots，粉紅色，size 11", "mixed", I("rain boots", color="pink", size="11", aud="kids")),
 ("搵 cashmere scarf 送老公 birthday，200 蚊 budget", "mixed", I("scarf", material="cashmere", aud="men", occ="birthday gift", pmax=200)),
 ("想要啲 non-slip 嘅 bath mat，灰色", "mixed", I("bath mat", color="grey", must=["non-slip"])),
 ("2 person tent 啱 camping，$200 以下，要 waterproof", "mixed", I("tent", size="2 person", occ="camping", pmax=200, must=["waterproof"])),
 ("我老婆想要 gold hoop earrings，唔要 plated 嘅", "mixed", I("hoop earrings", color="gold", aud="women", excl=["plated"])),
 ("sunscreen SPF50 唔好 greasy", "mixed", I("sunscreen", must=["spf 50"], excl=["greasy"])),
 ("細路 Halloween costume，恐龍，size 4T", "mixed", I("costume", size="4T", style="dinosaur", aud="kids", occ="halloween")),
 ("有冇 linen shirt 男裝，白色，夏天著", "mixed", I("shirt", color="white", material="linen", aud="men", occ="summer")),
 ("Valentine's 送女朋友嘅 necklace，sterling silver，100 蚊以下", "mixed", I("necklace", material="sterling silver", aud="women", occ="valentine's day gift", pmax=100)),
 ("throw blanket 擺梳化，要 soft 啲，唔要 polyester", "mixed", I("throw blanket", must=["soft"], excl=["polyester"])),
 ("揀緊 running shoes，男 size 9.5，唔要白色", "mixed", I("running shoes", size="9.5", aud="men", occ="running", excl=["white"])),
 ("平啲嘅 yoga mat，$40 以下，eco-friendly", "mixed", I("yoga mat", pmax=40, must=["eco-friendly"])),
 ("BB 嘅 organic cotton 連身衣 0-3 months", "mixed", I("onesie", size="0-3m", material="organic cotton", aud="baby")),
 ("送媽咪嘅 Mother's Day gift，silk scarf，50 至 80 蚊", "mixed", I("scarf", material="silk", aud="women", occ="mother's day gift", pmin=50, pmax=80)),
 ("ski jacket 女裝 size L，唔要黑色，USD 300 以下", "mixed", I("ski jacket", size="L", aud="women", occ="skiing", pmax=300, cur="USD", excl=["black"])),
 ("港幣 500 蚊以下嘅 smart casual blazer 男裝", "mixed", I("blazer", style="smart casual", aud="men", pmax=500, cur="HKD")),
 ("office 著嘅 low heels 女裝 size 6，唔要漆皮", "mixed", I("heels", size="6", style="low heel", aud="women", occ="work", excl=["patent leather"])),
 ("搵 kids 嘅 snow pants，size 6，要 waterproof", "mixed", I("snow pants", size="6", aud="kids", must=["waterproof"])),
 ("graduation 送 friend 嘅 gift，$50 以下，唔要 flowers", "mixed", I("gift", occ="graduation gift", pmax=50, excl=["flowers"])),
 # code-mixed (Mandarin + English)
 ("想买一双 white sneakers 女款 37码 不要 platform", "mixed", I("sneakers", color="white", size="37", aud="women", excl=["platform"])),
 ("求推荐 hiking 用的 backpack 30L 预算 100 刀", "mixed", I("backpack", size="30L", occ="hiking", pmax=100)),
 ("想找 cropped cardigan，M码，不要 polyester", "mixed", I("cardigan", size="M", style="cropped", excl=["polyester"])),
]


def tags(g, lang):
    return {"has_price": g["price_min"] is not None or g["price_max"] is not None,
            "has_negation": len(g["exclude"]) > 0,
            "code_mixed": lang == "mixed",
            "has_occasion": g["occasion"] is not None,
            "has_size": g["attributes"]["size"] is not None}


def row(n, text, lang, source, eid, g):
    g = copy.deepcopy(g); g["language"] = lang
    return {"id": f"q{n:03d}", "text": text, "language": lang, "tags": tags(g, lang),
            "source": source, "esci_query_id": eid, "gold_intent": g,
            "needs_human_review": lang != "en"}


def main():
    t = pq.read_table(sys.argv[1], columns=["query_id", "query", "product_locale"])
    esci = {}
    for qid, q, loc in zip(*[t.column(c).to_pylist() for c in ["query_id", "query", "product_locale"]]):
        if loc == "us":
            esci.setdefault(qid, q)
    en = {}
    for eid, text, g in EN:
        assert esci.get(eid) == text, (eid, text, esci.get(eid))
        en[eid] = g
    assert len(EN) == 100 and len(en) == 100, len(EN)
    assert len(ZH_TR) == 60 and len(ZH_OR) == 40, (len(ZH_TR), len(ZH_OR))
    assert len(YUE_TR) + len(YUE_OR) == 100, (len(YUE_TR), len(YUE_OR))
    rows, n = [], 1
    for eid, text, g in EN:
        rows.append(row(n, text, "en", "esci", eid, g)); n += 1
    for eid, text, ov in ZH_TR:
        g = copy.deepcopy(en[eid]); g.update(ov)
        rows.append(row(n, text, "zh", "translated", eid, g)); n += 1
    for text, g in ZH_OR:
        rows.append(row(n, text, "zh", "original", None, g)); n += 1
    for eid, text, lang in YUE_TR:
        rows.append(row(n, text, lang, "translated", eid, en[eid])); n += 1
    for text, lang, g in YUE_OR:
        rows.append(row(n, text, lang, "original", None, g)); n += 1
    out = sys.argv[2]
    with open(f"{out}/queries.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # starter60: every 5th en / zh row; 10 yue + 10 mixed evenly spaced
    en_r = [r for r in rows if r["language"] == "en"][::5]
    zh_r = [r for r in rows if r["language"] == "zh"][::5]
    yue = [r for r in rows if r["language"] == "yue"]
    mix = [r for r in rows if r["language"] == "mixed"]
    pick = lambda xs, k: [xs[int(i * len(xs) / k)] for i in range(k)]
    st = en_r + zh_r + sorted(pick(yue, 10) + pick(mix, 10), key=lambda r: r["id"])
    with open(f"{out}/starter60.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in st:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("wrote", len(rows), "queries,", len(st), "starter")


if __name__ == "__main__":
    main()
