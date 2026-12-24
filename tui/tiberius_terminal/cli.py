import argparse
import asyncio
import sys

from . import config


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tiberius", description="tiberius - live Indian market terminal")
    parser.add_argument("command", nargs="?", choices=["run", "logout", "where", "font"], default="run",
                        help="run (default), logout (forget this computer's session), where (show where settings are kept) or "
                             "font (install the tiberius Mono font)")
    parser.add_argument("--remove", action="store_true", help="with font: remove the font and the terminal profile again")
    parser.add_argument("--site", default=config.DEFAULT_SITE, help=f"tiberius website to sign in to (default {config.DEFAULT_SITE})")
    parser.add_argument("--local", action="store_true", help="connect straight to a backend you run yourself instead of the website")
    parser.add_argument("--api", default=config.API_BASE, help="backend URL for --local")
    parser.add_argument("--ws", default=config.WS_BASE, help="backend WebSocket URL for --local")
    parser.add_argument("--version", action="version", version=f"tiberius terminal {config.VERSION}")
    return parser


def _enable_windows_terminal() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    from .client import Target
    from .session import SiteSession, normalize_site

    if args.command == "where":
        print(f"settings and session: {config.STATE_DIR}")
        return
    if args.command == "font":
        from . import fonts
        try:
            print("\n".join(fonts.remove() if args.remove else fonts.install()))
        except OSError as exc:
            print(f"tiberius: the font could not be changed: {exc}", file=sys.stderr)
            raise SystemExit(1)
        return
    if args.local:
        target = Target(mode="local", api_base=args.api.rstrip("/"), ws_base=args.ws.rstrip("/"))
        session = None
    else:
        try:
            site = normalize_site(args.site)
        except ValueError as exc:
            print(f"tiberius: {exc}", file=sys.stderr)
            raise SystemExit(2)
        target = Target(mode="remote", site=site)
        session = SiteSession(site)
    if args.command == "logout":
        if session:
            asyncio.run(_logout(session))
            print("Signed out. This computer's tiberius session was removed.")
        return
    _enable_windows_terminal()
    from .app import TiberiusApp
    TiberiusApp(target=target, session=session).run()


async def _logout(session) -> None:
    await session.sign_out()
    await session.close()


if __name__ == "__main__":
    main()
