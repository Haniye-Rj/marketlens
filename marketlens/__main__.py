"""
The single entry point of MarketLens. Run from the project folder:

    python -m marketlens --help
    python -m marketlens search "supply chain risks"
"""

import argparse

from marketlens.pipeline import ask, download, ingest, search

# command name -> (module, help text)
# Every module has add_arguments(parser) and run(args).
COMMANDS = {
    "ingest": (ingest, "get company data from SEC EDGAR"),
    "download": (download, "download the 10-K reports"),
    "search": (search, "search the 10-K text stored in BigQuery"),
    "ask": (ask, "ask questions about your data (uses an LLM)"),
}


def main():
    parser = argparse.ArgumentParser(prog="python -m marketlens")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, (module, help_text) in COMMANDS.items():
        command_parser = subparsers.add_parser(name, help=help_text)
        module.add_arguments(command_parser)

    args = parser.parse_args()
    module, _ = COMMANDS[args.command]
    module.run(args)


if __name__ == "__main__":
    main()
