import keyring
import pytest
from keyring.backends import fail

from edstem_mcp import token_store


def test_set_get_delete(memory_keyring):
    assert token_store.get_token() is None
    token_store.set_token("abc123")
    assert token_store.get_token() == "abc123"
    assert memory_keyring.store == {("edstem-mcp", "api-token"): "abc123"}
    assert token_store.delete_token() is True
    assert token_store.get_token() is None
    assert token_store.delete_token() is False


def test_set_replaces_previous_token():
    token_store.set_token("old")
    token_store.set_token("new")
    assert token_store.get_token() == "new"


def test_blank_stored_value_counts_as_missing():
    token_store.set_token("   ")
    assert token_store.get_token() is None


@pytest.fixture
def no_keyring():
    keyring.set_keyring(fail.Keyring())


def test_no_keyring_reads_as_missing(no_keyring):
    assert token_store.get_token() is None


def test_no_keyring_set_explains_env_var(no_keyring):
    with pytest.raises(token_store.TokenStoreError, match="ED_API_TOKEN"):
        token_store.set_token("abc")
