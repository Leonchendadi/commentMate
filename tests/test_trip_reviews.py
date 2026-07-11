import json
from unittest.mock import patch

from commentmate.utils.trip_reviews import fetch_trip_reviews, parse_trip_reviews, write_reviews


def test_fetch_trip_reviews_does_not_inherit_system_proxy() -> None:
    page = _next_payload_page(
        'J0:["$",null,'
        + json.dumps(
            {
                "hotelDetailResponse": {
                    "hotelBaseInfo": {"nameInfo": {"name": "Source Hotel"}}
                },
                "commentList": [{"content": "Room was clean and service was helpful."}],
            }
        )
        + "]"
    )
    with patch("commentmate.utils.trip_reviews.httpx.Client") as client:
        client.return_value.__enter__.return_value.get.return_value.status_code = 200
        client.return_value.__enter__.return_value.get.return_value.text = page
        response = client.return_value.__enter__.return_value.get.return_value
        response.raise_for_status.return_value = None

        fetch_trip_reviews("https://sg.trip.com/hotels/detail/example")

    assert client.call_args.kwargs["trust_env"] is False


def test_parse_trip_reviews_keeps_only_hotel_name_and_content() -> None:
    payload = (
        'J0:["$","@f",null,'
        + json.dumps(
            {
                "hotelDetailResponse": {
                    "hotelBaseInfo": {
                        "nameInfo": {
                            "name": "Yicheng Hotel",
                            "nameLocale": "Yicheng Hotel",
                        }
                    }
                },
                "groupList": [
                    {
                        "commentList": [
                            {
                                "content": "Front desk was helpful.",
                                "createDate": "2026-07-06",
                                "userInfo": {"nickName": "Guest"},
                            },
                            {
                                "content": "Room was clean and quiet.",
                                "checkinDate": "2026-07-01",
                            },
                        ]
                    }
                ],
            }
        )
        + "]"
    )
    page_html = _next_payload_page(payload)

    reviews = parse_trip_reviews(page_html, max_reviews=10)

    assert reviews[0].hotel_name == "Yicheng Hotel"
    assert [review.content for review in reviews] == [
        "Front desk was helpful.",
        "Room was clean and quiet.",
    ]
    assert set(reviews[0].__dict__) == {"hotel_name", "content"}


def test_parse_trip_reviews_uses_visible_review_fallback() -> None:
    page_html = """
    <html><head><title>Fallback Hotel - 2026 Prices</title></head><body>
    <div class="components_commentTextPrimary__abc" aria-label="Visible guest review.">
      Visible guest review.
    </div>
    </body></html>
    """

    reviews = parse_trip_reviews(page_html)

    assert reviews[0].hotel_name == "Fallback Hotel"
    assert reviews[0].content == "Visible guest review."


def test_write_reviews_csv_has_no_private_columns() -> None:
    payload = (
        'J0:["$",null,'
        + json.dumps(
            {
                "hotelDetailResponse": {
                    "hotelBaseInfo": {"nameInfo": {"name": "Yicheng Hotel"}}
                },
                "commentList": [{"content": "Nice stay"}],
            }
        )
        + "]"
    )
    page_html = _next_payload_page(payload)
    reviews = parse_trip_reviews(page_html)

    import io

    output = io.StringIO()
    write_reviews(reviews, output_format="csv", stream=output)

    assert output.getvalue() == "hotel_name,content\r\nYicheng Hotel,Nice stay\r\n"


def _next_payload_page(payload: str) -> str:
    pushed = json.dumps([1, payload])
    return f"<html><body><script>self.__next_f.push({pushed})</script></body></html>"
