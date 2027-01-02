"""Compiler-backed no_std/no-allocator consumers; source comments are irrelevant."""
import json
import subprocess
import tempfile
from pathlib import Path
from cargo_policy import ROOT, metadata, compiler_environment

TARGETS = ('native', 'thumbv7em-none-eabihf', 'wasm32-unknown-unknown')
MODES = ('none', 'default', 'all')


def consumer(root, packages, target, mode, *, alloc=False, target_dir=None):
    """Compile an independent consumer; return diagnostics to the test caller."""
    if target not in TARGETS or mode not in MODES:
        raise ValueError('unsupported consumer profile')
    parent = Path(root) / '.local/portable-consumers'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as folder:
        path = Path(folder)
        dependencies = []
        imports = []
        for p in packages:
            name = p['name']
            spec = {'path': str(Path(p['manifest_path']).parent),
                    'default-features': mode == 'default'}
            fields = [f'{key} = {json.dumps(value)}' for key, value in spec.items()]
            if mode == 'all':
                fields.append('features = ' + json.dumps(sorted(p['features'])))
            dependencies.append(name + ' = { ' + ', '.join(fields) + ' }')
            imports.append('extern crate ' + name.replace('-', '_') + ';')
        kind = '[lib]\npath = "consumer.rs"\n' if alloc else '[[bin]]\nname = "consumer"\npath = "consumer.rs"\n'
        manifest = ('[workspace]\n[package]\nname = "runasmidja-portable-consumer"\n'
                    'version = "0.0.0"\nedition = "2024"\npublish = false\n' + kind +
                    '[profile.dev]\npanic = "abort"\n[dependencies]\n' + '\n'.join(dependencies))
        (path / 'Cargo.toml').write_text(manifest)
        source = '#![no_std]\n#![forbid(unsafe_code)]\n'
        if not alloc:
            source += '#![no_main]\n'
        # Even a library consumer must reject accidental std linkage. The
        # deliberately unique panic handler catches native and Wasm leakage.
        source += '#[panic_handler]\nfn panic(_: &core::panic::PanicInfo) -> ! { loop {} }\n'
        (path / 'consumer.rs').write_text(source + '\n'.join(imports) + '\n')
        args = ['cargo', 'check', '--offline', '--manifest-path', str(path / 'Cargo.toml')]
        if target != 'native':
            args += ['--target', target]
        env = compiler_environment()
        env['CARGO_TARGET_DIR'] = str(target_dir or (Path(root) / 'target/portable-consumers'))
        # Do not let ambient flags supply a fake allocator or disable policy lints.
        for name in ('RUSTFLAGS', 'CARGO_ENCODED_RUSTFLAGS', 'RUSTC_WRAPPER', 'RUSTC_WORKSPACE_WRAPPER'):
            env.pop(name, None)
        return subprocess.run(args, cwd=root, env=env, text=True, capture_output=True, timeout=120)


def groups(packages, rules):
    """Keep the unified no-alloc check when the first alloc package joins."""
    def allows_alloc(p):
        return rules[p['name'] + '@' + p['version']]['profile'] == 'alloc'

    for p in packages:
        yield [p], allows_alloc(p)
    fixed = [p for p in packages if not allows_alloc(p)]
    if len(fixed) > 1:
        yield fixed, False
    if len(packages) > 1 and len(fixed) != len(packages):
        yield packages, True


def check(root=ROOT):
    rules = json.loads((Path(root) / 'docs/cargo-policy.json').read_text())['packages']
    packages = [p for p in metadata(root, '--all-features')['packages']
                if p['source'] is None and rules[p['name'] + '@' + p['version']]['profile'] != 'std']
    for target in TARGETS:
        for mode in MODES:
            # Individually prevents a workspace peer hiding a missing feature;
            # jointly detects actual unified std/alloc linkage.
            for group, alloc in groups(packages, rules):
                result = consumer(root, group, target, mode, alloc=alloc)
                if result.returncode:
                    raise RuntimeError(f'Portable consumer failed ({target}/{mode}):\n{result.stderr}')
    print('Independent/joint default/no-default/all-feature native/bare-metal/Wasm consumers: PASS')


if __name__ == '__main__':
    check()
