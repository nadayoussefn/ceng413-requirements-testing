"""Member 1: a very small S3 client for the RustFS object storage component on VibeHub.

Files (test evidence) are stored in RustFS, not in the app container, so they survive
restarts and the app stays stateless. Everything comes from the env keys that VibeHub
injects when RustFS is linked to the service (never hard-coded):

    RUSTFS_ENDPOINT, RUSTFS_PORT, RUSTFS_USE_SSL, RUSTFS_ACCESS_KEY, RUSTFS_SECRET_KEY, RUSTFS_BUCKET

Requests are signed with AWS Signature Version 4 using only the standard library
(hmac + hashlib), path-style addressing, region us-east-1 (as the VibeHub guide says).
The storage is only reachable inside the cluster; browsers never talk to it directly.
"""
import hashlib
import hmac
import logging
import os
import urllib.error
import urllib.request
from datetime import UTC, datetime

PREFIX = "RUSTFS"  # the one place to change when moving to another object store
REGION = "us-east-1"
TIMEOUT_SECONDS = 10
_REQUIRED = ("ENDPOINT", "PORT", "ACCESS_KEY", "SECRET_KEY", "BUCKET")
_bucket_ready = False
log = logging.getLogger(__name__)


class StorageError(Exception):
    """The object store answered with an error or could not be reached."""


def _env(name):
    return os.environ.get(f"{PREFIX}_{name}", "").strip()


def configured():
    """True when the RustFS component is linked (all its env keys are present)."""
    return all(_env(name) for name in _REQUIRED)


def _scheme():
    return "https" if _env("USE_SSL").lower() == "true" else "http"


def _host():
    port = _env("PORT")
    default = {"http": "80", "https": "443"}[_scheme()]
    return _env("ENDPOINT") if port == default else f"{_env('ENDPOINT')}:{port}"


def _hmac(key, text):
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).digest()


def signed_request(method, path, body=b"", content_type=None, now=None):
    """Build a urllib Request for `path` (e.g. /bucket/key) signed with AWS Signature V4."""
    now = now or datetime.now(UTC)
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(body).hexdigest()
    headers = {"host": _host(), "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    if content_type:
        headers["content-type"] = content_type
    names = sorted(headers)
    signed_headers = ";".join(names)
    canonical = "\n".join([method, path, "", "".join(f"{n}:{headers[n]}\n" for n in names),
                           signed_headers, payload_hash])
    scope = f"{day}/{REGION}/s3/aws4_request"
    string_to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope,
                                hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    key = _hmac(("AWS4" + _env("SECRET_KEY")).encode("utf-8"), day)
    for part in (REGION, "s3", "aws4_request"):
        key = _hmac(key, part)
    signature = hmac.new(key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    headers["authorization"] = (f"AWS4-HMAC-SHA256 Credential={_env('ACCESS_KEY')}/{scope}, "
                                f"SignedHeaders={signed_headers}, Signature={signature}")
    headers.pop("host")  # urllib sends the same Host header itself
    url = f"{_scheme()}://{_host()}{path}"
    return urllib.request.Request(url, data=body if method == "PUT" else None, method=method,
                                  headers=headers)


def _send(request):
    """Returns (status, body). HTTP error codes are returned, network failures raise."""
    try:
        # The URL is built only from the RustFS env keys (in-cluster address), never from users.
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except OSError as error:
        raise StorageError(f"Object storage is not reachable: {error}") from error


def _bucket_path():
    return f"/{_env('BUCKET')}"


def ensure_bucket():
    """Create the bucket once if it does not exist yet (safe to call many times)."""
    global _bucket_ready
    if _bucket_ready:
        return
    status, _ = _send(signed_request("HEAD", _bucket_path()))
    if status == 404:
        status, _ = _send(signed_request("PUT", _bucket_path()))
        if status not in (200, 409):  # 409: another copy of the app just created it
            raise StorageError(f"Could not create the bucket (HTTP {status}).")
    elif status != 200:
        raise StorageError(f"Could not check the bucket (HTTP {status}).")
    _bucket_ready = True


def put_object(key, data, content_type):
    ensure_bucket()
    status, _ = _send(signed_request("PUT", f"{_bucket_path()}/{key}", data, content_type))
    if status != 200:
        raise StorageError(f"Upload failed (HTTP {status}).")


def get_object(key):
    """The file's bytes, or None when it does not exist."""
    status, body = _send(signed_request("GET", f"{_bucket_path()}/{key}"))
    if status == 404:
        return None
    if status != 200:
        raise StorageError(f"Download failed (HTTP {status}).")
    return body


def delete_objects(keys):
    """Best effort: remove files from RustFS after their rows were deleted.

    A failure is only logged (the data is already gone, a left-over file harms nothing).
    Returns how many files are gone (404 counts: the file is not there anymore)."""
    if not keys or not configured():
        return 0
    removed = 0
    for key in keys:
        try:
            status, _ = _send(signed_request("DELETE", f"{_bucket_path()}/{key}"))
        except StorageError as error:
            log.warning("Could not delete %s: %s", key, error)
            continue
        if status in (200, 204, 404):
            removed += 1
        else:
            log.warning("Could not delete %s (HTTP %s)", key, status)
    return removed
