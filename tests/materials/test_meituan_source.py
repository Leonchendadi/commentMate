from commentmate.materials.sources.meituan import parse_meituan_markdown


def test_parse_meituan_keeps_only_guest_review_bodies() -> None:
    markdown = """
已选通风采光相关共126条

匿名用户

4月28日

情侣出游

来自大众点评

房间采光充足，通风效果很好，住着不压抑，卫生间干净无异味，晚上休息很安静。

TA赞了：卫生间卫生、房间味道

商家回应：

尊敬的宾客，非常感谢您对我们酒店的好评，期待再次光临！

美团致力于呈现真实的评价

匿名用户

6月20日

消费后评价

2026/06入住

酒店整体让人满意。客房卫生做得细致，热水供应稳定，工作人员有礼貌，有需求能及时回应。

商家回应：

感谢您的肯定，祝旅途愉快！
"""

    result = parse_meituan_markdown(markdown)

    assert result.candidates == [
        "房间采光充足，通风效果很好，住着不压抑，卫生间干净无异味，晚上休息很安静。",
        "酒店整体让人满意。客房卫生做得细致，热水供应稳定，工作人员有礼貌，有需求能及时回应。",
    ]
    combined = "".join(result.candidates)
    assert "匿名用户" not in combined
    assert "TA赞了" not in combined
    assert "商家回应" not in combined
    assert "美团致力" not in combined


def test_parse_meituan_rejects_unstructured_text() -> None:
    result = parse_meituan_markdown("匿名用户\n内容边界不完整\n商家回应：\n感谢支持")

    assert result.candidates == []
    assert result.rejection_counts == {"low_confidence_boundary": 1}
