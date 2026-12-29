import json
import os
import subprocess
import sys
import unittest

import fetch_data


class TradeDaysIntegrationTest(unittest.TestCase):
    expected = [['2026-12-24', 3929.5], ['2026-12-25', 3902.84], ['2026-12-28', 3899.96]]

    def run_calendar(self, **env):
        return subprocess.run(
            [sys.executable, '-c', 'import fetch_data, json; '
             'print(json.dumps(fetch_data.get_trade_days("2026-12-28", 2000, 3)))'],
            env={**os.environ, **env}, cwd=fetch_data.common.BASE,
            capture_output=True, text=True, timeout=120,
        )

    def test_westock_without_api_key(self):
        result = self.run_calendar(A_STOCK_API_KEY='')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.expected)

    @unittest.skipUnless(os.environ.get('A_STOCK_API_KEY'), '需要 A_STOCK_API_KEY')
    def test_worker_when_node_fails(self):
        result = self.run_calendar(NODE_OPTIONS='--invalid-node-option')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('/api/kline', result.stdout)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1]), self.expected)

    def test_no_source(self):
        result = self.run_calendar(NODE_OPTIONS='--invalid-node-option', A_STOCK_API_KEY='')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('未配置 A_STOCK_API_KEY', result.stderr)
