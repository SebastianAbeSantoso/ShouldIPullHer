import argparse


def main():
    cli = argparse.ArgumentParser(prog="ShouldIPullHer")
    commands = cli.add_subparsers(dest="command", required=True)
    fetcher = commands.add_parser("fetch", help="Ambil dan periksa data Silver Palace")
    fetcher.add_argument("--snapshot", help="Versi data (YYYY-MM-DD)")
    fetcher.add_argument("--offline", action="store_true", help="Hanya gunakan cache lokal")
    verifier = commands.add_parser("verify", help="Periksa versi data lokal tanpa internet")
    verifier.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    args = cli.parse_args()
    from app.ingest import fetch, read_snapshot
    from requests import RequestException

    try:
        if args.command == "fetch":
            counts = fetch(args.snapshot, args.offline)
        else:
            counts = {key: len(rows) for key, rows in read_snapshot(args.snapshot).items()}
    except (OSError, ValueError, KeyError, RequestException) as error:
        cli.error(str(error))
    for name, total in counts.items():
        print(f"{name}: {total}")


if __name__ == "__main__":
    main()
