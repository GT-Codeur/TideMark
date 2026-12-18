import pytest

from tidemark_core.pii import redact


@pytest.mark.parametrize("text, expected", [
    ("My number is 416-628-7971.", "My number is [PHONE]."),
    ("My number is (647) 660 9168.", "My number is [PHONE]."),
    ("Reach me at +1 905.257.2966.", "Reach me at [PHONE]."),
    ("Call +44 20 7946 0958 please", "Call [PHONE] please"),
    ("My account number is SB-5163355.", "My account number is [ACCOUNT]."),
    ("See https://skerrywick-help.example.com/ticket/602055", "See [URL]"),
    ("Contact alicia.okafor56@example.com. - Alicia Okafor", "Contact [EMAIL]. - [NAME]"),
    ("Write to marcus.bergstrom37@example.com. This is Marcus Bergstrom.", "Write to [EMAIL]. This is [NAME]."),
    ("Regards, Pierre Singh", "Regards, [NAME]"),
    ("Merci. - Sofia Chowdhury Account SB-9595931.", "Merci. - [NAME] Account [ACCOUNT]."),
])
def test_personal_data_is_replaced(text, expected):
    assert redact(text)[0] == expected


def test_kinds_found_are_reported():
    _, found = redact("Contact jo.smith@example.com or 416-555-0188. - Jo Smith")
    assert found == ["EMAIL", "NAME", "PHONE"]


def test_shouting_is_not_taken_for_a_name():
    text = "THIS IS NOT FIXED. THE APP CRASHES."
    assert redact(text) == (text, [])


def test_company_handle_is_kept():
    assert redact("Thanks @SkerrywickCare for nothing")[0] == "Thanks @SkerrywickCare for nothing"


def test_words_containing_a_name_are_kept():
    # 'Dev' is a first name in the pack; 'device' must survive
    assert redact("My device is down. - Dev Raman")[0] == "My device is down. - [NAME]"
