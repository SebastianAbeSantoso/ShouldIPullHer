import argparse
import json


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
        if index.extraction["pending"]:
            print(f"Graf parsial. {index.extraction['pending']} entri belum diproses.")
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
    extractor = commands.add_parser("extract", help="Ekstrak efek dengan model bahasa")
    extractor.add_argument("--record", action="append", help="ID entri, boleh diulang")
    extractor.add_argument("--refresh", action="store_true", help="Abaikan hasil ekstraksi lama")
    extractor.add_argument("--single-pass", action="store_true", help="Satu respons per entri tanpa koreksi kedua")
    extractor.add_argument("--preview", action="store_true", help="Tampilkan prompt dan pilihan efek tanpa memanggil model")
    builder = commands.add_parser("build", help="Bangun indeks FAISS dan graf")
    builder.add_argument("--offline", action="store_true", help="Gunakan model lokal")
    builder.add_argument("--allow-partial", action="store_true", help="Izinkan graf yang belum lengkap")
    search = commands.add_parser("search", help="Cari bukti dengan MiniLM dan FAISS")
    retrieval = commands.add_parser("retrieve", help="Telusuri bukti dengan perencana atau urutan tindakan")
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
    for command in (extractor, builder, search, graph, retrieval):
        command.add_argument("--snapshot", required=True, help="Versi data (YYYY-MM-DD)")
    for command in (search, graph):
        command.add_argument("--full", action="store_true", help="Tampilkan teks bukti")
    args = cli.parse_args()
    from app.ingest import fetch, read_snapshot
    from requests import RequestException

    try:
        if args.command == "retrieve":
            return retrieve(args)
        if args.command == "fetch":
            counts = fetch(args.snapshot, args.offline)
        elif args.command == "verify":
            counts = {key: len(rows) for key, rows in read_snapshot(args.snapshot).items()}
        elif args.command == "extract":
            from app.effects import extract

            counts = extract(args.snapshot, args.record, args.refresh, args.preview, args.single_pass)
        elif args.command == "build":
            from app.index import build

            counts = build(args.snapshot, args.offline, args.allow_partial)
        else:
            return inspect_index(args)
    except (OSError, ValueError, KeyError, RequestException) as error:
        cli.error(str(error))
    for name, total in counts.items():
        print(f"{name}: {total}")


if __name__ == "__main__":
    main()
