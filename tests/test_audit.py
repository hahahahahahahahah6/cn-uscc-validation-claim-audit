import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from cn_uscc_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('China USCC', 'Chinese USCC', 'Unified Social Credit Code', 'China Unified Social Credit Code', 'CN USCC'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate USCC', 'We validate a number', 'China USCC support'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate CN USCC\n```\n~~~\ncheck China USCC\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.cn.uscc\nstdnum.cn.uscc.validate(x)', 'import stdnum.cn.uscc as c\nc.is_valid(x)', 'from stdnum.cn import uscc\nuscc.validate(x)', 'from stdnum.cn import uscc as c\nc.validate(x)', 'from stdnum.cn.uscc import validate as v\nv(x)', 'validate_cn_uscc(x)', 'is_valid_cn_uscc(x)', 'check_cn_uscc(x)', 'verify_cn_uscc(x)', 'validate_china_uscc(x)', 'validate_chinese_uscc(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.cn.uscc import validate\nvalidate = other\nvalidate(x)', 'from stdnum.cn import uscc as c\nc = other\nc.validate(x)', 'import stdnum.ch.vat\nstdnum.ch.vat.validate(x)', 'import stdnum.cn.ric as c\nc.validate(x)', 'import stdnum.cl.rut as c\nc.validate(x)', 'from stdnum.ch.vat import validate as validate_cn_uscc\nvalidate_cn_uscc(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate China USCC.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.cn.uscc import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'cn_uscc_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-cn-uscc-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate China USCC.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.cn.uscc import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-cn-uscc-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check CN USCC.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'cn_uscc_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.cn import uscc as m
        for name in ('validate', 'is_valid', 'compact', 'format', 'calc_check_digit'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('calc_check_digits', 'checksum', 'info', 'split', 'mask'):
            self.assertFalse(hasattr(m, name))

    def test_valid_compact_and_format(self):
        from stdnum.cn import uscc as m
        cases = {'91110000600037341L': '91110000600037341L', '9 1 110000 600037341L': '91110000600037341L', '91-110000-600037341L': '91110000600037341L', '91110000600037341l': '91110000600037341L', ' \t91110000600037341L\n': '91110000600037341L', '000000000000000000': '000000000000000000', '9111000060003734AG': '9111000060003734AG'}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(m.validate(value), expected)
                self.assertTrue(m.is_valid(value))
        for value, expected in (('abc', 'ABC'), ('', ''), ('a b-c–d—e', 'ABCDE'), ('12/3', '12/3'), ('12_3', '12_3'), ('12=3', '12=3'), ('12.3', '12.3'), ('12\\3', '12\\3')):
            self.assertEqual(m.compact(value), expected)
        for value, expected in (('9 1 110000 600037341L', '91110000600037341L'), ('abc', 'ABC'), ('', '')):
            self.assertEqual(m.format(value), expected)
        for value, expected in (('91110000600037341', 'L'), ('9111000060003734', 'H'), ('', '0'), ('abc', '4')):
            self.assertEqual(m.calc_check_digit(value), expected)
        with self.assertRaises(ValueError):
            m.calc_check_digit('I')

    def test_errors(self):
        from stdnum.cn import uscc as m
        from stdnum.exceptions import InvalidChecksum, InvalidFormat, InvalidLength
        cases = ((InvalidChecksum, ('91110000600037341M',)), (InvalidFormat, ('A1110000600037341L', '91110000600037341I', '91110000600037341O', '91110000600037341Z', '91110000600037341S', '91110000600037341V', '9111000060003734/L', '9111000060003734_L', '９１１１００００６０００３７３４１Ｌ')), (InvalidLength, ('', '12345', '91110000600037341', '91110000600037341LL')))
        for exc, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        m.validate(value)
                    self.assertFalse(m.is_valid(value))
