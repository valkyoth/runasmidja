"""Link explicitly selected Rust C ABI functions without global-name overrides."""
import re
from pathlib import Path

from process_limits import run_bounded

WASM = 'wasm32-unknown-unknown'
ARM = 'thumbv7em-none-eabihf'


def tools():
    host = re.search(r'^host: (\S+)$', run_bounded('rustc', '-vV').stdout, re.MULTILINE)
    if host is None:
        raise RuntimeError('Missing Rust host triple')
    sysroot = Path(run_bounded('rustc', '--print', 'sysroot').stdout.strip())
    directory = sysroot / 'lib/rustlib' / host[1] / 'bin'
    if not (directory / 'llvm-nm').is_file():
        raise RuntimeError('Install the matching rustup llvm-tools component')
    return directory


def function_symbols(listing, names):
    """Match complete names in the pinned compiler's v0 mangling, reject ambiguity."""
    found = {}
    for name in names:
        if not re.fullmatch('[a-z][a-z0-9_]+', name) or name in found:
            raise ValueError('Invalid entry point name')
        suffix = str(len(name)) + name
        matches = [symbol for symbol in re.findall(
            r'^[0-9a-fA-F]+ T (_R[a-zA-Z0-9_]+)$', listing, re.MULTILINE)
            if symbol.endswith(suffix)]
        if len(matches) != 1:
            raise RuntimeError(f'Expected exactly one exported Rust function for {name}')
        found[name] = matches[0]
    return found


def symbols(directory, archive, names):
    listing = run_bounded(directory / 'llvm-nm', '--defined-only', '--extern-only',
                          archive, output_limit=4 * 1024 * 1024).stdout
    return function_symbols(listing, names)


def link_wasm(directory, archive, names, output, memory=2 * 1024 * 1024):
    exports = symbols(directory, archive, names)
    run_bounded(directory / 'rust-lld', '-flavor', 'wasm', '--no-entry', '--strip-all',
                f'--initial-memory={memory}', f'--max-memory={memory}',
                *('--export=' + symbol for symbol in exports.values()),
                '-o', output, archive)
    return exports
