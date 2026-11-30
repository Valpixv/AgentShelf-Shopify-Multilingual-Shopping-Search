"""Rule layer of intent/translate.py (no MT model needed)."""

from intent.translate import _FILLER, _segments, is_cjk, to_mandarin


def test_cantonese_words_and_flat_beats_cheap():
    out = to_mandarin("女裝平底靴，唔要有踭")
    assert "flat" in out and "便宜" not in out and "heels" in out and " no " in out


def test_negation_becomes_positive_product():
    assert "clip-on" in to_mandarin("男士耳环 不用打耳洞的")
    assert "pillow insert" in to_mandarin("不带套的抱枕芯")
    assert "without train" in to_mandarin("冇拖尾嘅婚紗")


def test_prices_become_english():
    assert "under 100 dollars" in to_mandarin("黑色波鞋 一百蚊以下")
    assert "between 50 and 100 dollars" in to_mandarin("50到100块之间的香薰蜡烛")
    assert "under 200 CAD" in to_mandarin("预算200加币以内")


def test_daughter_is_girls_not_women():
    out = to_mandarin("個女要 rain boots")
    assert "girls" in out and "women" not in out


def test_segments_keep_english_pieces():
    segs = _segments(to_mandarin("搵 kids 嘅 snow pants，size 6"))
    assert any(not c and "snow pants" in p for c, p in segs)
    assert not is_cjk("snow pants")


def test_filler_fragments_are_dropped():
    assert _FILLER.match("的") and _FILLER.match("想要") and not _FILLER.match("孕妇")
