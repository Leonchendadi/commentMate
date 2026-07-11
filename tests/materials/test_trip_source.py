from commentmate.materials.sources.trip import parse_trip_materials


def test_trip_material_source_has_hard_ten_review_limit() -> None:
    import json

    comments = [
        {"content": f"酒店房间干净，前台服务热情，这是第{index}条完整入住评价。"}
        for index in range(15)
    ]
    payload = (
        'J0:["$",null,'
        + json.dumps(
            {
                "hotelDetailResponse": {"hotelBaseInfo": {"nameInfo": {"name": "来源酒店"}}},
                "commentList": comments,
            },
            ensure_ascii=False,
        )
        + "]"
    )
    page = f"<script>self.__next_f.push({json.dumps([1, payload])})</script>"

    result = parse_trip_materials(page)

    assert result.hotel_name == "来源酒店"
    assert len(result.candidates) == 10
