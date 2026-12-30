"""Profile and display units on GET/PATCH /v1/me (D-101)."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.modules.auth.models import AppUser


def test_profile_read_and_update_with_if_match(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    user = make_user("profile@agrect.app", "profile-password")
    headers = auth_header(user)
    read = client.get("/v1/me", headers=headers)
    assert read.status_code == 200
    assert read.headers["ETag"] == "1"
    assert read.json()["role"] == "owner"

    change = {"name": "  Amina B.  ", "phone": "+213555123456", "language": "ar"}
    assert client.patch("/v1/me", headers=headers, json=change).status_code == 428
    stale = client.patch("/v1/me", headers={**headers, "If-Match": "5"}, json=change)
    assert stale.status_code == 409
    saved = client.patch("/v1/me", headers={**headers, "If-Match": "1"}, json=change)
    assert saved.status_code == 200, saved.text
    assert saved.headers["ETag"] == "2"
    body = saved.json()
    assert (body["name"], body["phone"], body["language"]) == ("Amina B.", "+213555123456", "ar")
    assert body["email"] == "profile@agrect.app"
    assert body["version"] == 2

    # Email and role are read-only: sent values are ignored.
    ignored = client.patch(
        "/v1/me",
        headers={**headers, "If-Match": "2"},
        json={"email": "other@agrect.app", "role": "admin"},
    )
    assert ignored.status_code == 200
    assert ignored.json()["email"] == "profile@agrect.app"
    assert ignored.json()["role"] == "owner"

    cleared = client.patch("/v1/me", headers={**headers, "If-Match": "3"}, json={"phone": ""})
    assert cleared.json()["phone"] is None
    assert cleared.json()["name"] == "Amina B."


def test_phone_must_be_e164_and_language_known(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    user = make_user("phone@agrect.app", "phone-password")
    headers = {**auth_header(user), "If-Match": "1"}
    for phone in ("0555123456", "+0213555", "+213 555 12 34", "+2135551234567890", "abc"):
        response = client.patch("/v1/me", headers=headers, json={"phone": phone})
        assert response.status_code == 422, phone
        assert response.json()["fields"] == {"phone": "me.phone_invalid"}
    bad_language = client.patch("/v1/me", headers=headers, json={"language": "de"})
    assert bad_language.status_code == 422
    too_long = client.patch("/v1/me", headers=headers, json={"name": "x" * 201})
    assert too_long.json()["fields"] == {"name": "me.name_too_long"}
    assert client.get("/v1/me", headers=headers).json()["version"] == 1


def test_units_are_stored_only(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    user = make_user("units@agrect.app", "units-password")
    headers = auth_header(user)
    assert client.get("/v1/me", headers=headers).json()["units"] == {
        "light": "j_cm2",
        "humidity_deficit": "g_m3",
    }
    light = client.patch(
        "/v1/me", headers={**headers, "If-Match": "1"}, json={"units": {"light": "mol_m2_par"}}
    )
    assert light.json()["units"] == {"light": "mol_m2_par", "humidity_deficit": "g_m3"}
    deficit = client.patch(
        "/v1/me",
        headers={**headers, "If-Match": "2"},
        json={"units": {"humidity_deficit": "g_kg"}},
    )
    assert deficit.json()["units"] == {"light": "mol_m2_par", "humidity_deficit": "g_kg"}
    unknown = client.patch(
        "/v1/me", headers={**headers, "If-Match": "3"}, json={"units": {"light": "lux"}}
    )
    assert unknown.status_code == 422
    # No conversion: weather values keep their stored units whatever the preference.
    assert client.get("/v1/me", headers=headers).json()["version"] == 3


def test_weather_values_picked_for_today_and_top_bar(
    client: TestClient,
    make_user: Callable[[str, str], AppUser],
    auth_header: Callable[[AppUser], dict[str, str]],
) -> None:
    """D-141: up to 5 values per place; defaults until the person picks."""
    user = make_user("weather-values@agrect.app", "weather-password")
    headers = auth_header(user)
    assert client.get("/v1/me", headers=headers).json()["weather_values"] == {
        "today": ["temp", "rh", "wind", "rain", "et0"],
        "strip": ["temp", "rh", "wind", "radiation", "rad_sum"],
    }
    picked = client.patch(
        "/v1/me",
        headers={**headers, "If-Match": "1"},
        json={"weather_values": {"today": ["frost_h", "vpd", "temp"]}},
    )
    assert picked.status_code == 200, picked.text
    assert picked.json()["weather_values"] == {
        "today": ["frost_h", "vpd", "temp"],
        "strip": ["temp", "rh", "wind", "radiation", "rad_sum"],
    }
    too_many = client.patch(
        "/v1/me",
        headers={**headers, "If-Match": "2"},
        json={"weather_values": {"strip": ["temp", "rh", "wind", "rain", "et0", "vpd"]}},
    )
    assert too_many.status_code == 422
    assert too_many.json()["fields"] == {"weather_values.strip": "me.weather_values_invalid"}
    for bad in ([], ["temp", "temp"]):
        refused = client.patch(
            "/v1/me", headers={**headers, "If-Match": "2"}, json={"weather_values": {"today": bad}}
        )
        assert refused.status_code == 422
    unknown = client.patch(
        "/v1/me", headers={**headers, "If-Match": "2"}, json={"weather_values": {"today": ["snow"]}}
    )
    assert unknown.status_code == 422
    assert client.get("/v1/me", headers=headers).json()["version"] == 2
