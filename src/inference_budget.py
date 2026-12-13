"""Local SQLite ledger and shared CAS reservation contract; no cloud calls.

One canonical ledger per authorization is required. This local adapter does not
coordinate cloud flows, copied databases, separate devices or network shares.
Reservations count as consumed even if a process crashes before making a call.
No reset, release, retry or limit-increase operation is provided.
The shared contract requires a separately verified durable adapter; it is not
itself a deployed Power Automate budget guard.
"""
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
from copy import deepcopy
import sqlite3
import uuid

from poc_contract import source_readiness, source_version_readiness


class BudgetBlocked(Exception):
    """Predefined reason only; do not attach request content or credentials."""


def shared_budget_document(authorization):
    """Prepare only. Persist once in a separately authorized canonical store.

    Never call this when loading a missing/corrupt ledger: that would reset the
    budget. A shared adapter must offer atomic compare-and-swap and never retry
    an uncertain write. No cloud adapter or automatic initialization is implied.
    """
    if not isinstance(authorization, str) or not authorization.strip():
        raise ValueError('authorization_reference_required')
    return {'version': 1, 'authorization': authorization,
            'limits': {'di': 5, 'gpt': 5}, 'attempts': []}


def reserve_shared_source(store, authorization, case, file_id, content, service,
                          *, completion_tokens=None, completed_sources=()):
    """Source check then one atomic shared reservation; does not call inference.

    store.read() -> (opaque_version, document); store.compare_exchange(version,
    document) -> True only on durable success, False on a definite conflict.
    Any exception/uncertain result blocks inference, with no automatic retry.
    The deployed caller must use one canonical store and disable API retries.
    A copied document or an ordinary read/write adapter is not a shared guard.
    """
    ready = source_readiness(case, file_id, content, completed_sources=completed_sources)
    if not ready['ready']:
        raise BudgetBlocked(ready['reason'])
    return _reserve_shared(store, authorization, case['RecordId'],
                           {'source_sha256':ready['source_sha256'],'source_file_id':file_id},
                           service, completion_tokens)


def reserve_shared_version_source(store, authorization, case, receipt, before,
                                  content, after, service, *, completion_tokens=None):
    """Native-version alternative; authoritative receipt/reads are mandatory.

    Does not claim SHA integrity. This method requires an explicit deployment
    decision to use version continuity; the existing digest path is unchanged.
    """
    ready=source_version_readiness(case,receipt,before,content,after)
    if not ready['ready']:
        raise BudgetBlocked(ready['reason'])
    return _reserve_shared(store,authorization,case['RecordId'],
                           {'source_file_id':ready['source_file_id'],'source_etag':ready['source_etag']},
                           service,completion_tokens)


def _reserve_shared(store, authorization, case_id, source, service, completion_tokens):
    if service not in ('di', 'gpt'):
        raise ValueError('unsupported_service')
    if service == 'gpt':
        if type(completion_tokens) is not int or not 1 <= completion_tokens <= 1024:
            raise BudgetBlocked('completion_token_cap_invalid')
    elif completion_tokens is not None:
        raise ValueError('di_completion_tokens_not_applicable')
    try:
        version, document = store.read()
        document = deepcopy(document)
    except Exception:
        raise BudgetBlocked('shared_ledger_unavailable') from None
    if (version is None or not isinstance(document, dict)
            or type(document.get('version')) is not int or document['version'] != 1
            or document.get('limits') != {'di': 5, 'gpt': 5}
            or not isinstance(document.get('attempts'), list)):
        raise BudgetBlocked('shared_ledger_invalid')
    if not isinstance(authorization, str) or not authorization.strip() or document.get('authorization') != authorization:
        raise BudgetBlocked('authorization_mismatch')
    attempts = document['attempts']
    keys = set()
    for attempt in attempts:
        if (not isinstance(attempt, dict) or attempt.get('service') not in ('di', 'gpt')
                or not isinstance(attempt.get('case_id'), str) or not attempt['case_id'].strip()
                or not isinstance(attempt.get('reservation_id'), str) or not attempt['reservation_id']
                or (attempt['service'] == 'gpt' and (type(attempt.get('completion_tokens')) is not int
                    or not 1 <= attempt['completion_tokens'] <= 1024))
                or (attempt['service'] == 'di' and attempt.get('completion_tokens') is not None)):
            raise BudgetBlocked('shared_ledger_invalid')
        key = (attempt['case_id'], attempt['service'])
        if key in keys:
            raise BudgetBlocked('shared_ledger_invalid')
        keys.add(key)
    counts = {s: sum(a['service'] == s for a in attempts) for s in ('di', 'gpt')}
    if any(n > 5 for n in counts.values()):
        raise BudgetBlocked('shared_ledger_invalid')
    if (case_id, service) in keys:
        raise BudgetBlocked('case_service_attempt_consumed')
    if counts[service] >= 5:
        raise BudgetBlocked('service_attempt_budget_exhausted')
    reservation = {'case_id': case_id, 'service': service, **source,
                   'completion_tokens': completion_tokens, 'reservation_id': str(uuid.uuid4()),
                   'reserved_utc': datetime.now(timezone.utc).isoformat()}
    attempts.append(reservation)
    try:
        committed = store.compare_exchange(version, document)
    except Exception:
        raise BudgetBlocked('shared_reservation_uncertain_inspect_before_retry') from None
    if committed is False:
        raise BudgetBlocked('shared_reservation_conflict_no_retry')
    if committed is not True:
        raise BudgetBlocked('shared_reservation_uncertain_inspect_before_retry')
    return {**reservation, 'reserved': True, 'attempt_number': counts[service] + 1,
            'inference_calls': 0}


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
