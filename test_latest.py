import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


BASE = Path(__file__).resolve().parent


class LatestIntegrationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.html = self.root / 'index.html'
        self.out = self.root / 'public'

    def run_generator(self, *args):
        return subprocess.run(
            [sys.executable, BASE / 'make_llm_summary.py', '--out', self.out, *args],
            cwd=self.root, text=True, capture_output=True, check=True,
        ).stdout

    def generate(self, data):
        self.html.write_text('const D = ' + json.dumps(data) + ';', encoding='utf-8')
        log = self.run_generator('--src', self.html)
        self.assertNotIn('::warning::', log)
        self.assertEqual(json.loads((self.out / 'data.json').read_bytes()), data)
        snapshot = (self.out / 'latest.json').read_bytes()
        self.assertLess(len(snapshot), 30000)
        parsed = json.loads(snapshot)
        self.assertEqual(snapshot.decode(), json.dumps(parsed, ensure_ascii=False, separators=(',', ':'),
                                                       allow_nan=False))
        return parsed

    def test_dashboard_snapshot(self):
        history = json.loads((BASE / '_breadth_history.json').read_bytes())['rows']
        date = history[-1]['date']
        full = list(range(1250))
        track = {
            'summary': {
                'name': '沪深300', 'date': date, 'idx_close': 3900, 'etf_mv': 609900000000,
                'share_rows': [{'total_shares': 152600000000}], 'net1': 6, 'net5': 99,
                'status': '正向大劈叉', 'level': 'warn',
            },
            'idx': full + [4000, 3900],
            'shares': {'510300': full + [683] * 20 + [700], '510310': full + [378] * 20 + [375]},
        }
        ratio = {'asof': date, 'cur': 33.77, 'pct': 80.54, 'values': full}
        data = {
            'generated_at': date + ' 21:17', 'asof': date,
            'tracks': {key: track for key in ('hs300', 'cyb', 'hldb')},
            'ratios': {'items': {key: ratio for key in ('style_cyb', 'style_star', 'style_hldb', 'bond')}},
            'lsi': {
                'asof': date, 'level': 'warn', 'state': '偏紧', 'alert_count': 6, 'total': 20,
                'core': {'lsi': 21, 'sofr': 422, 'effr': 414, 'credit': 353, 'rrp_T': 0.0008},
                'hist': {'crisis_signal': [1] * 1249 + [0]},
                'alerts': [{'no': i, 'name': f'报警项 {i}', 'alert': i <= 6} for i in range(1, 21)],
            },
            'signals': {
                'breadth': {'today': history[-1], 'history': history},
                'liquidity': {'latest': {'dr001': 1.25}, 'data': [{'dr001': 1.25}] * 1250},
                'rates': {'latest': {'cn_10y': 1.5456}, 'data': [{'cn_10y': 1.5456}] * 1250},
                'premium': {'data': [{'code': '510300', 'premium_pct': 0.12, 'stale': True}]},
                'valuation': {'data': [{'code': 'SH000300', 'pe_pct': 0.568}]},
                'macro_ratios': {'gold_silver': {'value': 85.127}, 'history': full},
            },
        }
        latest = self.generate(data)
        self.assertEqual(set(latest), {'updated', 'asof', 'source_urls', 'tracks', 'ratios', 'lsi', 'signals'})
        self.assertEqual(latest['updated'], data['generated_at'])
        self.assertEqual(latest['asof'], date)
        self.assertEqual(latest['source_urls'], {
            key: 'https://invest.yygq.me/etf-lsi/' + path
            for key, path in [('dashboard', ''), ('llms', 'llms.txt'), ('data', 'data.json')]
        })
        header = (self.out / 'llms.txt').read_text(encoding='utf-8')[:1200]
        self.assertIn(f"看板数据生成时间：**{latest['updated']}**（北京时间）　最新行情日：**{date}**", header)
        self.assertEqual(set(latest['tracks']), set(data['tracks']))
        for row in latest['tracks'].values():
            self.assertEqual([row[k] for k in ('idx_chg_pct', 'net1', 'net5', 'net20')], [-2.5, 6, 99, 14])
            self.assertEqual((row['total_shares_yi'], row['etf_mv_yi']), (1526, 6099))
            self.assertNotIn('shares', row)
        self.assertEqual(latest['ratios']['items']['bond']['pct'], 80.54)
        self.assertNotIn('values', latest['ratios']['items']['bond'])
        lsi = latest['lsi']
        self.assertEqual(lsi['score'], 21)
        self.assertIs(lsi['crisis_signal'], False)
        self.assertEqual(lsi['alert_counts'], {'triggered': 6, 'normal': 14})
        self.assertEqual([a['no'] for a in lsi['alerts'] if a['alert']], list(range(1, 7)))
        self.assertNotIn('hist', lsi)
        signals = latest['signals']
        self.assertEqual(signals['market_breadth']['trend_5d'], history[-5:])
        self.assertEqual(signals['market_breadth']['latest'], history[-1])
        self.assertEqual(signals['cn_rates']['latest']['cn_10y'], 1.5456)
        self.assertEqual(signals['cn_liquidity']['latest']['dr001'], 1.25)
        self.assertEqual(signals['index_valuation']['data'][0]['pe_pct'], 0.568)
        self.assertTrue(signals['etf_premium']['data'][0]['stale'])
        self.assertEqual(signals['macro_ratios']['gold_silver']['value'], 85.127)
        self.assertNotIn('history', signals['macro_ratios'])

    def test_degraded_modules(self):
        latest = self.generate({'tracks': {}})
        for key in ('signals', 'lsi', 'ratios'):
            self.assertIsNone(latest[key])
        latest = self.generate({
            'tracks': {'cyb': {'summary': {'net1': 0}, 'shares': {'159915': [None] + [1] * 20}}},
            'signals': {'breadth': {'today': {'up': 0}}}, 'ratios': None,
            'lsi': {'hist': {'crisis_signal': [None]}},
        })
        self.assertIsNone(latest['tracks']['hldb'])
        self.assertIsNone(latest['tracks']['cyb']['net20'])
        self.assertEqual(latest['tracks']['cyb']['net1'], 0)
        self.assertIsNone(latest['lsi']['crisis_signal'])
        self.assertEqual(latest['signals']['market_breadth']['latest']['up'], 0)
        for key in ('cn_rates', 'cn_liquidity', 'etf_premium', 'index_valuation', 'macro_ratios'):
            self.assertIsNone(latest['signals'][key])

    def test_check_and_invalid_sources_write_nothing(self):
        for text in (None, '<html></html>', 'const D = {', 'const D = {};'):
            if text:
                self.html.write_text(text, encoding='utf-8')
            self.assertIn('::warning::', self.run_generator('--src', self.html))
            self.assertFalse(self.out.exists())
        self.html.write_text('const D = {"tracks": {}};', encoding='utf-8')
        self.assertIn('看板数据生成时间', self.run_generator('--check', '--src', self.html))
        self.assertFalse(self.out.exists())
