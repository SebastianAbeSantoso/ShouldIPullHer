import argparse
import json


def ask(args):
    from app.answer import Conversation
    from app.embeddings import MiniLM
    from app.index import load
    from app.planner import Planner

    chat = Conversation(load(args.snapshot), MiniLM(offline=True), args.snapshot, args.budget,
                        Planner() if args.planner else None)
    query = args.query
    while True:
        if query is None:
            try:
                query = input("> ").strip()
            except EOFError:
                return
            if query == "/exit":
                return
            if query == "/reset":
                chat.reset()
                query = None
                continue
        if query:
            result = chat.ask(query, args.preview)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            elif args.preview:
                print(result["context"])
            else:
                print(result["answer"])
                for key, url in result["citations"].items():
                    print(f"[{key}] {url}")
        if args.query is not None:
            return
        query = None


def retrieve(args):
    from app.embeddings import MiniLM
    from app.index import load
    from app.planner import Planner, Replay
    from app.retrieval import Retrieval

    index = load(args.snapshot)
    model = MiniLM(offline=True)
    planner = Replay(args.action) if args.action else Planner()
    result = Retrieval(index, model, args.query, top_k=args.top_k, budget=args.budget).run(planner)
    result.update(snapshot=args.snapshot, extraction=index.extraction,
                  planner="replay" if args.action else planner.client.model)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for item in result["actions"]:
            print(">", item["action"] or item.get("error"))
        print(f'{result["reason"]} | {result["tokens"]}/{args.budget} token MiniLM')
        print(result["context"])
    return result


def inspect_index(args):
    from app.embeddings import MiniLM
    from app.graph import character_ids, neighbors
    from app.index import load

    index = load(args.snapshot)
    if args.command == "search":
        names = character_ids(index.graph, args.query)
        print("Entitas:", ", ".join(names) or "—")
        model = MiniLM(offline=True)
        if args.parent:
            for score, child, parent in index.search_parents(model, args.query, args.top_k):
                print(f"{score:.4f} [{parent.id}] via [{child.id}] {parent.title}")
                if args.full:
                    print(parent.text, parent.source, sep="\n")
            return
        for score, item in index.search(model, args.query, args.top_k):
            print(f"{score:.4f} [{item.id}] {item.title}")
            if args.full:
                print(item.text, item.source, sep="\n")
    else:
        for src, relation, dst, ids in neighbors(
            index.graph, args.node, args.relation, args.incoming,
            kind=args.kind, target=args.target, rarity=args.rarity,
        ):
            print(f"{src} --{relation}--> {dst} [{', '.join(ids)}]")
            if args.full:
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
    merger = commands.add_parser("consolidate", help="Combine a base snapshot with reviewed catalogs")
    merger.add_argument("--base", required=True)
    merger.add_argument("--snapshot", required=True)
    verifier = commands.add_parser("verify", help="Periksa versi data lokal tanpa internet")
    verifier.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    builder = commands.add_parser("build", help="Bangun indeks FAISS dan graf")
    builder.add_argument("--offline", action="store_true", help="Gunakan model lokal")
    search = commands.add_parser("search", help="Cari bukti dengan MiniLM dan FAISS")
    retrieval = commands.add_parser("retrieve", help="Telusuri bukti dengan perencana atau urutan tindakan")
    question = commands.add_parser("ask", help="Jawab pertanyaan atau buka sesi percakapan")
    question.add_argument("query", nargs="?")
    question.add_argument("--budget", type=int, default=2048)
    question.add_argument("--preview", action="store_true", help="Tampilkan bukti tanpa generator")
    question.add_argument("--planner", action="store_true", help="Pakai server perencana untuk memilih tindakan")
    question.add_argument("--json", action="store_true")
    retrieval.add_argument("query")
    retrieval.add_argument("--top-k", type=int, default=10)
    retrieval.add_argument("--budget", type=int, default=2048)
    retrieval.add_argument("--action", action="append", help="Putar ulang tindakan tanpa model, boleh diulang")
    retrieval.add_argument("--json", action="store_true", help="Tampilkan jejak dan sumber bukti")
    search.add_argument("query")
    search.add_argument("--top-k", type=int, default=10)
    search.add_argument("--parent", action="store_true", help="Tampilkan induk unik dari potongan terbaik")
    graph = commands.add_parser("graph", help="Periksa relasi satu simpul graf")
    graph.add_argument("--node", required=True)
    graph.add_argument("--relation", type=str.upper)
    graph.add_argument("--incoming", action="store_true")
    graph.add_argument("--kind", help="Jenis simpul tetangga, misalnya motive")
    graph.add_argument("--rarity", type=int, help="Jumlah bintang")
    graph.add_argument("--target", help="Penerima efek, misalnya team atau self")
    for command in (builder, search, graph, retrieval, question):
        command.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    for command in (search, graph):
        command.add_argument("--full", action="store_true", help="Tampilkan teks bukti")
    args = cli.parse_args()
    from app.ingest import fetch, read_snapshot
    from requests import RequestException

    try:
        if args.command == "ask":
            return ask(args)
        if args.command == "retrieve":
            return retrieve(args)
        if args.command == "consolidate":
            from app.ingest import consolidate
            counts = consolidate(read_snapshot(args.base), args.snapshot)
        elif args.command == "fetch":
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
