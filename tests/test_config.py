import pytest

from edstem_mcp.config import ConfigError, load_settings


def test_missing_token_explains_how_to_fix():
    with pytest.raises(ConfigError, match="edstem.org/us/settings/api-tokens") as exc:
        load_settings({})
    assert "edstem-mcp token set" in str(exc.value)


def test_env_token_wins_over_credential_store():
    s = load_settings({"ED_API_TOKEN": "from-env"}, token_lookup=lambda: "from-store")
    assert (s.token, s.token_source) == ("from-env", "env")


def test_credential_store_used_when_env_missing():
    s = load_settings({}, token_lookup=lambda: "from-store")
    assert (s.token, s.token_source) == ("from-store", "credential store")


def test_credential_store_used_when_env_is_unexpanded_reference():
    s = load_settings({"ED_API_TOKEN": "${ED_API_TOKEN}"}, token_lookup=lambda: "from-store")
    assert s.token == "from-store"


def test_default_lookup_reads_the_credential_store(memory_keyring):
    memory_keyring.set_password("edstem-mcp", "api-token", "stored")
    assert load_settings({}).token == "stored"


def test_defaults_to_us_region():
    s = load_settings({"ED_API_TOKEN": "abc"})
    assert s.api_base_url == "https://us.edstem.org/api"
    assert s.web_base_url == "https://edstem.org/us"
    assert s.current_courses == ()
    assert s.timezone is None


def test_region_and_overrides():
    s = load_settings(
        {
            "ED_API_TOKEN": " abc ",
            "ED_REGION": "AU",
            "ED_CURRENT_COURSES": "12345, CS 6795 ,",
            "ED_TIMEZONE": "Australia/Sydney",
        }
    )
    assert s.token == "abc"
    assert s.api_base_url == "https://au.edstem.org/api"
    assert s.current_courses == ("12345", "CS 6795")
    assert str(s.timezone) == "Australia/Sydney"


def test_base_url_override_wins():
    s = load_settings({"ED_API_TOKEN": "abc", "ED_API_BASE_URL": "http://localhost:9/api/"})
    assert s.api_base_url == "http://localhost:9/api"


def test_bad_timezone():
    with pytest.raises(ConfigError, match="IANA"):
        load_settings({"ED_API_TOKEN": "abc", "ED_TIMEZONE": "Mars/Olympus"})


def test_token_not_in_repr():
    assert "secret-token" not in repr(load_settings({"ED_API_TOKEN": "secret-token"}))


@pytest.mark.parametrize("ref", ["${ED_API_TOKEN}", "{env:ED_API_TOKEN}", "$ED_API_TOKEN", "%ED_API_TOKEN%"])
def test_unsubstituted_token_reference_is_explained(ref):
    with pytest.raises(ConfigError, match="did not substitute"):
        load_settings({"ED_API_TOKEN": ref})


def test_unsubstituted_optional_values_count_as_unset():
    s = load_settings(
        {
            "ED_API_TOKEN": "abc",
            "ED_REGION": "${user_config.ed_region}",
            "ED_CURRENT_COURSES": "${user_config.ed_current_courses}",
            "ED_TIMEZONE": "${user_config.ed_timezone}",
        }
    )
    assert s.region == "us"
    assert s.current_courses == ()
    assert s.timezone is None


def test_empty_optional_values_count_as_unset():
    s = load_settings({"ED_API_TOKEN": "abc", "ED_REGION": "", "ED_CURRENT_COURSES": "", "ED_TIMEZONE": ""})
    assert s.region == "us"
    assert s.timezone is None
