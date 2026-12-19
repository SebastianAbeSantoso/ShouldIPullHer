import argparse


def inspect_index(args):
    from app.embeddings import MiniLM
    from app.graph import character_ids, neighbors
    from app.index import load

    index = load(args.snapshot)
    if args.command == "search":
        names = character_ids(index.graph, args.query)
        print("Entitas:", ", ".join(names) or "—")
        for score, item in index.search(MiniLM(offline=True), args.query, args.top_k):
            print(f"{score:.4f} [{item.id}] {item.title}")
            if args.full:
                print(item.text, item.source, sep="\n")
    else:
        for src, relation, dst, ids in neighbors(
            index.graph, args.node, args.relation, args.incoming,
            kind=args.kind, target=args.target, rarity=args.rarity,
        ):
            other = index.graph.nodes[src if args.incoming else dst]
            print(f"{src} --{relation}--> {dst} [{', '.join(ids)}]")
            if args.full:
                if other["kind"] == "effect":
                    print(f"{other['relation']} {other['concept']} ({other['target']})")
                    print(other["text"])
                else:
                    for key in ids:
                        print(index.evidence[key].passage)
                for source in dict.fromkeys(index.evidence[key].source for key in ids):
                    print(source)


def main():
    cli = argparse.ArgumentParser(prog="ShouldIPullHer")
    commands = cli.add_subparsers(dest="command", required=True)
    fetcher = commands.add_parser("fetch", help="Ambil dan periksa data Silver Palace")
    fetcher.add_argument("--snapshot", help="Versi data (YYYY-MM-DD)")
    fetcher.add_argument("--offline", action="store_true", help="Hanya gunakan cache lokal")
    verifier = commands.add_parser("verify", help="Periksa versi data lokal tanpa internet")
    verifier.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    builder = commands.add_parser("build", help="Bangun indeks FAISS dan graf")
    builder.add_argument("--offline", action="store_true", help="Gunakan model lokal")
    search = commands.add_parser("search", help="Cari bukti dengan MiniLM dan FAISS")
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=10)
    graph = commands.add_parser("graph", help="Periksa relasi satu simpul graf")
    graph.add_argument("--node", required=True)
    graph.add_argument("--relation", type=str.upper)
    graph.add_argument("--incoming", action="store_true")
    graph.add_argument("--kind", help="Jenis simpul tetangga, misalnya motive")
    graph.add_argument("--rarity", type=int, help="Jumlah bintang")
    graph.add_argument("--target", help="Penerima efek, misalnya team atau self")
    for command in (builder, search, graph):
        command.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    for command in (search, graph):
        command.add_argument("--full", action="store_true", help="Tampilkan teks bukti")
    args = cli.parse_args()
    from app.ingest import fetch, read_snapshot
    from requests import RequestException

    try:
        if args.command == "fetch":
            counts = fetch(args.snapshot, args.offline)
        elif args.command == "verify":
            counts = {key: len(rows) for key, rows in read_snapshot(args.snapshot).items()}
        elif args.command == "build":
            from app.index import build

            counts = build(args.snapshot, args.offline)
        else:
            return inspect_index(args)
    except (OSError, ValueError, KeyError, RequestException) as error:
        cli.error(str(error))
    for name, total in counts.items():
        print(f"{name}: {total}")


if __name__ == "__main__":
    main()
