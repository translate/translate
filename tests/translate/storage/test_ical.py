from io import BytesIO, StringIO

import pytest

from translate.storage import ical


@pytest.mark.parametrize("with_unit", [False, True])
def test_serialize_unparsed(with_unit: bool) -> None:
    store = ical.icalfile()
    if with_unit:
        unit = store.addsourceunit("Summary")
        unit.addlocation("[uid1@example.com]SUMMARY")
        unit.target = "Translated summary"

    out = StringIO()
    store.serialize(out)

    assert out.getvalue() == ""


def test_parse_and_serialize_translation() -> None:
    content = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Translate Toolkit//EN
BEGIN:VEVENT
UID:uid1@example.com
DTSTART:19970714T170000Z
DTSTAMP:19970714T170000Z
SUMMARY:Summary
END:VEVENT
END:VCALENDAR
""".replace("\n", "\r\n")
    store = ical.icalfile()
    store.parse(content.encode())

    assert len(store.units) == 1
    unit = store.units[0]
    assert unit.source == "Summary"
    assert unit.getlocations() == ["[uid1@example.com]SUMMARY"]
    unit.target = "Translated summary"

    out = StringIO()
    store.serialize(out)

    assert out.getvalue() == content.replace(
        "SUMMARY:Summary", "SUMMARY:Translated summary"
    )


def test_parse_vevent_without_dtstart() -> None:
    source = (
        b"BEGIN:VCALENDAR\r\n"
        b"VERSION:2.0\r\n"
        b"PRODID:-//Test//Test//EN\r\n"
        b"METHOD:CANCEL\r\n"
        b"BEGIN:VEVENT\r\n"
        b"UID:event-1\r\n"
        b"DTSTAMP:20260101T000000Z\r\n"
        b"SUMMARY:Cancelled meeting\r\n"
        b"END:VEVENT\r\n"
        b"END:VCALENDAR\r\n"
    )
    store = ical.icalfile(BytesIO(source))

    assert len(store.units) == 1
    assert store.units[0].source == "Cancelled meeting"
    assert store.units[0].getlocations() == ["[event-1]SUMMARY"]
    assert store.units[0].getnotes() == ""

    store.units[0].target = "Updated cancellation"
    reloaded = ical.icalfile(BytesIO(bytes(store)))
    assert [unit.source for unit in reloaded.units] == ["Updated cancellation"]
