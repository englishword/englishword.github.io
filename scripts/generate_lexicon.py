#!/usr/bin/env python3
"""Refresh Search JSON and lexicon metadata from the installed Lingose snapshot."""
from lingose_data import load_entries, write_metadata
from lingose_to_json import write_data


def main():
    entries, metadata = load_entries()
    write_data(entries)
    write_metadata(metadata)
    print(f"Lingose {metadata['package_version']}: {metadata['count']:,} entries")
    print(f"runtime.sqlite SHA-256: {metadata['runtime_sha256']}")


if __name__ == '__main__':
    main()
