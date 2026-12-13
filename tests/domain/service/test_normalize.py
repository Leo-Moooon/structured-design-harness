import datetime as dt

from src.domain.service.normalize import extract, mask_pii, quote_in

TODAY = dt.date(2026, 12, 13)


def test_dates_without_a_year_resolve_to_the_nearest_year() -> None:
    found = extract("참여 11/23~12/20, 발표 12/29, 발송 1/31까지", TODAY)

    assert found.ranges == [(dt.date(2026, 11, 23), dt.date(2026, 12, 20))]
    assert dt.date(2027, 1, 31) in found.dates
    assert found.numbers == []


def test_written_formats_are_read_as_the_same_values() -> None:
    assert extract("12월 1일부터 14일까지", TODAY).ranges == [
        (dt.date(2026, 12, 1), dt.date(2026, 12, 14))
    ]
    assert extract("발표 2026.12.18", TODAY).dates == [dt.date(2026, 12, 18)]
    assert extract("1,000명", TODAY).counts == [1000]
    assert extract("에어팟 백 명, 열다섯 명", TODAY).counts == [100, 15]


def test_native_numbers_starting_with_a_sino_digit_are_read() -> None:
    assert extract("일곱 명, 일곱명, 스물일곱 명, 이십 명", TODAY).counts == [
        7,
        7,
        27,
        20,
    ]


def test_digits_inside_dates_and_times_are_not_counts() -> None:
    found = extract("12/14 기준, 10:00 발표", TODAY)

    assert found.numbers == [] and found.counts == []
    assert found.times == ["10:00"]


def test_quote_cut_in_the_middle_of_a_number_is_not_found() -> None:
    assert not quote_in("이용권 1", "북클럽 1개월 이용권 10명이에요")
    assert not quote_in("TOP 2", "TOP 20 페이지")
    assert quote_in("이용권 10명", "북클럽 1개월 이용권 10명이에요")


def test_phone_numbers_and_emails_are_masked() -> None:
    assert (
        mask_pii("문의 010-1234-5678, a.b@example.com") == "문의 [전화번호], [이메일]"
    )
