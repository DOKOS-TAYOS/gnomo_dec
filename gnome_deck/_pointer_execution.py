"""Development-only pointer executor; native writes stay disabled.

Only a separately trusted host may construct a session. This module is not
an OS permission boundary, an assistant tool, or a supported CLI.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from ctypes import wintypes
from pathlib import Path

from .manual_recovery import Intent, RecordError, REVIEW_SECONDS, _validate_alias, parse_proposal, prepare, read_record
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
        if self._closed or self._context() != self._binding:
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
                self._deadline = time.monotonic_ns() + REVIEW_SECONDS * 1_000_000_000
                assert self._review is not None
                return self._review(intent, self._binding) is True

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
            if self._read() != desired:
                raise RecordError("Write outcome uncertain; inspect recovery reference")
            self._expected = desired
            if self._scope is None:
                self._deadline = None
            return intent
        except BaseException:
            self.stop()
            raise
        finally:
            self._lock.release()
