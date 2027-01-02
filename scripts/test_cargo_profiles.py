"""Real Cargo and compiler regressions for independently reviewed profiles."""
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from cargo_policy import metadata, validate, declarations, relative, compiler_environment
from portable_consumers import consumer, groups


class CargoProfiles(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'Cargo.toml').write_text('[workspace]\nmembers=["leaf","adapter"]\nresolver="3"\n'
            '[workspace.lints.rust]\nunsafe_code="forbid"\n'
            '[profile.release]\noverflow-checks=true\npanic="abort"\ntrim-paths="all"\nstrip="symbols"\n')
        for name in ('leaf', 'adapter'):
            folder = self.root / name
            (folder / 'src').mkdir(parents=True)
            (folder / 'Cargo.toml').write_text(f'[package]\nname="{name}"\nversion="0.1.0"\nedition="2024"\npublish=false\n'
                '[lints]\nworkspace=true\n')
            (folder / 'src/lib.rs').write_text('#![no_std]\npub struct Value;\n')
        self.refresh()

    def refresh(self):
        subprocess.run(['cargo', 'generate-lockfile', '--offline'], cwd=self.root, check=True,
                       capture_output=True, timeout=30, env=compiler_environment())
        self.data = metadata(self.root, '--all-features')
        self.policy = {'schema': 1, 'packages': {p['name']+'@'+p['version']:
            {'profile': 'no-alloc', 'path': relative(self.root, Path(p['manifest_path']).parent),
             'source': p['source'], 'features': p['features'], 'dependencies': declarations(self.root,p),
             'build_script': False} for p in self.data['packages']}}

    def package(self, name='leaf'):
        return next(p for p in self.data['packages'] if p['name']==name)

    def compile(self, source, success, *, mode='none', alloc=False, target='native'):
        (self.root / 'leaf/src/lib.rs').write_text(source)
        result = consumer(self.root, [self.package()], target, mode, alloc=alloc)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stderr

    def test_real_native_baremetal_and_wasm_no_alloc_consumer(self):
        validate(self.root, self.data, self.policy)
        for target in ('native','thumbv7em-none-eabihf','wasm32-unknown-unknown'):
            self.compile('#![no_std]\npub struct Value;', True, target=target)

    def test_comment_spoof_and_conditional_native_std_reject(self):
        self.compile('// #![no_std]\npub struct Value;', False)
        self.compile('#![cfg_attr(target_arch="arm", no_std)]\npub struct Value;', False)
        self.compile('#![no_std]\nextern crate std;', False)

    def test_alloc_is_not_admitted_as_no_alloc(self):
        source = '#![no_std]\nextern crate alloc;\npub fn owned() -> alloc::vec::Vec<u8> { alloc::vec::Vec::new() }'
        self.assertIn('allocator', self.compile(source, False))
        for target in ('native','thumbv7em-none-eabihf','wasm32-unknown-unknown'):
            self.compile(source, True, alloc=True, target=target)

    def test_alloc_consumers_cannot_pull_native_or_wasm_std(self):
        for target in ('native', 'wasm32-unknown-unknown'):
            with self.subTest(target=target):
                stderr = self.compile('#![no_std]\nextern crate std;', False, alloc=True, target=target)
                self.assertIn('panic_impl', stderr)

    def test_alloc_peer_does_not_hide_unified_heap_dependency(self):
        leaf = self.root / 'leaf'
        adapter = self.root / 'adapter'
        with (leaf / 'Cargo.toml').open('a') as f:
            f.write('[features]\nheap=[]\n')
        with (adapter / 'Cargo.toml').open('a') as f:
            f.write('[dependencies]\nleaf={path="../leaf",features=["heap"]}\n')
        (leaf / 'src/lib.rs').write_text('#![no_std]\n#[cfg(feature="heap")] extern crate alloc;')
        self.refresh()
        # A third, unrelated alloc-profile package must not soften this check.
        rules = self.policy['packages'].copy()
        rules['compiler@0.1.0'] = {'profile': 'alloc'}
        packages = [self.package(), self.package('adapter'), {'name': 'compiler', 'version': '0.1.0'}]
        joint = [(g, a) for g, a in groups(packages, rules) if len(g) > 1]
        self.assertEqual(joint, [(packages[:2], False), (packages, True)])
        self.assertIn('allocator', consumer(self.root, joint[0][0], 'native', 'none').stderr)

    def test_inherited_unsafe_forbid_is_enforced_by_compiler(self):
        self.compile('#![no_std]\n#[allow(unsafe_code)]\npub unsafe fn unchecked() {}', False)
        p=self.root/'leaf/Cargo.toml';p.write_text(p.read_text().replace('workspace=true','unsafe_code="allow"'))
        with self.assertRaisesRegex(ValueError,'inherit'):validate(self.root,self.data,self.policy)

    def test_inherited_panic_and_debug_lints_reject_real_calls(self):
        real = (Path(__file__).resolve().parents[1] / 'Cargo.toml').read_text()
        section = real.split('[workspace.lints.clippy]\n', 1)[1].split('\n[', 1)[0]
        with (self.root / 'Cargo.toml').open('a') as manifest:
            manifest.write('\n[workspace.lints.clippy]\n' + section)
        (self.root / 'leaf/src/lib.rs').write_text(
            'pub fn bad(x: Option<u32>) { let _ = x.unwrap(); let _ = x.expect("x"); '
            'dbg!(x); panic!("x"); }\n')
        check = subprocess.run(['cargo', 'clippy', '--locked', '--offline', '--message-format=json'],
                               cwd=self.root, capture_output=True, text=True, timeout=60, env=compiler_environment())
        self.assertNotEqual(check.returncode, 0)
        diagnostics = [item['message'] for item in map(json.loads, check.stdout.splitlines())
                       if item['reason'] == 'compiler-message']
        denied = {item['code']['code'] for item in diagnostics if item['code'] and item['level'] == 'error'}
        for name in ('unwrap_used', 'expect_used', 'panic', 'dbg_macro'):
            self.assertIn('clippy::' + name, denied)

    def test_workspace_lint_cannot_be_downgraded(self):
        p=self.root/'Cargo.toml';p.write_text(p.read_text().replace('"forbid"','"warn"'))
        with self.assertRaisesRegex(ValueError,'forbid'):validate(self.root,self.data,self.policy)

    def test_release_profile_and_edition_drift(self):
        manifest = self.root / 'Cargo.toml'
        original = manifest.read_text()
        for before, after in [('true', 'false'), ('abort', 'unwind'), ('"all"', '"none"'),
                              ('"symbols"', '"none"'), ('"symbols"', '"symbols"\n[profile.release.package.leaf]\noverflow-checks=false')]:
            manifest.write_text(original.replace(before, after))
            with self.subTest(before=before), self.assertRaisesRegex(ValueError, 'release safety'):
                validate(self.root, self.data, self.policy)
        manifest.write_text(original)
        self.package()['edition'] = '2021'
        with self.assertRaisesRegex(ValueError, 'edition'):
            validate(self.root, self.data, self.policy)

    def test_boolean_schema_and_duplicate_resolutions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'schema'):
            validate(self.root, self.data, {**self.policy, 'schema': True})
        duplicate = copy.deepcopy(self.package())
        duplicate['id'] += '-changed'
        with self.assertRaisesRegex(ValueError, 'reviewed packages'):
            validate(self.root, {**self.data, 'packages': self.data['packages'] + [duplicate]}, self.policy)
        self.data['resolve']['nodes'].append(self.data['resolve']['nodes'][0])
        with self.assertRaisesRegex(ValueError, 'incomplete resolved'):
            validate(self.root, self.data, self.policy)

    def test_all_dependency_kinds_targets_and_features_need_review(self):
        leaf=self.package()
        for kind in (None,'dev','build'):
            for target in (None,'cfg(windows)'):
                for optional in (False,True):
                    data=copy.deepcopy(self.data);p=next(x for x in data['packages'] if x['name']=='leaf')
                    p['dependencies'].append({'name':'adapter','kind':kind,'target':target,'optional':optional,
                        'uses_default_features':False,'features':[],'req':'*','source':None,'path':str(self.root/'adapter')})
                    with self.subTest(kind=kind,target=target,optional=optional), self.assertRaisesRegex(ValueError,'unreviewed'):
                        validate(self.root,data,self.policy)
        for features in ({'default':['std'],'std':[]},{'alloc':[]},{'new':[]}):
            data=copy.deepcopy(self.data);next(p for p in data['packages'] if p['name']=='leaf')['features']=features
            with self.assertRaisesRegex(ValueError,'unreviewed'):validate(self.root,data,self.policy)
        self.assertEqual(leaf['features'],{})

    def test_reviewed_host_adapter_and_portable_provider(self):
        p=self.root/'adapter/Cargo.toml';p.write_text(p.read_text()+'[dependencies]\nleaf={path="../leaf",default-features=false}\n')
        self.refresh();self.policy['packages']['adapter@0.1.0']['profile']='std'
        (self.root/'adapter/src/lib.rs').write_text('pub fn owned() -> String { String::new() }')
        validate(self.root,self.data,self.policy)
        result=consumer(self.root,[self.package('adapter')],'native','none')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('panic_impl',result.stderr)
        # Portable -> portable provider is explicitly accepted; same edge -> std rejects.
        self.policy['packages']['adapter@0.1.0']['profile']='no-alloc'
        self.policy['packages']['leaf@0.1.0']['profile']='std'
        with self.assertRaisesRegex(ValueError,'profile'):validate(self.root,self.data,self.policy)
        self.policy['packages']['leaf@0.1.0']['profile']='no-alloc'
        validate(self.root,self.data,self.policy)

    def test_default_and_unified_feature_linkage_is_not_hidden(self):
        p=self.root/'leaf/Cargo.toml';p.write_text(p.read_text()+'[features]\ndefault=["alloc"]\nalloc=[]\n')
        self.refresh();source='#![no_std]\n#[cfg(feature="alloc")] extern crate alloc;'
        self.compile(source,True,mode='none');self.compile(source,False,mode='default');self.compile(source,False,mode='all')
        p=self.root/'adapter/Cargo.toml';p.write_text(p.read_text()+'[dependencies]\nleaf={path="../leaf",default-features=false,features=["alloc"]}\n')
        self.refresh()
        result=consumer(self.root,[self.package('leaf'),self.package('adapter')],'native','none')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('allocator',result.stderr)

    def test_build_scripts_and_unreviewed_packages_reject(self):
        data=copy.deepcopy(self.data);data['packages'][0]['targets'].append({'kind':['custom-build']})
        with self.assertRaisesRegex(ValueError,'build script'):validate(self.root,data,self.policy)
        policy=copy.deepcopy(self.policy);del policy['packages']['leaf@0.1.0']
        with self.assertRaisesRegex(ValueError,'packages'):validate(self.root,self.data,policy)

    def test_public_contract_compiles_without_host_types(self):
        self.compile('#![no_std]\npub struct Value { pub offset: u64 }',True)
        self.compile('#![no_std]\npub struct Value { pub host: std::string::String }',False)

    def test_incomplete_resolved_graph_rejects(self):
        data=copy.deepcopy(self.data);data['resolve']['nodes'].pop()
        with self.assertRaisesRegex(ValueError,'incomplete'):validate(self.root,data,self.policy)
