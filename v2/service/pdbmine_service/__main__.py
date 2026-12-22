"""pdbmine-service: `index` builds the query index for a release, `serve` runs the web service."""
import argparse
import logging


def main():
    ap = argparse.ArgumentParser(prog="pdbmine_service", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("index", help="build the query index for a release")
    i.add_argument("--release", required=True, help="a release directory, e.g. RELEASES/current")
    i.add_argument("--out", required=True, help="index directory; gets <release>/ and current")
    i.add_argument("--keep", type=int, default=1, help="older indexes to keep")
    s = sub.add_parser("serve", help="run the web service")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8077)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.cmd == "index":
        from .index import build
        build(args.release, args.out, args.keep)
    else:
        import uvicorn

        from .app import create_app
        from .config import Config
        # One process: the arrays are shared memory maps and numpy releases the interpreter lock
        cfg = Config()
        uvicorn.run(create_app(cfg), host=args.host, port=args.port, log_level="info", server_header=False,
                    limit_concurrency=cfg.max_connections)


if __name__ == "__main__":
    main()
