"""Command-line entry point.

    fgt-dfc                      start the GUI
    fgt-dfc list                 show all saved rules and their live status
    fgt-dfc status  <rule>       show the status of one rule
    fgt-dfc enable  <rule>       enable a rule
    fgt-dfc disable <rule>       disable a rule

<rule> is a saved rule's label or policy name, or any FortiGate policy name.
Connection settings and the token are shared with the GUI.
"""
from __future__ import annotations

import argparse
import sys

from . import __version__


def _resolve(cfg, name: str) -> str:
    for r in cfg.rules:
        if name in (r.policy, r.label):
            return r.policy
    lowered = name.lower()
    for r in cfg.rules:
        if lowered in (r.policy.lower(), r.label.lower()):
            return r.policy
    return name


def _client(cfg):
    from .api import FortiGateClient
    return FortiGateClient(cfg.host, cfg.get_token(), cfg.port, cfg.verify_tls, float(cfg.timeout))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = argparse.ArgumentParser(
        prog="fgt-dfc",
        description="FortiGate Dynamic Firewall Control. Run without arguments to open the GUI.")
    p.add_argument("--version", action="version", version=f"fgt-dfc {__version__}")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("list", help="list saved rules with their live status")
    for c in ("status", "enable", "disable"):
        sp = sub.add_parser(c, help=f"{c} a rule")
        sp.add_argument("rule", help="rule label or FortiGate policy name")
    args = p.parse_args(argv)

    if not args.cmd:
        from .ui import main as gui_main
        return gui_main()

    from .api import ApiError
    from .config import Config
    cfg = Config.load()
    try:
        client = _client(cfg)
        if args.cmd == "list":
            if not cfg.rules:
                print("No rules saved. Add some in the GUI.")
                return 0
            pols = {x.name: x for x in client.list_policies()}
            w = max(len(r.display) for r in cfg.rules)
            for r in cfg.rules:
                pol = pols.get(r.policy)
                st = ("enabled" if pol.enabled else "disabled") if pol else "NOT FOUND"
                pid = f"ID {pol.policyid}" if pol else ""
                print(f"{r.display:<{w}}  {r.policy:<30}  {pid:<8}  {st}")
            return 0
        name = _resolve(cfg, args.rule)
        if args.cmd == "status":
            pol = client.find_policy(name)
            print(f"Policy '{pol.name}' (ID {pol.policyid}) is {'enabled' if pol.enabled else 'disabled'}.")
        else:
            pol = client.set_status(name, args.cmd == "enable")
            print(f"Policy '{pol.name}' (ID {pol.policyid}) has been {args.cmd}d successfully.")
        return 0
    except ApiError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
