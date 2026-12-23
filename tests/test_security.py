import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    TokenInvalidationError,
    create_access_token,
    decode_access_token,
    get_password_hash,
    verify_password,
)
from app.schemas.security import TokenPayload

TEST_SECRET_KEY = "test-secret-key-at-least-32-bytes-long"

# =========== password hashing and verification tests==============

def test_password_hashing() -> None:
    plaintext = "TopSecretPass1!2@3#"
    hashed = get_password_hash(plaintext)

    assert hashed != plaintext
    assert isinstance(hashed, str)
    assert len(hashed) > 0

def test_verify_correct_password() -> None:
    plaintext = "TopSecretPass1!2@3#"
    hashed = get_password_hash(plaintext)

    assert verify_password(plaintext, hashed) is True

def test_verify_incorrect_password() -> None:
    hashed = get_password_hash("SuperSecretPass123!")

    assert verify_password("WrongPass123", hashed) is False

def test_unique_password_salts() -> None:
    plaintext = "TopSecretPass123!"
    hashed_A = get_password_hash(plaintext)
    hashed_B = get_password_hash(plaintext)

    assert hashed_A != hashed_B
    assert verify_password(plaintext, hashed_A) is True
    assert verify_password(plaintext, hashed_B) is True

# ============= JWT creation and Decoding Tests=================

def test_create_and_decode_access_token() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id=user_id, secret_key=TEST_SECRET_KEY)

    payload = decode_access_token(token=token, secret_key=TEST_SECRET_KEY)

    assert payload.sub == user_id
    assert isinstance(payload.sub, uuid.UUID)
    assert payload.type == "access"

def test_decode_expired_token_raises_error() -> None:
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    expired_payload = TokenPayload(
        sub=user_id,
        type="access",
        iat=int((now - timedelta(hours=2)).timestamp()),
        exp=int((now - timedelta(hours=1)).timestamp()),
    )
    expired_token = jwt.encode(
        expired_payload.model_dump(mode="json"),
        TEST_SECRET_KEY,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=expired_token, secret_key=TEST_SECRET_KEY)

def test_decode_token_with_wrong_secret_raises_error() -> None:
    user_id = uuid.uuid4()
    token = create_access_token(user_id=user_id, secret_key=TEST_SECRET_KEY)

    with pytest.raises(TokenInvalidationError):
        decode_access_token(
            token=token,
            secret_key="completely-different-wrong-secret-key-32b",
        )

def test_decode_malformed_token_raises_error() -> None:
    with pytest.raises(TokenInvalidationError):
        decode_access_token(
            token="not.a.valid.jwt.token",
            secret_key=TEST_SECRET_KEY,
        )

def test_decode_refresh_token_as_access_token_raises_error() -> None:
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    refresh_payload = TokenPayload(
        sub=user_id,
        type="refresh",
        iat=int(now.timestamp()),
        exp=int((now + timedelta(days=7)).timestamp()),
    )
    refresh_token = jwt.encode(
        refresh_payload.model_dump(mode="json"),
        TEST_SECRET_KEY,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=refresh_token, secret_key=TEST_SECRET_KEY)

@pytest.mark.parametrize("missing_claim", ["sub", "type", "iat", "exp"])
def test_decode_token_missing_required_claim_raises_error(missing_claim: str) -> None:
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    payload = TokenPayload(
        sub=user_id,
        type="access",
        iat=int(now.timestamp()),
        exp=int((now + timedelta(minutes=30)).timestamp()),
    )

    payload_dict = payload.model_dump(mode="json")
    del payload_dict[missing_claim]

    incomplete_token = jwt.encode(
        payload_dict,
        TEST_SECRET_KEY,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=incomplete_token, secret_key=TEST_SECRET_KEY)

def test_decode_future_token_raises_error() -> None:
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    future_payload = TokenPayload(
        sub=user_id,
        type="access",
        iat=int((now + timedelta(hours=1)).timestamp()),
        exp=int((now + timedelta(hours=2)).timestamp()),
    )

    future_token = jwt.encode(
        future_payload.model_dump(mode="json"),
        TEST_SECRET_KEY,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=future_token, secret_key=TEST_SECRET_KEY)

def test_decode_token_with_invalid_subject_raises_error() -> None:
    now = datetime.now(UTC)
    invalid_sub_payload = {
        "sub": "1234e567-d89",
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=30)).timestamp()),
    }
    invalid_sub_token = jwt.encode(
        invalid_sub_payload,
        TEST_SECRET_KEY,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=invalid_sub_token, secret_key=TEST_SECRET_KEY)

def test_tampered_token() -> None:
    user_id = uuid.uuid4()
    untampered_token = create_access_token(user_id=user_id, secret_key=TEST_SECRET_KEY)

    header, _, signature = untampered_token.split(".")

    tampered_claims = {
        "sub": "00000-000-4000",
        "exp": 999999
    }
    tampered_payload = base64.urlsafe_b64encode(
        json.dumps(tampered_claims).encode()
    ).rstrip(b"=").decode()

    tampered_token = f"{header}.{tampered_payload}.{signature}"

    with pytest.raises(TokenInvalidationError):
        decode_access_token(token=tampered_token, secret_key=TEST_SECRET_KEY)
