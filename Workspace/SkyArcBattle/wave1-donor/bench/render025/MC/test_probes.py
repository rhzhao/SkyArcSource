"""CPU-only validation of the three independent MSL edits."""

from hashlib import sha256
from pathlib import Path
import unittest

import patch

BASE = Path("/Volumes/SkyArcStorage/Diagnostics/Materials211/baseline")
CASES = {
    patch.p: ("kovik_rooms", "+ metal::float3(1.0f, 0.0f, 1.0f)"),
    patch.q: ("swell", "+ metal::float3(0.0f, 0.375f, -0.25f)"),
    patch.pane: ("kovik_pane", "* metal::float4(1.0f, 1.0f, 0.25f, 0.25f)"),
}


class ProbeTests(unittest.TestCase):
    def test_independent_edits(self):
        for library, expected in patch.BASELINE.items():
            path = BASE / (library + ".metal")
            raw = path.read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), expected)
            source = raw.decode()
            before = source.splitlines(keepends=True)
            for probe, (name, operation) in CASES.items():
                with self.subTest(library=library, probe=name):
                    result = probe(source)
                    after = result.splitlines(keepends=True)
                    self.assertEqual(len(before), len(after))
                    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
                    self.assertEqual(len(changed), 1)
                    i = changed[0]
                    header = next(line for line in reversed(before[:i]) if line.startswith("metal::"))
                    self.assertTrue(header.endswith(f" {name}(\n"))
                    expr = before[i].strip()
                    self.assertTrue(expr.startswith("return ") and expr.endswith(";"))
                    self.assertEqual(after[i], f"    return ({expr[7:-1]}) {operation};\n")
                    self.assertEqual(after[i + 1], "}\n")
                    for other in CASES:
                        with self.assertRaises(ValueError):
                            other(result)
                    print(library, probe.__name__, i + 1, sha256(result.encode()).hexdigest())
            self.assertEqual(path.read_bytes(), raw)

    def test_reject_other_libraries(self):
        for other in ("apple", "night", "post"):
            source = (BASE / (other + ".metal")).read_text()
            for probe in CASES:
                with self.assertRaises(ValueError):
                    probe(source)


if __name__ == "__main__":
    unittest.main()
