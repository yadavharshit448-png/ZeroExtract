"""Forward Explorer selections to one GUI in the user's logon session."""
from __future__ import annotations

from collections import deque
import ctypes
import hashlib
import hmac
import json
from multiprocessing.connection import (
    AuthenticationError,
    Client,
    Listener,
    answer_challenge,
    deliver_challenge,
)
import os
from pathlib import Path
from queue import Queue
import stat
import sys
from threading import Lock, Thread
import time

from zeroextract.cli.main import _acquire_archive_lock
from zeroextract.formats.rar_store import manifest_key

ACTIONS = {"open", "dialog", "folder", "here", "test"}

_PIPE_REJECT_REMOTE_CLIENTS = 0x00000008
_PIPE_BUFSIZE = 65536
_TOKEN_QUERY = 0x0008
_TOKEN_USER = 1
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SDDL_REVISION_1 = 1
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
_FILETIME_EPOCH_DIFF = 116444736000000000

if sys.platform == "win32":
    import _winapi
    from ctypes import wintypes
    from multiprocessing.connection import PipeClient, PipeConnection, PipeListener

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    _kernel32.GetCurrentProcess.argtypes = []
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    _kernel32.LocalFree.restype = wintypes.HLOCAL
    _kernel32.CreateEventW.argtypes = [
        ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR
    ]
    _kernel32.CreateEventW.restype = wintypes.HANDLE
    _kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    _kernel32.SetEvent.restype = wintypes.BOOL
    _kernel32.ProcessIdToSessionId.argtypes = [
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
    ]
    _kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
    _kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    ]
    _kernel32.GetProcessTimes.restype = wintypes.BOOL
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.GetNamedPipeClientProcessId.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)
    ]
    _kernel32.GetNamedPipeClientProcessId.restype = wintypes.BOOL
    _kernel32.GetNamedPipeServerProcessId.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG)
    ]
    _kernel32.GetNamedPipeServerProcessId.restype = wintypes.BOOL
    _kernel32.CreateNamedPipeW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    _kernel32.CreateNamedPipeW.restype = wintypes.HANDLE

    _advapi32.OpenProcessToken.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)
    ]
    _advapi32.OpenProcessToken.restype = wintypes.BOOL
    _advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _advapi32.GetTokenInformation.restype = wintypes.BOOL
    _advapi32.ConvertSidToStringSidW.argtypes = [
        wintypes.LPVOID, ctypes.POINTER(wintypes.LPWSTR)
    ]
    _advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.LPVOID),
        ctypes.POINTER(wintypes.ULONG),
    ]
    _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL

    class _SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", wintypes.LPVOID),
            ("bInheritHandle", wintypes.BOOL),
        ]

    def _win32_process_user_sid(proc_handle: int) -> str:
        token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(proc_handle, _TOKEN_QUERY, ctypes.byref(token)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            needed = wintypes.DWORD(0)
            _advapi32.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(needed))
            if needed.value == 0:
                raise ctypes.WinError(ctypes.get_last_error())
            buf = ctypes.create_string_buffer(needed.value)
            if not _advapi32.GetTokenInformation(
                token, _TOKEN_USER, buf, needed, ctypes.byref(needed)
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            psid = ctypes.cast(buf, ctypes.POINTER(wintypes.LPVOID))[0]
            sid_ptr = wintypes.LPWSTR()
            if not _advapi32.ConvertSidToStringSidW(psid, ctypes.byref(sid_ptr)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not sid_ptr.value:
                    raise OSError("Empty Windows user SID")
                return sid_ptr.value
            finally:
                _kernel32.LocalFree(sid_ptr)
        finally:
            _kernel32.CloseHandle(token)

    def _win32_current_identity() -> tuple[str, int]:
        session = wintypes.DWORD()
        if not _kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)):
            raise ctypes.WinError(ctypes.get_last_error())
        sid = _win32_process_user_sid(_kernel32.GetCurrentProcess())
        return sid, int(session.value)

    def _win32_verify_peer_pid(pid: int, expected_sid: str, expected_session: int) -> None:
        if pid <= 0:
            raise OSError("Invalid pipe peer process ID")
        peer_session = wintypes.DWORD()
        if not _kernel32.ProcessIdToSessionId(pid, ctypes.byref(peer_session)):
            raise OSError("Cannot query pipe peer session ID")
        if int(peer_session.value) != expected_session:
            raise PermissionError("Pipe peer belongs to a different logon session")
        proc = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not proc:
            err = ctypes.get_last_error()
            if err == 5:  # ERROR_ACCESS_DENIED
                raise PermissionError("Access denied opening pipe peer process")
            raise ctypes.WinError(err)
        try:
            peer_sid = _win32_process_user_sid(proc)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 5:
                raise PermissionError("Cannot verify pipe peer user SID") from exc
            raise
        finally:
            _kernel32.CloseHandle(proc)
        if peer_sid != expected_sid:
            raise PermissionError("Pipe peer user SID mismatch")

    def _win32_process_creation_time(proc_handle: int) -> float | None:
        c = wintypes.FILETIME()
        e = wintypes.FILETIME()
        k = wintypes.FILETIME()
        u = wintypes.FILETIME()
        if not _kernel32.GetProcessTimes(
            proc_handle, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)
        ):
            return None
        ticks = (int(c.dwHighDateTime) << 32) | int(c.dwLowDateTime)
        if ticks <= _FILETIME_EPOCH_DIFF:
            return None
        return (ticks - _FILETIME_EPOCH_DIFF) / 10_000_000.0

    def _win32_launch_start_time() -> float | None:
        """Returns OS creation timestamp, preferring the PyInstaller onefile parent."""
        if getattr(sys, "frozen", False):
            ppid = os.getppid()
            if ppid > 0:
                parent = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, ppid)
                if parent:
                    try:
                        buf = ctypes.create_unicode_buffer(32768)
                        size = wintypes.DWORD(len(buf))
                        if _kernel32.QueryFullProcessImageNameW(
                            parent, 0, buf, ctypes.byref(size)
                        ):
                            try:
                                if Path(buf.value).resolve() == Path(sys.executable).resolve():
                                    pts = _win32_process_creation_time(parent)
                                    if pts is not None:
                                        return pts
                            except OSError:
                                pass
                    finally:
                        _kernel32.CloseHandle(parent)
        return _win32_process_creation_time(_kernel32.GetCurrentProcess())

    class _SecurePipeListener(PipeListener):
        """Windows named-pipe listener restricted to the current user SID and session."""

        def __init__(
            self,
            address: str,
            user_sid: str,
            session_id: int,
            authkey: bytes,
            backlog: int = 8,
        ) -> None:
            self._user_sid = user_sid
            self._session_id = session_id
            self._authkey = authkey
            self._closed = False
            self._stop_event = _kernel32.CreateEventW(None, True, False, None)
            if not self._stop_event:
                raise ctypes.WinError(ctypes.get_last_error())

            sd_ptr = wintypes.LPVOID()
            sddl = f"D:P(A;;GA;;;{user_sid})"
            if not _advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                sddl, _SDDL_REVISION_1, ctypes.byref(sd_ptr), None
            ):
                err = ctypes.get_last_error()
                _kernel32.CloseHandle(self._stop_event)
                self._stop_event = None
                raise ctypes.WinError(err)

            self._sd_ptr = sd_ptr
            self._sa = _SECURITY_ATTRIBUTES(
                ctypes.sizeof(_SECURITY_ATTRIBUTES), sd_ptr.value, False
            )
            super().__init__(address, backlog)
            while len(self._handle_queue) < backlog:
                self._handle_queue.append(self._new_handle(first=False))
            self._orig_close = self.close
            self.close = self._close

        def _new_handle(self, first: bool = False) -> int:
            flags = _winapi.PIPE_ACCESS_DUPLEX | _winapi.FILE_FLAG_OVERLAPPED
            if first:
                flags |= _winapi.FILE_FLAG_FIRST_PIPE_INSTANCE
            mode = (
                _winapi.PIPE_TYPE_MESSAGE
                | _winapi.PIPE_READMODE_MESSAGE
                | _winapi.PIPE_WAIT
                | _PIPE_REJECT_REMOTE_CLIENTS
            )
            handle = _kernel32.CreateNamedPipeW(
                self._address,
                flags,
                mode,
                _winapi.PIPE_UNLIMITED_INSTANCES,
                _PIPE_BUFSIZE,
                _PIPE_BUFSIZE,
                _winapi.NMPWAIT_WAIT_FOREVER,
                ctypes.byref(self._sa),
            )
            if handle == _INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())
            return int(handle)

        def accept_raw(self) -> PipeConnection:
            if self._closed or self._stop_event is None:
                raise OSError("Listener closed")
            self._handle_queue.append(self._new_handle(first=False))
            handle = self._handle_queue.pop(0)
            try:
                ov = _winapi.ConnectNamedPipe(handle, overlapped=True)
            except OSError as exc:
                if exc.winerror != _winapi.ERROR_NO_DATA:
                    _winapi.CloseHandle(handle)
                    raise
            else:
                try:
                    res = _winapi.WaitForMultipleObjects(
                        [ov.event, self._stop_event], False, _winapi.INFINITE
                    )
                    if res != _winapi.WAIT_OBJECT_0:
                        raise OSError("Listener closed")
                    _, err = ov.GetOverlappedResult(True)
                    if err != 0:
                        raise OSError(f"Named pipe accept error: {err}")
                except BaseException:
                    ov.cancel()
                    try:
                        ov.GetOverlappedResult(True)
                    except OSError:
                        pass
                    try:
                        _winapi.CloseHandle(handle)
                    except OSError:
                        pass
                    raise
            return PipeConnection(handle)

        def verify_client(self, conn: PipeConnection) -> int:
            client_pid = wintypes.ULONG()
            if not _kernel32.GetNamedPipeClientProcessId(
                conn.fileno(), ctypes.byref(client_pid)
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            _win32_verify_peer_pid(
                int(client_pid.value), self._user_sid, self._session_id
            )
            deliver_challenge(conn, self._authkey)
            answer_challenge(conn, self._authkey)
            return int(client_pid.value)

        def _close(self) -> None:
            self._closed = True
            if self._stop_event:
                _kernel32.SetEvent(self._stop_event)
            self._orig_close()

        def dispose(self) -> None:
            if self._stop_event:
                _kernel32.CloseHandle(self._stop_event)
                self._stop_event = None
            if self._sd_ptr:
                _kernel32.LocalFree(self._sd_ptr)
                self._sd_ptr = None

        def __enter__(self) -> _SecurePipeListener:
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            self.close()


def _runtime_state_dir() -> Path:
    if sys.platform == "win32":
        base = (
            os.environ.get("LOCALAPPDATA")
            or str(Path.home() / "AppData" / "Local")
        )
        folder = Path(base) / "ZeroExtract"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    base = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".local" / "state")
    folder = Path(base) / "ZeroExtract"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    return folder


def _parse_payload(raw: bytes, local_pid: int) -> tuple[str, list[str], float]:
    data = json.loads(raw.decode("utf-8"))
    if isinstance(data, list) and len(data) == 2:
        command, names = data
        ts = time.time()
    elif isinstance(data, dict):
        command = data.get("action")
        names = data.get("paths")
        peer_pid = data.get("pid")
        entry_ts = data.get("entry_ts")
        proc_ts = data.get("proc_ts")
        if peer_pid == local_pid or proc_ts is None:
            ts = float(entry_ts) if isinstance(entry_ts, (int, float)) else time.time()
        else:
            ts = float(proc_ts)
    else:
        raise ValueError("Malformed Explorer IPC payload")

    if (
        command not in ACTIONS
        or not isinstance(names, list)
        or not names
        or not all(isinstance(n, str) and n.strip() for n in names)
    ):
        raise ValueError("Invalid Explorer command payload")
    return command, names, ts


def launch(action: str, paths: list[str] | tuple[str, ...]) -> int:
    entry_ts = time.time()
    if action not in ACTIONS or not paths:
        raise ValueError("Invalid Explorer selection")
    cleaned_paths = [p for p in paths if isinstance(p, str) and p.strip()]
    if not cleaned_paths:
        raise ValueError("Invalid Explorer selection")

    resolved_paths = [str(Path(p).resolve()) for p in cleaned_paths]
    key = manifest_key()
    state_dir = _runtime_state_dir()
    socket_path: Path | None = None

    if sys.platform == "win32":
        user_sid, session_id = _win32_current_identity()
        token = (
            hmac.new(
                key,
                f"pipe:{session_id}:{user_sid}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()[:24]
            + f"-{session_id}"
        )
        address = f"\\\\.\\pipe\\ZeroExtract-{token}"
        proc_ts = _win32_launch_start_time()
    else:
        uid = os.getuid() if hasattr(os, "getuid") else 0
        token = (
            hmac.new(key, f"unix:{uid}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
            + f"-{uid}"
        )
        socket_path = state_dir / f"ze-{token}.sock"
        address = str(socket_path)
        if sys.platform == "darwin" and len(os.fsencode(address)) >= 104:
            # Darwin has no abstract sockets, and its per-user temp path can be long.
            digest = hmac.new(key, os.fsencode(state_dir.resolve()), hashlib.sha256).hexdigest()[:24]
            socket_dir = Path("/tmp") / f"zeroextract-{uid}-{digest}"
            socket_dir.mkdir(mode=0o700, exist_ok=True)
            metadata = socket_dir.lstat()
            if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != uid or metadata.st_mode & 0o077:
                raise PermissionError(f"Unsafe ZeroExtract socket directory: {socket_dir}")
            socket_path = socket_dir / "ipc.sock"
            address = str(socket_path)
        if sys.platform.startswith("linux") and len(os.fsencode(address)) >= 108:
            # Abstract sockets avoid Linux's filesystem socket path limit. Keep
            # the endpoint tied to this runtime directory and the existing auth key.
            digest = hmac.new(key, os.fsencode(state_dir.resolve()), hashlib.sha256).hexdigest()[:24]
            address = f"\0zeroextract-{uid}-{digest}"
            socket_path = None
        user_sid = ""
        session_id = uid
        proc_ts = entry_ts

    payload = json.dumps(
        {
            "action": action,
            "paths": resolved_paths,
            "entry_ts": entry_ts,
            "proc_ts": proc_ts,
            "pid": os.getpid(),
        }
    ).encode("utf-8")

    lock_target = state_dir / f"{token}.lock"
    until = time.monotonic() + 30.0
    local_pid = os.getpid()

    while True:
        with _acquire_archive_lock(lock_target) as owner:
            if owner:
                incoming: Queue = Queue()
                meta_lock = Lock()
                meta_times: dict[tuple[str, tuple[str, ...]], deque[float]] = {}
                incoming._meta_lock = meta_lock  # type: ignore[attr-defined]
                incoming._request_times = meta_times  # type: ignore[attr-defined]

                def _enqueue(cmd: str, names: list[str], ts: float) -> None:
                    mkey = (cmd, tuple(names))
                    with meta_lock:
                        dq = meta_times.get(mkey)
                        if dq is None:
                            dq = deque()
                            meta_times[mkey] = dq
                        dq.append(ts)
                    incoming.put([cmd, names])

                _enqueue(action, resolved_paths, entry_ts)

                if sys.platform == "win32":
                    listener = _SecurePipeListener(
                        address, user_sid=user_sid, session_id=session_id, authkey=key
                    )
                else:
                    if socket_path is not None:
                        try:
                            socket_path.unlink(missing_ok=True)
                        except OSError:
                            pass
                    listener = Listener(address, family="AF_UNIX", backlog=16, authkey=key)
                    if socket_path is not None:
                        try:
                            os.chmod(socket_path, 0o600)
                        except OSError:
                            pass

                def _handle_client(conn) -> None:
                    try:
                        with conn:
                            if sys.platform == "win32":
                                listener.verify_client(conn)
                            if not conn.poll(5.0):
                                return
                            raw = conn.recv_bytes(1024 * 1024)
                            cmd, names, req_ts = _parse_payload(raw, local_pid)
                            _enqueue(cmd, names, req_ts)
                            conn.send_bytes(b"ok")
                    except (OSError, EOFError, ValueError, AuthenticationError, PermissionError):
                        return

                def receive() -> None:
                    while True:
                        try:
                            if sys.platform == "win32":
                                conn = listener.accept_raw()
                            else:
                                conn = listener.accept()
                        except (OSError, EOFError):
                            if getattr(listener, "_closed", False) or getattr(listener, "_listener", True) is None:
                                return
                            time.sleep(0.01)
                            continue
                        except (AuthenticationError, PermissionError, ValueError):
                            continue
                        Thread(
                            target=_handle_client,
                            args=(conn,),
                            daemon=True,
                        ).start()

                recv_thread = Thread(target=receive, daemon=True)
                recv_thread.start()
                try:
                    from zeroextract.cli.gui import launch_gui
                    return launch_gui(explorer_queue=incoming)
                finally:
                    listener.close()
                    recv_thread.join(timeout=1.0)
                    if hasattr(listener, "dispose"):
                        listener.dispose()
                    if socket_path is not None:
                        try:
                            socket_path.unlink(missing_ok=True)
                        except OSError:
                            pass

            try:
                if sys.platform == "win32":
                    client = PipeClient(address)
                    try:
                        server_pid = wintypes.ULONG()
                        if not _kernel32.GetNamedPipeServerProcessId(
                            client.fileno(), ctypes.byref(server_pid)
                        ):
                            raise ctypes.WinError(ctypes.get_last_error())
                        _win32_verify_peer_pid(
                            int(server_pid.value), user_sid, session_id
                        )
                        answer_challenge(client, key)
                        deliver_challenge(client, key)
                        client.send_bytes(payload)
                        if client.poll(5.0) and client.recv_bytes() == b"ok":
                            return 0
                    finally:
                        client.close()
                else:
                    with Client(address, family="AF_UNIX", authkey=key) as client:
                        client.send_bytes(payload)
                        if client.poll(5.0) and client.recv_bytes() == b"ok":
                            return 0
            except (AuthenticationError, PermissionError):
                raise
            except (OSError, EOFError):
                pass

        if time.monotonic() >= until:
            raise TimeoutError("Explorer could not reach the archive window")
        time.sleep(0.05)


__all__ = ["ACTIONS", "launch"]
