import hashlib
import hmac
import secrets


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{key.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, key = stored.split(":")
    new = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(new.hex(), key)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(conn, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute(
        "insert into tokens values (%s, %s, now() + interval '7 days')",
        (_digest(token), user_id),
    )
    return token


def user_for_token(conn, token: str) -> dict | None:
    return conn.execute(
        "select u.* from users u join tokens t on t.user_id = u.id "
        "where t.token_hash = %s and t.expires_at > now()",
        (_digest(token),),
    ).fetchone()
