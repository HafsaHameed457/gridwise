from gridwise.identity.api_keys import generate_api_key, hash_api_key


def test_generate_api_key_shape() -> None:
    plaintext, prefix, key_hash = generate_api_key()

    assert plaintext.startswith("gw_")
    assert prefix == plaintext[:12]
    assert key_hash == hash_api_key(plaintext)
    assert len(key_hash) == 64


def test_generated_keys_are_unique() -> None:
    assert generate_api_key()[0] != generate_api_key()[0]


def test_hash_is_deterministic() -> None:
    assert hash_api_key("gw_example") == hash_api_key("gw_example")
