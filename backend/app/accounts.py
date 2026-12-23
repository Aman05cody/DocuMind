"""Local-only accounts. Passwords are scrypt hashes; only hashed session IDs persist."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
import os

SESSION_SECONDS = 12 * 3600

class AccountError(Exception):
    pass

class Accounts:
    def __init__(self, path):
        self.path = Path(path)
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        with closing(self.connect()) as c, c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL,
                salt BLOB NOT NULL, password_hash BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(digest BLOB PRIMARY KEY, user_id TEXT NOT NULL
                REFERENCES users(id) ON DELETE CASCADE, expires REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS sessions_owner ON sessions(user_id);""")

    def connect(self):
        c = sqlite3.connect(self.path, timeout=5)
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA secure_delete=ON")
        return c

    @staticmethod
    def password_hash(password, salt):
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=64*1024**2)

    @staticmethod
    def email(value):
        value = value.strip().lower()
        if len(value)>254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",value):
            raise AccountError("Enter a valid email address")
        return value

    def signup(self, email, password):
        email = self.email(email)
        if not 12 <= len(password) <= 128:
            raise AccountError("Use a password of 12–128 characters")
        salt = secrets.token_bytes(16)
        digest = self.password_hash(password,salt)
        owner = str(uuid.uuid4())
        try:
            with closing(self.connect()) as c,c:
                c.execute("BEGIN IMMEDIATE")
                if c.execute("SELECT count(*) FROM users").fetchone()[0] >= 20:
                    raise AccountError("Local account capacity reached")
                c.execute("INSERT INTO users VALUES(?,?,?,?)",(owner,email,salt,digest))
        except sqlite3.IntegrityError:
            raise AccountError("Unable to create account; try signing in") from None
        return owner

    def login(self,email,password):
        email=self.email(email)
        if not 1 <= len(password) <= 128:
            raise AccountError("Invalid credentials")
        with closing(self.connect()) as c,c:
            row=c.execute("SELECT id,salt,password_hash FROM users WHERE email=?",(email,)).fetchone()
            salt=row[1] if row else b"\0"*16
            digest=self.password_hash(password,salt)
            if not row or not hmac.compare_digest(digest,row[2]):
                raise AccountError("Invalid credentials")
            token=secrets.token_urlsafe(32)
            now=time.time()
            c.execute("DELETE FROM sessions WHERE expires<=?",(now,))
            c.execute("DELETE FROM sessions WHERE user_id=? AND digest NOT IN (SELECT digest FROM sessions WHERE user_id=? ORDER BY expires DESC LIMIT 4)",(row[0],row[0]))
            c.execute("INSERT INTO sessions VALUES(?,?,?)",(self.digest(token),row[0],now+SESSION_SECONDS))
        return token

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).digest()

    def verify(self,token):
        with closing(self.connect()) as c:
            row=c.execute("SELECT user_id FROM sessions WHERE digest=? AND expires>?",(self.digest(token),time.time())).fetchone()
        if not row:
            raise AccountError("Invalid or expired session")
        return row[0]

    def logout(self,token):
        with closing(self.connect()) as c,c:
            c.execute("DELETE FROM sessions WHERE digest=?",(self.digest(token),))
