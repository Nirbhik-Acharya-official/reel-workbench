#!/bin/sh
set -eu

install_workbench() {
    temporary_dir=$(mktemp -d)
    trap 'rm -rf "$temporary_dir"' EXIT
    curl -fsSL --retry 3 https://codeload.github.com/Nirbhik-Acharya-official/reel-workbench/tar.gz/refs/heads/main -o "$temporary_dir/source.tar.gz"
    tar -xzf "$temporary_dir/source.tar.gz" -C "$temporary_dir"
    source_dir="$temporary_dir/reel-workbench-main"
    if command -v uv >/dev/null 2>&1; then
        uv run --no-project --python 3.12 "$source_dir/install.py" "$@"
    elif command -v python3 >/dev/null 2>&1 && python3 -c 'import sys, ensurepip; assert sys.version_info >= (3,9)' 2>/dev/null; then
        python3 "$source_dir/install.py" "$@"
    else
        # Provision a temporary, checksum-pinned uv for machines without Python or venv.
        case "$(uname -s)-$(uname -m)" in
            Darwin-arm64) arch=aarch64-apple-darwin; sha=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1 ;;
            Darwin-x86_64) arch=x86_64-apple-darwin; sha=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45 ;;
            Linux-x86_64) arch=x86_64-unknown-linux-gnu; sha=5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9 ;;
            Linux-aarch64) arch=aarch64-unknown-linux-gnu; sha=8c02faed8eca1fba99194a9ee56c4795ff78d894bb28559cc2898257d7a88fef ;;
            *) echo "Install Python 3.9+ with venv support or uv, then repeat this command." >&2; exit 1 ;;
        esac
        archive="$temporary_dir/uv.tar.gz"
        curl -fsSL --retry 3 "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-$arch.tar.gz" -o "$archive"
        if command -v sha256sum >/dev/null 2>&1; then
            printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
        else
            printf '%s  %s\n' "$sha" "$archive" | shasum -a 256 -c -
        fi
        tar -xzf "$archive" -C "$temporary_dir" "uv-$arch/uv"
        "$temporary_dir/uv-$arch/uv" run --no-project --python 3.12 "$source_dir/install.py" "$@"
    fi
}
install_workbench "$@"
