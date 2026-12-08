"""Local SQLite attempt ledger; no cloud calls or implicit budget creation.

One canonical ledger per authorization is required. This local adapter does not
coordinate cloud flows, copied databases, separate devices or network shares.
Reservations count as consumed even if a process crashes before making a call.
No reset, release, retry or limit-increase operation is provided.
"""
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
import sqlite3

from poc_contract import source_readiness


class BudgetBlocked(Exception):
    """Predefined reason only; do not attach request content or credentials."""


def reserve_verified_source(path, authorization, case, file_id, content, service,
                            *, completion_tokens=None, completed_sources=()):
    """Join source readiness to atomic local reservation, without inference."""
    ready = source_readiness(case, file_id, content, completed_sources=completed_sources)
    if not ready['ready']:
        raise BudgetBlocked(ready['reason'])
    receipt = reserve_attempt(path, authorization, case['RecordId'], service,
                              completion_tokens=completion_tokens)
    return {**receipt, 'source_sha256': ready['source_sha256']}


def create_ledger(path, authorization):
    """Explicit preparation only; cannot overwrite an existing ledger.

    Creating a file is not authorization for inference. The caller must bind
    this canonical local path to the relevant approved run before using it.
    """
    if not isinstance(authorization, str) or not authorization.strip():
        raise ValueError('authorization_reference_required')
    path = Path(path)
    with path.open('xb'):
        pass
    # A failed initialization leaves a file that cannot silently be recreated.
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript('''
            CREATE TABLE authorization (id INTEGER PRIMARY KEY CHECK(id=1), reference TEXT NOT NULL);
            CREATE TABLE attempts (
                case_id TEXT NOT NULL, service TEXT NOT NULL CHECK(service IN ('di','gpt')),
                completion_tokens INTEGER, reserved_utc TEXT NOT NULL,
                PRIMARY KEY(case_id, service));
        ''')
        connection.execute('INSERT INTO authorization VALUES (1, ?)', (authorization,))


def reserve_attempt(path, authorization, case_id, service, *, completion_tokens=None):
    """Atomically reserve one of five attempts per service; never make a call.

    Same case/service is never retried, including after uncertain outcomes.
    GPT reservations must explicitly request 1..1024 completion tokens. A live
    caller must enforce that cap and disable HTTP/connector retries separately.
    """
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError('case_identity_required')
    if service not in ('di', 'gpt'):
        raise ValueError('unsupported_service')
    if service == 'gpt':
        if type(completion_tokens) is not int or not 1 <= completion_tokens <= 1024:
            raise BudgetBlocked('completion_token_cap_invalid')
    elif completion_tokens is not None:
        raise ValueError('di_completion_tokens_not_applicable')
    # mode=rw is critical: a missing/renamed database must not create a new budget.
    uri = Path(path).resolve().as_uri() + '?mode=rw'
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as connection, connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT reference FROM authorization WHERE id=1').fetchone()
            if row != (authorization,):
                raise BudgetBlocked('authorization_mismatch')
            if connection.execute('SELECT 1 FROM attempts WHERE case_id=? AND service=?',
                                  (case_id, service)).fetchone():
                raise BudgetBlocked('case_service_attempt_consumed')
            used = connection.execute('SELECT COUNT(*) FROM attempts WHERE service=?',
                                      (service,)).fetchone()[0]
            if used >= 5:
                raise BudgetBlocked('service_attempt_budget_exhausted')
            stamp = datetime.now(timezone.utc).isoformat()
            connection.execute('INSERT INTO attempts VALUES (?,?,?,?)',
                               (case_id, service, completion_tokens, stamp))
            # Context exit commits before the caller can submit a request.
        return {'reserved': True, 'service': service, 'attempt_number': used + 1,
                'completion_tokens': completion_tokens, 'reserved_utc': stamp,
                'inference_calls': 0}
    except sqlite3.Error:
        raise BudgetBlocked('ledger_unavailable_or_invalid') from None
