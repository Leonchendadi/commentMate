from commentmate.materials.pipeline import process_candidates


def test_pipeline_filters_private_low_quality_and_non_hotel_content() -> None:
    result = process_candidates(
        [
            "不错，推荐。",
            "房间很干净，需要联系我请加微信 abc123456，服务也很好。",
            "这家火锅店菜品丰富，锅底味道不错，服务员上菜很快。",
            "房间干净整洁，床品舒适，前台办理入住很快，夜间休息也安静。",
        ],
        existing_materials=[],
    )

    assert [item.body for item in result.accepted] == [
        "房间干净整洁，床品舒适，前台办理入住很快，夜间休息也安静。"
    ]
    assert result.rejection_counts == {
        "too_short": 1,
        "private_information": 1,
        "not_hotel_review": 1,
    }


def test_pipeline_deduplicates_exact_and_near_template_reviews() -> None:
    first = "房间干净整洁，采光通风很好，前台服务热情，办理入住速度很快。"
    result = process_candidates(
        [
            first,
            "房间干净整洁！采光通风很好；前台服务热情，办理入住速度很快。",
            "房间干净卫生，采光通风不错，前台服务周到，办理入住效率很高。",
            "酒店位置靠近地铁站，周边吃饭方便，晚上房间安静，床品也很舒适。",
        ],
        existing_materials=[],
    )

    assert [item.body for item in result.accepted] == [
        first,
        "酒店位置靠近地铁站，周边吃饭方便，晚上房间安静，床品也很舒适。",
    ]
    assert result.exact_duplicate_count == 1
    assert result.near_duplicate_count == 1
