#!/usr/bin/env python3
"""Run no-allocator core and kernel vectors in Wasm and emulated Cortex-M4."""
import json
import os
import re
import tempfile
from pathlib import Path

from portable_link import ARM, WASM, link_wasm, symbols, tools
from process_limits import run_bounded

ROOT = Path(__file__).resolve().parents[1]
ENTRY = 'verify_checkpoint'
CASES = [0, 1, 2, *(x + delta for x in (4096, 32768, 65536, 131072, 262144)
                    for delta in (-1, 0, 1)), 0xfffffffe, 0xffffffff]


def build(work, target, package):
    archive = work / (package + '-' + target + '.a')
    packages = ['runasmidja-core']
    if package != packages[0]:
        packages.append(package)
    flags = [x for name in packages for x in ('-p', name)]
    run_bounded('cargo', 'build', '--offline', '--locked', '--no-default-features',
                '--release', '--target', target, '--target-dir', work, *flags)
    release = work / target / 'release'
    externs = []
    for name in packages:
        identifier = name.replace('-', '_')
        library = release / f'lib{identifier}.rlib'
        externs.extend(('--extern', f'{identifier}={library}'))
    run_bounded('rustc', f'crates/{package}/tests/portable.rs', '--edition=2024',
                '--crate-name=runasmidja_vectors', '--crate-type=staticlib', '--target', target,
                '-L', f'dependency={release / "deps"}', *externs, '-Clink-dead-code',
                '-Copt-level=s', '-Cpanic=abort', '-Coverflow-checks=yes', '-Ccodegen-units=1',
                '-o', archive)
    return archive


def check_wasm(work, directory, package):
    wasm = work / 'vectors.wasm'
    exported = link_wasm(directory, build(work, WASM, package), [ENTRY], wasm)
    run_bounded('node', '-e', """
        const moduleBytes = require('node:fs').readFileSync(process.argv[1]);
        const compiled = new WebAssembly.Module(moduleBytes);
        if (WebAssembly.Module.imports(compiled).length) throw Error('Unexpected import');
        const verify = new WebAssembly.Instance(compiled).exports[process.argv[2]];
        for (const n of JSON.parse(process.argv[3])) {
            if (verify(n) !== 32) throw Error('Wasm vector failed');
        }
    """, wasm, exported[ENTRY], json.dumps(CASES), timeout=10)


def check_thumb(work, directory, package):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB
    from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_SP,
                                   UC_ARM_REG_PC, UC_CPU_ARM_CORTEX_M4)
    archive = build(work, ARM, package)
    symbol = symbols(directory, archive, [ENTRY])[ENTRY]
    linker = work / 'thumb.ld'
    linker.write_text("""
        SECTIONS {
            . = 0x10000;
            .text : { *(.text*) }
            .rodata : { *(.rodata*) }
            .data : { *(.data*) }
            .bss : { *(.bss*) }
            /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
        }
    """)
    elf, raw = work / 'vectors.elf', work / 'vectors.bin'
    run_bounded(directory / 'rust-lld', '-flavor', 'gnu', '-m', 'armelf', '--gc-sections',
                '--entry=' + symbol, '-T', linker, '-o', elf, archive)
    listing = run_bounded(directory / 'llvm-nm', elf).stdout
    entry = re.findall(r'^([0-9a-fA-F]+) [tT] ' + re.escape(symbol) + '$', listing, re.MULTILINE)
    if len(entry) != 1:
        raise RuntimeError('Missing ARM entry point')
    run_bounded(directory / 'llvm-objcopy', '-O', 'binary', elf, raw)
    base, stop, ram, stack = 0x10000, 0x100000, 0x20000000, 256 * 1024
    if not 0 < raw.stat().st_size < stop - base:
        raise RuntimeError('Bad Thumb image size')
    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    machine.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
    machine.mem_map(base, stop)
    machine.mem_write(base, raw.read_bytes())
    machine.mem_map(ram, stack)
    for n in CASES:
        machine.reg_write(UC_ARM_REG_SP, ram + stack)
        machine.reg_write(UC_ARM_REG_LR, stop | 1)
        machine.reg_write(UC_ARM_REG_R0, n)
        machine.emu_start(int(entry[0], 16) | 1, stop, timeout=1_000_000, count=5_000_000)
        if machine.reg_read(UC_ARM_REG_PC) != stop or machine.reg_read(UC_ARM_REG_R0) != 32:
            raise RuntimeError(f'Thumb vector failed for {n}')


if __name__ == '__main__':
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory() as temp:
        for target, check in ((WASM, check_wasm), (ARM, check_thumb)):
            for package in ('runasmidja-core', 'runasmidja-kernel'):
                check(Path(temp), tools(), package)
                print(f'{package} on {target} passed {len(CASES)} vectors')
