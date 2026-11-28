from datetime import datetime, timezone

import jwt
import pytest

from app.config.settings import JWTSettings
from app.utils.tokens import InvalidAccessTokenError, create_access_token, decode_access_token

TEST_SECRET = 'clave-ficticia-exclusiva-de-tokens-' + 'a' * 32
OTHER_SECRET = 'otra-clave-ficticia-de-tests-' + 'b' * 32


@pytest.fixture
def token_settings():
    return JWTSettings(_env_file=None, JWT_SECRET_KEY=TEST_SECRET,
                       JWT_ACCESS_TOKEN_MINUTES=30)


def payload(**changes):
    now = int(datetime.now(timezone.utc).timestamp())
    return {"sub": "42", "iat": now, "exp": now + 1800, **changes}


def signed(body, key=TEST_SECRET, algorithm='HS256'):
    return jwt.encode(body, key, algorithm=algorithm)


@pytest.mark.parametrize('user_id', [1, 42, 9223372036854775807])
def test_created_token_identifies_user_and_contains_only_required_claims(token_settings, user_id):
    token = create_access_token(user_id, settings=token_settings)
    assert decode_access_token(token, settings=token_settings) == user_id
    claims = jwt.decode(token, TEST_SECRET, algorithms=['HS256'])
    assert set(claims) == {'sub', 'iat', 'exp'}
    assert claims['sub'] == str(user_id)
    assert claims['exp'] - claims['iat'] == 1800
    assert jwt.get_unverified_header(token)['alg'] == 'HS256'
    assert TEST_SECRET not in token


def test_token_uses_configured_duration(token_settings):
    settings = JWTSettings(_env_file=None, JWT_SECRET_KEY=TEST_SECRET,
                           JWT_ACCESS_TOKEN_MINUTES=5)
    claims = jwt.decode(create_access_token(1, settings=settings), TEST_SECRET, algorithms=['HS256'])
    assert claims['exp'] - claims['iat'] == 300


@pytest.mark.parametrize('user_id', [0, -1, True, False, '1', 1.0, None, 9223372036854775808])
def test_creation_rejects_invalid_user_ids(token_settings, user_id):
    with pytest.raises(ValueError):
        create_access_token(user_id, settings=token_settings)


@pytest.mark.parametrize('token', ['', 'texto_invalido', 'a.b.c', None, 123, b'bytes'])
def test_decode_rejects_malformed_tokens(token_settings, token):
    with pytest.raises(InvalidAccessTokenError, match='Token de acceso no válido'):
        decode_access_token(token, settings=token_settings)


def test_other_key_is_rejected_without_disclosing_credentials(token_settings):
    token = signed(payload(), key=OTHER_SECRET)
    with pytest.raises(InvalidAccessTokenError) as error:
        decode_access_token(token, settings=token_settings)
    assert token not in str(error.value)
    assert TEST_SECRET not in str(error.value)
    assert OTHER_SECRET not in str(error.value)


def test_tampered_payload_is_rejected(token_settings):
    original = signed(payload())
    changed = signed(payload(sub='99'))
    header, _, signature = original.split('.')
    tampered = '.'.join([header, changed.split('.')[1], signature])
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(tampered, settings=token_settings)


@pytest.mark.parametrize('algorithm,key', [('HS384', TEST_SECRET), ('none', '')])
def test_other_algorithms_are_rejected(token_settings, algorithm, key):
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(payload(), key=key, algorithm=algorithm), settings=token_settings)


@pytest.mark.parametrize('claim', ['sub', 'iat', 'exp'])
def test_required_claim_cannot_be_missing(token_settings, claim):
    body = payload()
    del body[claim]
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(body), settings=token_settings)


@pytest.mark.parametrize('subject', ['', '0', '-1', '01', '+1', ' 1', '1 ', '1.5', '١', 'x', '9' * 100, '9223372036854775808', 42, True, None])
def test_subject_must_be_a_positive_bigint_string(token_settings, subject):
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(payload(sub=subject)), settings=token_settings)


def test_expired_token_is_rejected(token_settings):
    now = int(datetime.now(timezone.utc).timestamp())
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(payload(iat=now-1800, exp=now-1)), settings=token_settings)


def test_future_issued_token_is_rejected(token_settings):
    now = int(datetime.now(timezone.utc).timestamp())
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(payload(iat=now+3600, exp=now+5400)), settings=token_settings)


@pytest.mark.parametrize('claim,value', [
    ('iat', 'texto'), ('iat', True), ('iat', None),
    ('exp', 'texto'), ('exp', None),
])
def test_invalid_date_claims_are_rejected(token_settings, claim, value):
    with pytest.raises(InvalidAccessTokenError):
        decode_access_token(signed(payload(**{claim: value})), settings=token_settings)


def test_numeric_strings_and_fractional_dates_are_rejected(token_settings):
    now = int(datetime.now(timezone.utc).timestamp())
    for changes in [{'iat': str(now)}, {'iat': now-0.5}, {'exp': str(now+1800)}, {'exp': now+1800.5}]:
        with pytest.raises(InvalidAccessTokenError):
            decode_access_token(signed(payload(**changes)), settings=token_settings)
