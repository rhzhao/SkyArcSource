"""python3 -B test_guard.py   CPU only: no compiler, GPU, cargo or host process."""
from pathlib import Path
import importlib.util, re, tempfile, unittest

HERE = Path(__file__).resolve().parent


def load(path):
    spec = importlib.util.spec_from_file_location(path.parent.name + path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


g, old = load(HERE / 'guard.py'), load(HERE.parent / 'r2/tags.py')
OLD, NEW = ((g.B / r / 'route.rs').read_bytes() for r in ('r1', 'r2'))
line = lambda h: f'test x ... MAC_SELECTOR,{h}\nMAC_LINK,P1B\n'


class Guard(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def refused(self, why, call, *a):
        with self.assertRaisesRegex(g.Refused, why): call(*a)

    def host(self, *parts, name='native04'):
        """A stand-in executable, with its own hash accepted."""
        p = self.dir / name
        p.write_bytes(b'\xcf\xfa\xed\xfe' + b'\0'.join(parts) + b'\0end')
        return p, {g.digest(p.read_bytes())}

    # Sealed by default
    def test_sealed(self):
        self.assertEqual(g.ACCEPTED, frozenset())
        for tag in ('Wc', 'Wcn'):
            for period in (0, 1):
                for binary in ('native01', 'native03', 'native04', 'native05'):
                    self.refused('sealed', g.config, tag, period, binary)
        self.refused('sealed', g.replay, 'a' * 64, line(g.R2))

    # Positive control: the refusals below are not caused by a gate that never opens
    def test_good_host_passes(self):
        p, ok = self.host(NEW)
        g.admit(p, ok)
        self.assertEqual(g.replay(*ok, line(g.R2) * 2, ok), g.B / 'r2/route.csv')

    # Unknown input
    def test_unknown_tag_period_host_name(self):
        for tag in ('W1', 'W0', 'Wb', 'Wm', 'Bc', 'Bcn', 'wc', 'WC', 'Wc ', 'e_Wc', 'Wcnn', '', None):
            self.refused('unknown tag', g.settings, tag, 0)
        for period in (-1, 2, True, False, 0.0, '0', None):
            self.refused('unknown period', g.settings, 'Wc', period)
        for binary in ('', '../archive/native03', 'a/b', '/x', '.', 'native04\n', None):
            self.refused('bad host', g.config, 'Wc', 0, binary)

    # Wrong host
    def test_native03_renamed(self):
        for real in ('native01', 'native03'):
            p = self.dir / real / 'native04'
            p.parent.mkdir()
            p.symlink_to(g.M / 'archive' / real)
            self.refused('withdrawn host', g.admit, p, set(g.WITHDRAWN))
        for sha in g.WITHDRAWN: self.refused('withdrawn host', g.replay, sha, line(g.R2), set(g.WITHDRAWN))

    def test_unlisted_changed_or_missing_host(self):
        p, ok = self.host(NEW)
        self.refused('not accepted', g.admit, p, {'a' * 64})
        p.write_bytes(p.read_bytes() + b'\0')
        self.refused('not accepted', g.admit, p, ok)
        self.refused('not accepted', g.replay, 'b' * 64, line(g.R2), ok)
        self.refused('no such host', g.admit, self.dir / 'none', ok)

    # Old selector, even when the file is called native04 and its hash was accepted by mistake
    def test_old_or_unproven_selector(self):
        self.refused('withdrawn R1', g.admit, *self.host(OLD))
        self.refused('withdrawn R1', g.admit, *self.host(OLD, NEW))
        self.refused('does not prove', g.admit, *self.host(b'mac_b_route.rs native04 r2'))
        self.refused('does not prove', g.admit, *self.host(g.R2.encode()))
        self.refused('does not prove', g.admit, *self.host(NEW.replace(b'SHARE: u64 = 20', b'SHARE: u64 = 21')))

    def test_log_must_report_r2_only(self):
        _, ok = self.host(NEW)
        for log in ('', 'MAC_LINK,native04,r2\n', line(g.R1), line(g.R2) + line(g.R1), line(''),
                    line(g.R2[:-1]), line(g.R2 + '0'), line(g.R2.upper())):
            self.refused('selector in the log', g.replay, *ok, log, ok)

    # Material keys
    def test_keys_equal_the_selector(self):
        body = re.search(r'fn kind\(m: u8\).*?_ => return None', NEW.decode(), re.S)[0]
        got = set()
        for arm in re.findall(r'^\s*([\d.=| ]+?) =>', body, re.M):
            for part in arm.split('|'):
                a, _, b = part.strip().partition('..=')
                got |= set(range(int(a), int(b or a) + 1))
        self.assertEqual(sum(1 << k for k in got), g.KEYS)

    def test_unknown_material_is_f(self):
        page = lambda *ks: sum(1 << k for k in ks)
        self.assertTrue(g.takes(page(0, 40, 67), g.KEYS))
        for k in range(68, 128): self.assertFalse(g.takes(page(0, 40, k), g.KEYS), k)
        self.assertTrue(g.takes(page(0, 40, 70), old.ALL))  # the r2 defect, P2-2
        self.assertFalse(g.takes(0, g.KEYS))
        glass = page(0, 32, 33, 37, 48)
        self.assertTrue(g.takes(glass, old.B_SET, 1 << 37))  # the r2 defect, P2-2
        self.assertFalse(g.takes(glass, old.B_SET, g.WALL))

    def test_settings(self):
        for tag in ('Wc', 'Wcn'):
            for period in (0, 1):
                s, was = g.settings(tag, period), old.config(tag, period, 'native04')
                self.assertEqual({k for k in s if s[k] != was.get(k)}, {'MAC_ALLOW', 'MAC_SELECTOR'})
                self.assertEqual((int(s['MAC_ALLOW'], 16), s['MAC_SELECTOR']), (g.KEYS, g.R2))

    def test_changed_file(self):
        p = self.dir / 'x'
        p.write_bytes(b'x')
        self.refused('content changed', g.pinned, p, g.R2)


if __name__ == '__main__': unittest.main()
