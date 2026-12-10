"""Minimal FortiGate REST API client (FortiOS /api/v2/cmdb/firewall/policy).

Uses only the Python standard library, so no PowerShell or third-party
HTTP packages are needed.
"""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass


class ApiError(Exception):
    """Raised for any failure talking to the FortiGate."""


class PolicyNotFound(ApiError):
    pass


@dataclass
class Policy:
    policyid: int
    name: str
    status: str  # "enable" | "disable"

    @property
    def enabled(self) -> bool:
        return self.status == "enable"


class FortiGateClient:
    def __init__(self, host: str, token: str, port: int = 443,
                 verify_tls: bool = False, timeout: float = 10.0):
        host = (host or "").strip()
        if not host:
            raise ApiError("No FortiGate address configured.")
        if not token:
            raise ApiError("No API token configured.")
        # Allow users to paste "https://1.2.3.4/" by accident
        host = host.removeprefix("https://").removeprefix("http://").rstrip("/")
        if ":" in host and not host.startswith("["):
            # IPv6 literal without brackets, or host:port typed into host field
            if host.count(":") == 1:
                host, _, p = host.partition(":")
                port = int(p) if p.isdigit() else port
            else:
                host = f"[{host}]"
        self.base = f"https://{host}" + ("" if port == 443 else f":{port}")
        self.token = token
        self.timeout = timeout

        if verify_tls:
            self.ctx = ssl.create_default_context()
        else:
            # Equivalent of PowerShell's -SkipCertificateCheck
            self.ctx = ssl.create_default_context()
            self.ctx.check_hostname = False
            self.ctx.verify_mode = ssl.CERT_NONE
        # Talk to the firewall directly, never through a desktop/http proxy
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=self.ctx))

    # ------------------------------------------------------------------ http
    def _request(self, method: str, path: str, params: dict | None = None,
                 body: dict | None = None) -> dict:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "fgt-dfc",
        })
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            hint = {
                401: "Unauthorized – check the API token.",
                403: "Forbidden – the token lacks permission or your IP is not a trusted host.",
                404: "Not found.",
                405: "Method not allowed.",
                424: "Failed dependency (object referenced elsewhere).",
            }.get(e.code, e.reason)
            raise ApiError(f"HTTP {e.code}: {hint}") from e
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise ApiError("TLS certificate could not be verified. "
                               "Turn off 'Verify TLS certificate' for self-signed certificates.") from e
            raise ApiError(f"Cannot reach {self.base}: {reason}") from e
        except TimeoutError as e:
            raise ApiError(f"Timed out connecting to {self.base}.") from e
        except OSError as e:
            raise ApiError(f"Connection error: {e}") from e
        try:
            payload = json.loads(raw or b"{}")
        except ValueError as e:
            raise ApiError("FortiGate returned an invalid (non-JSON) response.") from e
        if isinstance(payload, dict) and payload.get("status") == "error":
            raise ApiError(f"FortiGate error: {payload.get('error', 'unknown')} "
                           f"(HTTP {payload.get('http_status', '?')})")
        return payload

    # --------------------------------------------------------------- policies
    def list_policies(self) -> list[Policy]:
        """Return every firewall policy (id, name, status only)."""
        data = self._request("GET", "/api/v2/cmdb/firewall/policy",
                             {"format": "policyid|name|status"})
        out = []
        for p in data.get("results", []) or []:
            try:
                out.append(Policy(int(p["policyid"]), p.get("name", ""), p.get("status", "")))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    def find_policy(self, name: str) -> Policy:
        for p in self.list_policies():
            if p.name == name:
                return p
        raise PolicyNotFound(f"Policy with name '{name}' not found.")

    def get_policy(self, policyid: int) -> Policy:
        data = self._request("GET", f"/api/v2/cmdb/firewall/policy/{policyid}",
                             {"format": "policyid|name|status"})
        res = data.get("results") or []
        if not res:
            raise PolicyNotFound(f"Policy ID {policyid} not found.")
        p = res[0]
        return Policy(int(p["policyid"]), p.get("name", ""), p.get("status", ""))

    def set_status(self, name: str, enable: bool) -> Policy:
        """Enable/disable the policy called *name*; returns its new state."""
        pol = self.find_policy(name)
        self._request("PUT", f"/api/v2/cmdb/firewall/policy/{pol.policyid}",
                      body={"status": "enable" if enable else "disable"})
        return self.get_policy(pol.policyid)
