import pytest

from app.utils.passwords import hash_password, verify_password


def test_argon2id_hash_is_salted_and_verifiable():
    password = 'Una clave ficticia larga para tests'
    first, second = hash_password(password), hash_password(password)
    assert first.startswith('$argon2id$') and second.startswith('$argon2id$')
    assert first != second
    assert password not in first
    assert verify_password(password, first)
    assert verify_password(password, second)
    assert not verify_password('Otra contraseña ficticia', first)


@pytest.mark.parametrize('password', ['x' * 15, 'x' * 128, '  Frase con espacios y acentos áé  '])
def test_password_boundaries_and_exact_text(password):
    hashed = hash_password(password)
    assert verify_password(password, hashed)
    assert not verify_password(password + 'x', hashed)
    if password != password.strip():
        assert not verify_password(password.strip(), hashed)


@pytest.mark.parametrize('password', ['', 'x' * 14, 'x' * 129, ' ' * 15, 'a' * 15 + '\x00', None, 123])
def test_invalid_password_rejected_without_echoing_value(password):
    with pytest.raises(ValueError) as error:
        hash_password(password)
    if isinstance(password, str) and len(password) >= 14 and password.strip():
        assert password not in str(error.value)


@pytest.mark.parametrize('hashed', ['', 'hash_ficticio', '$argon2id$invalido', None])
def test_invalid_hash_verification_returns_false(hashed):
    assert not verify_password('Una clave ficticia larga', hashed)


@pytest.mark.parametrize('password', ['', 'x' * 129, None, 123])
def test_invalid_verification_input_returns_false(password):
    assert not verify_password(password, '$argon2id$invalido')
