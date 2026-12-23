import pandas as pd
import pytest

import mpesa_wrapped as mw


@pytest.mark.parametrize(
    ("value", "expected"),
    [("-1,250.00", 1250.0), ("300.50", 300.5), ("", 0.0), ("-", 0.0), (None, 0.0)],
)
def test_clean_amount(value, expected):
    assert mw.clean_amount(value) == expected


@pytest.mark.parametrize(
    ("details", "expected"),
    [
        ("Customer Transfer to 07******123 - JANE DOE", "JANE DOE|07******123"),
        ("Funds received from - 07******456 JOHN ROE", "JOHN ROE|07******456"),
        (
            "Pay Bill to 888880 - TEST POWER Acc. 1234",
            "TEST POWER|888880  Acc: 1234",
        ),
        ("Airtime Purchase", "Airtime Purchase|"),
    ],
)
def test_extract_recipient(details, expected):
    assert mw.extract_recipient(details) == expected


def sample_frame():
    return pd.DataFrame(
        {
            "Receipt": ["REAL000001", "REAL000002", "REAL000003"],
            "Details": [
                "Funds received from 07******456 - JOHN ROE",
                "OverDraft of Credit Party",
                "Customer Transfer to 07******123 - JANE DOE",
            ],
            "Paid_In": [1000.0, 200.0, 0.0],
            "Withdrawn": [0.0, 0.0, 700.0],
            "Entity": [
                "JOHN ROE|07******456",
                "OverDraft of Credit Party|",
                "JANE DOE|07******123",
            ],
        }
    )


def test_money_received_excludes_fuliza():
    assert mw.money_received(sample_frame()) == 1000.0


def test_sample_data_is_invented_and_repeatable():
    first = mw.sample_transactions()
    assert set(first["Receipt"]) == {"SAMPLE0000"}
    assert first.equals(mw.sample_transactions())


def test_sample_flag_needs_no_statement(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["mpesa_wrapped.py", "--sample"])
    mw.main()
    assert (tmp_path / mw.SAMPLE_IMAGE).is_file()
