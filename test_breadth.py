import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

import fetch_data
from fetch_signals import BJT, BREADTH_HIST, get_breadth


class BreadthIntegrationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'history.json'

    def test_intraday_uses_only_closed_rows_and_leaves_file_untouched(self):
        previous = {'date': '2026-12-28', 'up': 1932, 'is_today': True}
        today = {'date': '2026-12-29', 'up': 3069, 'is_today': True}
        original = json.dumps({'rows': [previous, today]})
        self.path.write_text(original)
        for hour, minute in [(9, 30), (12, 0), (14, 35), (15, 0), (15, 30)]:
            now = datetime(2026, 12, 29, hour, minute, 59, tzinfo=BJT)
            with self.subTest(now=now):
                out = {}
                get_breadth(out, now=now.astimezone(timezone.utc), history_path=self.path)
                self.assertEqual(out['breadth']['today'], {**previous, 'is_today': False})
                self.assertEqual(out['breadth']['history'], [previous])
                self.assertEqual(self.path.read_text(), original)
                self.assertEqual(fetch_data._trade_end(now), date(2026, 12, 28))

    def test_intraday_without_closed_rows(self):
        now = datetime(2026, 12, 29, 9, 30, tzinfo=BJT)
        out = {}
        get_breadth(out, now=now, history_path=self.path)
        self.assertNotIn('breadth', out)
        self.assertFalse(self.path.exists())
        self.path.write_text('{"rows": [{"date": "2026-12-29"}]}')
        get_breadth(out, now=now, history_path=self.path)
        self.assertNotIn('breadth', out)

    def test_calendar_after_cutoff(self):
        now = datetime(2026, 12, 29, 15, 31, tzinfo=BJT)
        self.assertEqual(fetch_data._trade_end(now), now.date())

    @unittest.skipUnless(os.environ.get('A_STOCK_API_KEY'), '需要 A_STOCK_API_KEY')
    def test_after_close_weekend_and_before_open(self):
        for day, hour, minute in [(29, 15, 31), (26, 12, 0), (29, 9, 29)]:
            now = datetime(2026, 12, day, hour, minute, tzinfo=BJT)
            with self.subTest(now=now):
                out = {}
                get_breadth(out, now=now, history_path=self.path)
                row = out['breadth']['today']
                self.assertGreater(row['total'], 0)
                rows = json.loads(self.path.read_text())['rows']
                self.assertEqual(rows, out['breadth']['history'])
                self.assertEqual([r['date'] for r in rows].count(row['date']), 1)
                self.assertEqual(rows[-1]['up'], row['up'])
                rows[-1]['up'] = -1
                self.path.write_text(json.dumps({'rows': rows}))

    def test_history(self):
        history = json.loads(Path(BREADTH_HIST).read_text(encoding='utf-8'))
        datetime.strptime(history['updated'], '%Y-%m-%d %H:%M')
        rows = history['rows']
        dates = [date.fromisoformat(r['date']) for r in rows]
        self.assertEqual(dates, sorted(set(dates)))
        for day in (4, 8, 16, 18, 24, 25, 28):
            backfill = date(2026, 12, day)
            if backfill >= dates[0]:
                self.assertIn(backfill, dates)
        for row in rows:
            with self.subTest(day=row['date']):
                self.assertEqual(set(row), {
                    'date', 'up', 'down', 'flat', 'total', 'up_pct',
                    'limit_up', 'limit_down', 'max_streak', 'is_today',
                })
                self.assertIsInstance(row['is_today'], bool)
                self.assertGreater(row['total'], 0)
                self.assertEqual(row['up'] + row['down'] + row['flat'], row['total'])
                self.assertAlmostEqual(row['up_pct'], 100 * row['up'] / row['total'], delta=0.05)
