"""
Authentication and Role-Based Access Control (RBAC) Service.
Task: DKMH-5 (US1), DKMH-14 (Sprint 1)
Author: Trần Duy (tranduy123-hue)
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


DEFAULT_TOKEN_SECRET = os.environ.get("CRMS_SECRET_KEY") or "crms-local-dev-secret-key"


class AuthenticationError(Exception):
    """Base exception for authentication failures."""
    pass


class UserNotFoundError(AuthenticationError):
    """Raised when the username is not found in the database."""
    pass


class InvalidCredentialsError(AuthenticationError):
    """Raised when the provided password is incorrect."""
    pass


class AccountLockedError(AuthenticationError):
    """Raised when an account is temporarily locked due to repeated failed logins."""
    pass


class InvalidTokenError(AuthenticationError):
    """Raised when a session/Bearer token is missing, malformed, tampered, or expired."""
    pass


class UserAlreadyExistsError(Exception):
    """Raised when attempting to register a username that already exists."""
    pass


class AuthorizationError(Exception):
    """Raised when a user attempts an action outside their granted role."""
    pass


def hash_password(password: str, iterations: int = 100_000) -> str:
    """
    Hash a password securely using PBKDF2 with SHA-256 and a random cryptographic salt.
    Format returned: salt_hex$hash_hex
    """
    if not password:
        raise ValueError("Password cannot be empty")
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        'sha256',
        password.encode('utf-8'),
        salt.encode('utf-8'),
        iterations
    )
    return f"{salt}${key.hex()}"


def verify_password(password: str, stored_hash: str, iterations: int = 100_000) -> bool:
    """
    Verify password against stored salt$hash using constant-time comparison.
    """
    if not password or not stored_hash or '$' not in stored_hash:
        return False
    try:
        salt, expected_hash = stored_hash.split('$', 1)
        actual_hash = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt.encode('utf-8'),
            iterations
        ).hex()
        return hmac.compare_digest(actual_hash, expected_hash)
    except Exception:
        return False


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def issue_token(
    user: Dict[str, Any],
    secret_key: str = DEFAULT_TOKEN_SECRET,
    ttl_seconds: int = 3600,
) -> str:
    """Issue a signed HMAC-SHA256 stateless Bearer token containing user identity & role."""
    now = int(datetime.now(timezone.utc).timestamp())
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload_data = {
        "sub": user["id"],
        "username": user["username"],
        "role": user["role"],
        "student_code": user.get("student_code"),
        "iat": now,
        "exp": now + ttl_seconds,
    }
    payload = _b64url_encode(json.dumps(payload_data, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(signature)}"


def verify_token(token: str, secret_key: str = DEFAULT_TOKEN_SECRET) -> Dict[str, Any]:
    """Verify HMAC-SHA256 Bearer token signature and expiration, returning payload claims."""
    if not token or token.count(".") != 2:
        raise InvalidTokenError("Malformed authentication token")
    header_b64, payload_b64, sig_b64 = token.split(".", 2)
    try:
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(sig_b64, _b64url_encode(expected_sig)):
            raise InvalidTokenError("Invalid token signature")
        claims = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except InvalidTokenError:
        raise
    except Exception as exc:
        raise InvalidTokenError("Could not decode authentication token") from exc

    now = int(datetime.now(timezone.utc).timestamp())
    if not isinstance(claims, dict) or type(claims.get("sub")) is not int:
        raise InvalidTokenError("Invalid token subject")
    exp = claims.get("exp")
    if not isinstance(exp, int) or now >= exp:
        raise InvalidTokenError("Authentication token has expired")
    return claims


class AuthService:
    """
    Service handling user registration, credential authentication, account lockout,
    signed session tokens, and RBAC authorization.
    """

    ALLOWED_ROLES = {"STUDENT", "ADMIN", "ACADEMIC_AFFAIR"}
    DEFAULT_MAX_FAILED_ATTEMPTS = 5
    DEFAULT_LOCKOUT_SECONDS = 900

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.init_auth_table()

    def init_auth_table(self) -> None:
        """Create users table if it does not exist and ensure unified auth/lockout columns exist."""
        cursor = self.conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('STUDENT', 'ADMIN', 'ACADEMIC_AFFAIR')),
                full_name TEXT NOT NULL DEFAULT '',
                student_code TEXT,
                student_id INTEGER UNIQUE,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)
        existing_cols = {
            row[1] for row in cursor.execute("PRAGMA table_info(users)").fetchall()
        }
        migrations = (
            ("full_name", "ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''"),
            ("student_code", "ALTER TABLE users ADD COLUMN student_code TEXT"),
            ("student_id", "ALTER TABLE users ADD COLUMN student_id INTEGER"),
            ("is_active", "ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1"),
            ("failed_attempts", "ALTER TABLE users ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0"),
            ("locked_until", "ALTER TABLE users ADD COLUMN locked_until TEXT"),
            ("created_at", "ALTER TABLE users ADD COLUMN created_at DATETIME"),
        )
        for col, ddl in migrations:
            if col not in existing_cols:
                cursor.execute(ddl)
        self.conn.commit()

    def register_user(
        self,
        username: str,
        password: str,
        role: str,
        full_name: str,
        student_code: Optional[str] = None,
        student_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Register a new user account with hashed password.
        """
        username = username.strip().lower()
        if not username:
            raise ValueError("Username cannot be empty")
        if role not in self.ALLOWED_ROLES:
            raise ValueError(f"Invalid role: {role}. Allowed: {self.ALLOWED_ROLES}")

        pwd_hash = hash_password(password)
        cursor = self.conn.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO users (username, password_hash, role, full_name, student_code, student_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username, pwd_hash, role, full_name, student_code, student_id)
            )
            self.conn.commit()
            user_id = cursor.lastrowid
            return {
                "id": user_id,
                "username": username,
                "role": role,
                "full_name": full_name,
                "student_code": student_code
            }
        except sqlite3.IntegrityError:
            raise UserAlreadyExistsError(f"Username '{username}' already exists")

    def authenticate(
        self,
        username: str,
        password: str,
        max_failed_attempts: int = DEFAULT_MAX_FAILED_ATTEMPTS,
        lockout_seconds: int = DEFAULT_LOCKOUT_SECONDS,
    ) -> Dict[str, Any]:
        """
        Authenticate user credentials with temporary lockout after repeated failures,
        and return sanitized user profile.
        """
        username = username.strip().lower()
        credentials = self.conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ? AND is_active = 1",
            (username,),
        ).fetchone()
        if not credentials:
            raise UserNotFoundError("Account unavailable")
        user_id, stored_hash = credentials
        # Hashing is expensive. Recheck the account after acquiring the write lock.
        valid = verify_password(password, stored_hash)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                """SELECT failed_attempts, locked_until FROM users
                   WHERE id = ? AND username = ? AND password_hash = ? AND is_active = 1""",
                (user_id, username, stored_hash),
            ).fetchone()
            if not row:
                raise InvalidCredentialsError("Account changed")
            attempts, locked_until = row
            now = datetime.now(timezone.utc)
            if locked_until:
                if now < datetime.fromisoformat(locked_until):
                    raise AccountLockedError("Account temporarily locked")
                attempts = 0

            attempts = 0 if valid else attempts + 1
            expires = None
            if attempts >= max_failed_attempts:
                expires = (now + timedelta(seconds=lockout_seconds)).isoformat()
            self.conn.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                (attempts, expires, user_id),
            )
            if valid:
                return self.get_user_by_id(user_id)

        # Raise only after committing the failed attempt, including the lockout.
        if expires:
            raise AccountLockedError(f"Account temporarily locked until {expires}")
        raise InvalidCredentialsError("Incorrect password provided")

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Fetch sanitized user profile by numeric ID, or None if not found."""
        row = self.conn.execute(
            """SELECT id, username, role, full_name, student_code, student_id FROM users
               WHERE id = ? AND is_active = 1
               AND (locked_until IS NULL OR julianday(locked_until) <= julianday('now'))""",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "username": row[1],
            "role": row[2],
            "full_name": row[3],
            "student_code": row[4],
            "student_id": row[5],
        }

    @staticmethod
    def authorize(user: Dict[str, Any], allowed_roles: List[str]) -> bool:
        """
        Check whether the authenticated user has permission to access the resource.
        """
        user_role = user.get("role")
        if user_role not in allowed_roles:
            raise AuthorizationError(
                f"Permission denied. Role '{user_role}' cannot access this resource. Allowed: {allowed_roles}"
            )
        return True


def get_user_from_token(token: str, conn: sqlite3.Connection) -> Dict[str, Any]:
    """Resolve a signed session against the current account and its trusted student link."""
    claims = verify_token(token)
    user = AuthService(conn).get_user_by_id(claims["sub"])
    if not user or user["username"] != claims.get("username"):
        raise InvalidTokenError("Tài khoản không còn hiệu lực")
    if user["role"] == "STUDENT":
        if user["student_id"] is not None:
            row = conn.execute("SELECT id, student_code FROM students WHERE id = ?",
                               (user["student_id"],)).fetchone()
        else:
            # Older accounts stored only the code. Ambiguous or claimed links fail closed.
            row = conn.execute(
                """SELECT id, student_code FROM students s WHERE student_code = ?
                   AND NOT EXISTS (
                       SELECT 1 FROM users u WHERE u.id <> ?
                       AND (u.student_id = s.id OR u.student_code = s.student_code)
                   )""",
                (user["student_code"], user["id"]),
            ).fetchone()
        user["student_id"] = row[0] if row else None
        user["student_code"] = row[1] if row else user["student_code"]
    return user
