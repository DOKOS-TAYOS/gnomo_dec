"""Development-only pointer executor; native writes stay disabled.

Only a separately trusted host may construct a session. This module is not
an OS permission boundary, an assistant tool, or a supported CLI.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from ctypes import wintypes
from pathlib import Path
from typing import Any

from .manual_recovery import (
    MAX_PROPOSAL_BYTES, Intent, RecordError, REVIEW_SECONDS,
    _interactive_read_consent, _require_terminal, _validate_alias,
    inspect, parse_proposal, prepare, read_record,
)
from .windows_settings import LOAD_LIBRARY_SEARCH_SYSTEM32, SettingError, read_speed, validate_speed

# Developer release gate, not security isolation. Never set from user input.
_NATIVE_WRITES_ENABLED = False
SPI_SETMOUSESPEED = 0x0071
SPIF_UPDATEINIFILE = 0x0001
SPIF_SENDCHANGE = 0x0002


def _write_speed(desired: int) -> None:
    """Fixed native operation; no caller-selected API, flags or command."""
    if not _NATIVE_WRITES_ENABLED:
        raise SettingError("Native mutation pilot is not released")
    desired = validate_speed(desired)
    if sys.platform != "win32":
        raise SettingError("Windows is required")
    try:
        library = ctypes.WinDLL("user32.dll", use_last_error=True,
                               winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
        change = library.SystemParametersInfoW
        change.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.LPVOID, wintypes.UINT]
        change.restype = wintypes.BOOL
        # SPI_SETMOUSESPEED takes the integer value in pvParam, not its address.
        if not change(SPI_SETMOUSESPEED, 0, ctypes.c_void_p(desired),
                      SPIF_UPDATEINIFILE | SPIF_SENDCHANGE):
            raise SettingError("Windows did not confirm the pointer-speed write")
    except OSError:
        raise SettingError("Windows pointer-speed write unavailable") from None


@dataclass(frozen=True)
class Scope:
    """One trusted host-approved bounded policy, never parsed from a proposal."""
    minimum: int
    maximum: int
    max_attempts: int
    ttl_seconds: int

    def __post_init__(self) -> None:
        validate_speed(self.minimum)
        validate_speed(self.maximum)
        if (self.minimum > self.maximum
                or type(self.max_attempts) is not int or not 1 <= self.max_attempts <= 8
                or type(self.ttl_seconds) is not int or not 1 <= self.ttl_seconds <= 300):
            raise RecordError("Invalid autonomous scope")


def _record_observation(path: Path, intent: Intent, observed: int) -> None:
    """Save a separate readback receipt; it is evidence, never authority."""
    observed = validate_speed(observed)
    if observed != intent.desired:
        raise RecordError("Observed value differs from intent")
    receipt = path.with_suffix(".observed.json")
    raw = _observation_bytes(intent.digest, observed)
    with receipt.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    with receipt.open("rb") as stream:
        if stream.read(len(raw) + 1) != raw:
            raise RecordError("Observation receipt readback failed")


def _observation_bytes(digest: str, desired: int) -> bytes:
    return json.dumps({
        "schema_version": 1,
        "intent_digest": digest,
        "status": "desired_observed",
        "observed": desired,
    }, sort_keys=True).encode("ascii") + b"\n"


def _inspect_pilot_record(path: Path, target_alias: str) -> dict[str, Any]:
    """Trusted operator inspection after fresh target verification and read consent.

    A matching receipt records a past observation only, not current state,
    permission, authenticated history, or permission to archive/replay it.
    """
    result = inspect(path, target_alias, reader=read_speed)
    receipt = path.with_suffix(".observed.json")
    expected = _observation_bytes(result["record_digest"], result["desired"])
    state = "invalid_or_unavailable"
    try:
        if not receipt.is_symlink():
            if not receipt.exists():
                state = "missing"
            elif receipt.is_file():
                with receipt.open("rb") as stream:
                    if stream.read(len(expected) + 1) == expected:
                        state = "matches_intent"
    except OSError:
        pass
    return {**result, "observation_receipt": state}


class PointerSession:
    """Common executor for supervised review or an expiring autonomous scope.

    The trusted host independently establishes identity, session, revision,
    policy, read consent, exclusive control and private recovery storage.
    context() returns the same opaque binding only while all remain valid.
    Approval callbacks must be controlled independently of the proposer.
    Use a stable, private recovery directory; unresolved records block restart.
    No OS-wide atomicity, automatic rollback or crash replay is promised.
    """

    def __init__(
        self, directory: Path, target_alias: str, binding: str,
        context: Callable[[], str | None], *,
        review: Callable[[Intent, str], bool] | None = None,
        scope: Scope | None = None,
        review_scope: Callable[[Scope, int, str], bool] | None = None,
    ) -> None:
        if not _NATIVE_WRITES_ENABLED:
            raise RecordError("Native mutation pilot is not released")
        _validate_alias(target_alias)
        if type(binding) is not str or not binding:
            raise RecordError("Missing trusted context binding")
        if ((scope is None and (review is None or review_scope is not None))
                or (scope is not None and (review is not None or review_scope is None))):
            raise RecordError("Select exactly one authorization mode")
        if scope is not None and type(scope) is not Scope:
            raise RecordError("Invalid scope")
        directory = directory.absolute()
        if directory.is_symlink() or not directory.is_dir() or any(directory.iterdir()):
            raise RecordError("Expected an empty private recovery directory; resolve prior records")
        self._directory = directory
        self._alias = target_alias
        self._binding = binding
        self._context = context
        self._review = review
        self._scope = scope
        self._closed = False
        self._attempts = 0
        self._lock = threading.Lock()
        self._deadline: int | None = None
        self._expected = self._read()
        if scope is not None:
            self._deadline = time.monotonic_ns() + scope.ttl_seconds * 1_000_000_000
            assert review_scope is not None
            if review_scope(scope, self._expected, binding) is not True:
                raise RecordError("Autonomous scope declined")
            self._guard()
            self._check_expiry()

    def stop(self) -> None:
        """Prevent subsequent attempts; cannot interrupt an in-flight OS call."""
        self._closed = True

    def _guard(self) -> None:
        if self._closed:
            raise RecordError("Session stopped or trusted context changed")
        current = self._context()
        if self._closed or current != self._binding:
            raise RecordError("Session stopped or trusted context changed")

    def _check_expiry(self) -> None:
        if self._deadline is not None and time.monotonic_ns() >= self._deadline:
            raise RecordError("Authorization expired")

    def _read(self) -> int:
        self._guard()
        return validate_speed(read_speed())

    def apply(self, proposal: bytes) -> Intent | None:
        """Return the saved intent only after verifying the observed new value.

        Any uncertainty after preparation blocks the session. A retained
        intent is a recovery reference, not a proof of successful mutation.
        """
        desired = parse_proposal(proposal)
        if not self._lock.acquire(blocking=False):
            raise RecordError("Another operation is in progress")
        try:
            self._guard()
            if self._scope is not None:
                self._check_expiry()
                if self._attempts >= self._scope.max_attempts:
                    raise RecordError("Autonomous attempt budget exhausted")
                if not self._scope.minimum <= desired <= self._scope.maximum:
                    raise RecordError("Value outside approved scope")
            path = self._directory / f"{self._attempts + 1:02d}.json"

            def authorize(intent: Intent) -> bool:
                self._guard()
                if self._scope is not None:
                    self._check_expiry()
                    return True
                self._check_expiry()
                assert self._review is not None
                return self._review(intent, self._binding) is True

            if self._scope is None:
                self._deadline = time.monotonic_ns() + REVIEW_SECONDS * 1_000_000_000
            intent = prepare(path, self._alias, desired, authorize,
                             reader=self._read, expected_before=self._expected)
            if intent is None:
                self.stop()
                return None
            if read_record(path) != intent or self._read() != intent.before:
                raise RecordError("Recovery reference or original value changed")
            self._guard()
            self._check_expiry()
            self._attempts += 1
            _write_speed(desired)
            observed = self._read()
            if observed != desired:
                raise RecordError("Write outcome uncertain; inspect recovery reference")
            _record_observation(path, intent, observed)
            self._guard()
            self._expected = desired
            if self._scope is None:
                self._deadline = None
            return intent
        except BaseException:
            self.stop()
            raise
        finally:
            self._lock.release()


# Only the separately launched, ordinary-user console profile is staged here.
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION_CLASS = 20
NO_CONSOLE_SESSION = 0xFFFFFFFF


def _console_session() -> int:
    """Check calling process session and non-elevated token; no identifiers leave the host."""
    if sys.platform != "win32":
        raise RecordError("Windows is required")
    _require_terminal()
    try:
        kernel = ctypes.WinDLL("kernel32.dll", use_last_error=True,
                               winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
        security = ctypes.WinDLL("advapi32.dll", use_last_error=True,
                                 winmode=LOAD_LIBRARY_SEARCH_SYSTEM32)
        session_id = wintypes.DWORD()
        session = kernel.ProcessIdToSessionId
        session.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        session.restype = wintypes.BOOL
        active = kernel.WTSGetActiveConsoleSessionId
        active.argtypes = []
        active.restype = wintypes.DWORD
        if not session(os.getpid(), ctypes.byref(session_id)):
            raise RecordError("Calling session unavailable")
        if session_id.value in (0, NO_CONSOLE_SESSION) or active() != session_id.value:
            raise RecordError("Active local console required")
        process = kernel.GetCurrentProcess
        process.argtypes = []
        process.restype = wintypes.HANDLE
        open_token = security.OpenProcessToken
        open_token.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                               ctypes.POINTER(wintypes.HANDLE)]
        open_token.restype = wintypes.BOOL
        info = security.GetTokenInformation
        info.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
                         wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        info.restype = wintypes.BOOL
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close.restype = wintypes.BOOL
        token = wintypes.HANDLE()
        if not open_token(process(), TOKEN_QUERY, ctypes.byref(token)):
            raise RecordError("Process token unavailable")
        try:
            elevation = wintypes.DWORD()
            returned = wintypes.DWORD()
            if (not info(token, TOKEN_ELEVATION_CLASS, ctypes.byref(elevation),
                         ctypes.sizeof(elevation), ctypes.byref(returned))
                    or returned.value != ctypes.sizeof(elevation)
                    or elevation.value != 0):
                raise RecordError("Non-elevated process token required")
        finally:
            if not close(token):
                raise RecordError("Token release failed")
        if active() != session_id.value:
            raise RecordError("Active console changed")
        return session_id.value
    except (OSError, AttributeError):
        raise RecordError("Local console preflight unavailable") from None


# Only an independently established, already connected stream is accepted.
# This code does not listen, connect, authenticate a peer or launch a proposer.
CHANNEL_TIMEOUT_SECONDS = 30


def _receive_exact(channel: socket.socket, size: int, deadline: int,
                   *, allow_eof: bool = False) -> bytes | None:
    result = bytearray()
    while len(result) < size:
        remaining = (deadline - time.monotonic_ns()) / 1_000_000_000
        if remaining <= 0:
            raise RecordError("Proposal channel timed out")
        channel.settimeout(remaining)
        chunk = channel.recv(size - len(result))
        if not chunk:
            if allow_eof and not result:
                return None
            raise RecordError("Incomplete proposal frame")
        result.extend(chunk)
    if time.monotonic_ns() >= deadline:
        raise RecordError("Proposal channel timed out")
    return bytes(result)


def _serve_channel(session: PointerSession, channel: socket.socket) -> None:
    """Handle a bounded request at a time; missing receipt means unknown outcome.

    The caller owns the connected stream and must close it on every exit.
    No listener or credentials are created. Approval input remains local.
    """
    try:
        while True:
            session._guard()
            session._check_expiry()
            deadline = time.monotonic_ns() + CHANNEL_TIMEOUT_SECONDS * 1_000_000_000
            if session._deadline is not None:
                deadline = min(deadline, session._deadline)
            header = _receive_exact(channel, 2, deadline, allow_eof=True)
            if header is None:
                return
            size = int.from_bytes(header, "big")
            if not 1 <= size <= MAX_PROPOSAL_BYTES:
                raise RecordError("Invalid proposal frame size")
            raw = _receive_exact(channel, size, deadline)
            assert raw is not None
            intent = session.apply(raw)
            channel.settimeout(CHANNEL_TIMEOUT_SECONDS)
            # O = desired value observed and receipt saved; D = declined.
            # Any exception ends authorization without claiming no change.
            channel.sendall(b"O" if intent is not None else b"D")
            if intent is None or (
                session._scope is not None
                and session._attempts >= session._scope.max_attempts
            ):
                return
    finally:
        session.stop()


def _operator_session(
    directory: Path, target_alias: str, reviewed_revision: str, *,
    scope: Scope | None = None, channel: socket.socket | None = None,
) -> None:
    """Private terminal host for future acceptance, not a released command.

    The operator must independently launch the reviewed code in a terminal
    inaccessible to the proposer, confirm actual target/account and policy,
    and control the recovery directory. Local checks do not attest isolation,
    the physical device, source integrity, management policy or user identity.
    """
    if not _NATIVE_WRITES_ENABLED:
        raise RecordError("Native mutation pilot is not released")
    _require_terminal()
    _validate_alias(target_alias)
    if type(reviewed_revision) is not str or re.fullmatch(r"[0-9a-f]{40}", reviewed_revision) is None:
        raise RecordError("Expected reviewed revision SHA")
    if scope is not None and type(scope) is not Scope:
        raise RecordError("Invalid scope")
    if channel is not None:
        if not isinstance(channel, socket.socket) or channel.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM:
            raise RecordError("Expected a connected stream socket")
        channel.getpeername()  # No listener or address selection by the proposer.
    print(f"Reviewed revision (operator assertion): {reviewed_revision}")
    print("Confirm proposer has NO access to this terminal, code, directory or device controls.")
    print("Confirm private stable recovery directory, ordinary user and applicable policy.")
    if input("Type ISOLATED only if independently verified: ") != "ISOLATED":
        return
    if not _interactive_read_consent(target_alias):
        return
    console = _console_session()
    binding = reviewed_revision + ":" + secrets.token_hex(16)

    def context() -> str | None:
        return binding if _console_session() == console else None

    def review(intent: Intent, _: str) -> bool:
        print(f"Target: {target_alias}; pointer speed: {intent.before} -> {intent.desired}")
        print(f"Recovery value: {intent.before}; intent digest: {intent.digest}")
        print("Apply only if accessible and appropriate; expiry 120 seconds.")
        return input("Type APPLY to approve this exact change: ") == "APPLY"

    def review_scope(policy: Scope, before: int, _: str) -> bool:
        print(f"Target: {target_alias}; original pointer speed: {before}")
        print(f"Allowed range: {policy.minimum}–{policy.maximum}; "
              f"at most {policy.max_attempts} attempts in {policy.ttl_seconds} seconds.")
        print("Subsequent valid proposals can change the setting without another APPLY.")
        print("STOP ends the session; preserve recovery records and restore manually if needed.")
        return input("Type AUTHORIZE to approve this bounded scope: ") == "AUTHORIZE"

    session = PointerSession(directory, target_alias, binding, context,
                             review=review if scope is None else None, scope=scope,
                             review_scope=review_scope if scope is not None else None)
    try:
        if channel is not None:
            print("Connected proposal channel; approvals remain local. Interrupt to stop.", flush=True)
            _serve_channel(session, channel)
            return
        while True:
            print("Paste one proposal JSON line, or type STOP:", flush=True)
            line = sys.stdin.readline(MAX_PROPOSAL_BYTES + 1)
            if not line or line.rstrip("\r\n") == "STOP":
                return
            if not line.endswith("\n"):
                raise RecordError("Incomplete or oversized proposal")
            try:
                raw = line.encode("utf-8")
            except UnicodeError:
                raise RecordError("Invalid proposal encoding") from None
            intent = session.apply(raw)
            if intent is None:
                return
            print("Desired value observed; private recovery reference retained.")
    finally:
        session.stop()
