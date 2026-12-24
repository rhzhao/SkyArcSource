from pathlib import Path
p=Path('collect232.py')
s=p.read_text().replace('Call check after the original authorization, certified(232), export and two readbacks.\nThen store returned fields plus hashes. Recheck with receipt=True before comparison.', '''Only inspect closed, externally pinned archives. No permission to launch, install or time.
There is no certified real 232 package here. The supplied bundle is a synthetic test.''')
s=s.replace("import runpy\n\nCLOCK=runpy.run_path(str(Path(__file__).resolve().with_name('chronology232.py')))", '''VALIDATOR_SHA='c5192ff0a387569a406ba26932d2c44ac8cd0d98c583c7b49634b3f590dbb834'
TEST_BUNDLE_SHA='a85259afedc1f53db81e8a8c975a1ba44b0200476adaf5c907ac32bf134e15e4'
CLOCK_SHA='ee044e7adf036d2e207120c657d6d1b8d5ddcbf71aee5125eef00889a6ff1fcf'
UNIFORM_SHA='d666e5c2944d39f812b7f783f8e32cc92b694098479529100c22e6a679621c02'
''')
s=s.replace('return file.is_file() and not file.is_symlink()', '''return file.is_file() and not file.is_symlink() and file.stat().st_nlink==1


def sibling(name,sha):
    path=Path(__file__).resolve().with_name(name)
    require(regular(path),'Missing or linked v8 module')
    raw=path.read_bytes()
    require(digest(raw)==sha,'Changed v8 module '+name)
    module={'__file__':str(path),'__name__':'_arc07_offline_v8'}
    exec(compile(raw,str(path),'exec'),module)
    return module


CLOCK=sibling('chronology232.py',CLOCK_SHA)
UNIFORM=sibling('uniforms232.py',UNIFORM_SHA)''')
s=s.replace("require(isinstance(candidate,str) and re.fullmatch(r'F[A-Z][A-Z0-9]?',candidate)\n            and candidate not in ('FS','FW','FC'), 'Invalid candidate')","require(candidate=='FN','Unreviewed v7 arm')")
s=s.replace("require(digest(code)==sha,'Changed validator')","require(digest(code)==sha==VALIDATOR_SHA and candidate=='FN','Changed or unapproved v7 validator')")
s=s.replace("require(bundle['build']==232 and bundle['version']=='0.10.39' and set(bundle['arms'])=={candidate}", """require(candidate=='FN' and type(bundle['build']) is int and bundle['build']==232 and
            bundle['version']=='0.10.39' and type(bundle['arms']) is dict and set(bundle['arms'])=={candidate}""")
s=s.replace("require(pins['F']==f and re.fullmatch(r'[a-f0-9]{64}',pins[candidate]) and","require(set(pins)=={'F',candidate} and pins['F']==f and CLOCK['is_sha'](pins[candidate]) and")
s=s.replace("def check(folder, *, bundle, validator, validator_sha256, expected_pin, debits=None, candidate='FN', receipt=False):", '''def exact_record(record,result,inputs):
    # Canonical JSON distinguishes false, 0 and 0.0, recursively. Parsing also
    # rejects duplicate keys and non-finite tokens in the frozen v7 strict parser.
    require(type(record) is dict and set(record)==set(result)|{'hashes'},'Unexpected receipt keys')
    require(record['hashes']==inputs,'Incomplete, stale or damaged receipt')
    require(CLOCK['canonical'](record)==CLOCK['canonical'](dict(result,hashes=inputs)),
            'Receipt value or type changed')


def profile(bundle,package_sha,approved_bundle_sha256,expected_pin):
    fixture=bundle.get('synthetic',False)
    require(type(fixture) is bool and package_sha==approved_bundle_sha256,'Unpinned or changed bundle')
    require((package_sha==TEST_BUNDLE_SHA) is fixture and
            (expected_pin=='0'*64) is fixture,'Synthetic identity mismatch')
    if not fixture:
        require('synthetic' not in bundle,'Synthetic field in production manifest')
    return fixture


def controller_schema(spec,before,after,ended,fixture):
    extra={'synthetic'} if fixture else set()
    fields={'at','build','bundle','connection','matched','pin','version'}
    require(all(set(x)==fields|extra and type(x['build']) is int for x in (before,after))
            and set(ended)=={'at','epoch'}|extra and
            set(spec)=={'at','args','arm','build','kind','label','period'}|extra|({'source'} if fixture else set()),
            'Unexpected controller keys or types')
    if fixture:
        require(type(spec['source']) is str and spec['source'] and '-TEST-' in spec['label'],
                'Synthetic source or run label missing')
    else:
        require('-TEST-' not in spec['label'],'Test label on production data')


def app_schema(app,fixture):
    lab=app['lab']
    require(('synthetic' in app) is fixture and type(app['schema']) is int and
            type(app['startup_ms']) in (int,float) and
            all(type(app[k]) is int for k in ('process_peak_bytes','end_footprint_bytes')) and
            set(lab)==set('actual content libs partial post requested resources rt schema seal seal_version table'.split())
            and type(lab['schema']) is int and type(lab['seal_version']) is int and
            all(set(item)=={'id','origin','sha256','loaded','note','error'} and type(item['id']) is int
                for item in lab['libs'].values()),'Unexpected app keys or types')


def check(folder, *, bundle, validator, validator_sha256, expected_pin, debits=None, candidate='FN',
          approved_bundle_sha256=None, ledger_sha256=None, receipt=False):''')
s=s.replace("    n=pinned(validator,validator_sha256,candidate)","    fixture=profile(bundle,package_sha,approved_bundle_sha256,expected_pin)\n    n=pinned(validator,validator_sha256,candidate)")
s=s.replace("    require(all(x['build']==232","    controller_schema(spec,before,after,ended,fixture)\n    require(all(x['build']==232")
s=s.replace("""    fixture=bundle.get('synthetic',False)
    if fixture is not True or debits is not None:
        wall['debit']=CLOCK['debit'](folder,wall,debits)""", """    wall['debit']=CLOCK['debit'](folder,wall,debits,ledger_sha256)
    # Compare the full external end value, not only the rounded microsecond.
    trusted_end=debits[wall['debit']['ordinal']-1]['ended']
    require(CLOCK['canonical'](trusted_end)==CLOCK['canonical']({k:ended[k] for k in ('at','epoch')}),
            'Changed launch end value')""")
s=s.replace("    require(type(fixture) is bool and all(x.get('synthetic',False) is fixture", "    app_schema(app,fixture)\n    require(type(fixture) is bool and all(x.get('synthetic',False) is fixture")
s=s.replace("    _,chronology=telemetry(selected)", "    rows,chronology=telemetry(selected)")
s=s.replace("    if v['missing_callbacks']:exclusions.append('missing callback')", """    lead=chronology['drawables']['lead']
    # Maximum observed over 21 old photo archives. New outliers stop review.
    if lead['skips']>4 or lead['undisplayed']>4:
        exclusions.append('abnormal warm-up retries or missing displays')
    if v['missing_callbacks']:exclusions.append('missing callback')""")
s=s.replace("    if has_record:\n        record=load(folder/'record.json')\n        require(record.get('hashes')==hashes(folder),'Incomplete, stale or damaged receipt')\n        require(all(record.get(k)==value for k,value in result.items()),'Receipt summary changed')", """    if kind=='nora-photos':
        result['uniforms_v8']=UNIFORM['packet'](folder,n,period,rows)
    # External controller snapshot must cover the original transcript, timing
    # metadata, device output and all file contents, including motion subpaths.
    inputs=hashes(folder)
    require(CLOCK['seal'](inputs)==wall['debit']['snapshot_sha256'],
            'Original transcript or external export snapshot changed')
    result.update(contract='E1-v8-offline',clock_module=CLOCK_SHA,uniform_module=UNIFORM_SHA,
                  manifest_in_launch=kind=='nora-photos',device_repeat_authenticated=False,
                  source_authenticated=False,install_permitted=False)
    if has_record:
        exact_record(load(folder/'record.json'),result,inputs)""")
p.write_text(s)
