from app.core.security import create_access_token, decode_access_token, hash_password, verify_password

def test_password_hash_roundtrip():
    hashed = hash_password("correct-horse-battery")
    assert hashed != "correct-horse-battery"
    assert verify_password("correct-horse-battery", hashed)

def test_token_roundtrip():
    token = create_access_token("123")
    assert decode_access_token(token) == "123"

