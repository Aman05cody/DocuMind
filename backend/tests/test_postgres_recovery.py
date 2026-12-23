"""Targeted fault injection for the production Neon connection recovery path."""
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
import pytest
from psycopg_pool import ConnectionPool, PoolTimeout
from app.accounts import AccountError
from app.postgres_store import Database, HostedAccounts, retryable_db_error


def test_pool_config_has_checkout_check():
    db=Database("postgresql://localhost/db?sslmode=require", allow_local=True)
    try:
        assert db.pool._check == ConnectionPool.check_connection
        assert db.pool.min_size == 0
        assert db.pool.max_size == 3
    finally:
        db.close()


@pytest.mark.parametrize("fault", [psycopg.OperationalError("connection lost"), PoolTimeout("pool exhausted")])
def test_retry_once_and_only_once(monkeypatch, fault):
    monkeypatch.setattr("app.postgres_store.time.sleep", lambda _: None)
    calls=[]
    class Pool:
        @contextmanager
        def connection(self, timeout):
            calls.append(timeout)
            if len(calls)==1: raise fault
            yield SimpleNamespace(execute=lambda sql: None)
    db=object.__new__(Database);db.pool=Pool()
    assert db.auth_transaction("test", lambda c: 42)==42
    assert calls==[12,12]
    calls.clear()
    class BadPool:
        @contextmanager
        def connection(self, timeout):
            calls.append(timeout)
            raise fault
            yield
    db.pool=BadPool()
    with pytest.raises(type(fault)): db.auth_transaction("test", lambda c: 42)
    assert calls==[12,12]


def test_non_transient_errors_do_not_retry(monkeypatch):
    calls=[]
    class Pool:
        @contextmanager
        def connection(self, timeout):
            calls.append(timeout)
            raise psycopg.errors.InsufficientPrivilege("denied")
            yield
    db=object.__new__(Database);db.pool=Pool()
    with pytest.raises(psycopg.errors.InsufficientPrivilege): db.auth_transaction("test", lambda c: 42)
    assert len(calls)==1
    assert not retryable_db_error(psycopg.errors.UniqueViolation("duplicate"))
    assert not retryable_db_error(psycopg.errors.InvalidPassword("incorrect"))


def test_signup_lost_commit_acknowledgement_and_duplicate(monkeypatch):
    monkeypatch.setattr("app.postgres_store.time.sleep", lambda _: None)
    inserted={}
    attempts=[]
    class Connection:
        def execute(self, sql, args=()):
            row=None
            if sql.startswith("SELECT id FROM dm_users WHERE email"):
                if args[0] in inserted: row={"id":inserted[args[0]]}
            elif sql.startswith("SELECT count"):
                row={"n":len(inserted)}
            elif sql.startswith("INSERT INTO dm_users"):
                owner,email,*_=args
                assert email not in inserted
                inserted[email]=owner;row={"id":owner}
            return SimpleNamespace(fetchone=lambda:row)
    class Pool:
        @contextmanager
        def connection(self, timeout):
            attempts.append(timeout)
            yield Connection()
            if len(attempts)==1: raise psycopg.OperationalError("commit acknowledgement lost")
    db=object.__new__(Database);db.pool=Pool()
    account=HostedAccounts(db)
    email="synthetic-recovery@example.invalid"
    owner=account.signup(email,"a synthetic password 123")
    assert inserted=={email:owner}
    assert len(attempts)==2
    with pytest.raises(AccountError,match="try signing in"):
        account.signup(email.upper(),"different synthetic password")
    assert len(inserted)==1


def test_login_lost_commit_acknowledgement_reuses_session(monkeypatch):
    from app.accounts import Accounts
    monkeypatch.setattr("app.postgres_store.time.sleep", lambda _: None)
    salt=b"x"*16; password="synthetic password 123"; sessions={}
    owner="synthetic-owner"; attempts=[]
    class Connection:
        def execute(self,sql,args=()):
            row=None
            if sql.startswith("SELECT id,salt,password_hash"):
                row={"id":owner,"salt":salt,"password_hash":Accounts.password_hash(password,salt)}
            elif sql.startswith("SELECT id FROM dm_users"):
                row={"id":owner}
            elif sql.startswith("SELECT 1 FROM dm_sessions") and args[0] in sessions:
                row={"ok":1}
            elif sql.startswith("INSERT INTO dm_sessions"):
                digest,user_id,expiry=args
                assert digest not in sessions
                sessions[digest]=user_id
            return SimpleNamespace(fetchone=lambda:row)
    class Pool:
        @contextmanager
        def connection(self,timeout):
            attempts.append(timeout)
            yield Connection()
            if len(attempts)==2: raise psycopg.OperationalError("commit acknowledgement lost")
    db=object.__new__(Database);db.pool=Pool()
    token=HostedAccounts(db).login("synthetic@example.invalid",password)
    assert sessions=={Accounts.digest(token):owner}
    assert len(attempts)==3
