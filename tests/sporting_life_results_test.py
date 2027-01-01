import copy
import importlib.util
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('updater', Path(__file__).parents[1] / 'scripts/update_sporting_life_results.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Results(unittest.TestCase):
    def test_frozen_paper_accounting_outcomes_and_pending(self):
        row = dict(lay_odds=2.82, simulation=dict(liability_gbp=500, commission_rate=.05, booked_profit_gbp=0))
        original = copy.deepcopy(row)
        self.assertAlmostEqual(m.booked_accounting(row, 'WIN')['booked_profit_gbp'], 260.989010989011)
        self.assertEqual(m.booked_accounting(row, 'LOSS')['booked_profit_gbp'], -500)
        self.assertEqual(m.booked_accounting(row, 'NR')['booked_profit_gbp'], 0)
        self.assertEqual(m.booked_accounting(row, 'PENDING')['booked_profit_gbp'], 0)
        self.assertEqual(row, original)

    def test_verified_result_books_nested_and_top_level_profit(self):
        self.row.update(lay_odds=5.7, simulation=dict(liability_gbp=500, commission_rate=.05, booked_profit_gbp=0))
        update = self.parse()
        self.assertAlmostEqual(update['booked_profit_gbp'], 101.063829787234)
        self.assertEqual(update['simulation']['booked_profit_gbp'], update['booked_profit_gbp'])

    def test_historical_penny_accounting_is_preserved(self):
        row = dict(result_status='WIN', booked_profit_gbp=226.19, lay_odds=3.1,
                   simulation=dict(liability_gbp=500, commission_rate=.05, booked_profit_gbp=0))
        update = m.booked_accounting(row, 'WIN')
        self.assertEqual(update['booked_profit_gbp'], 226.19)
        self.assertEqual(update['simulation']['booked_profit_gbp'], 226.19)

    def setUp(self):
        self.row = dict(race_date='2026-10-27', off_time_uk='14:31', course='Newcastle', horse='Silver Hill', scheduled_off_dt='2026-10-27T14:31:00+00:00', race_id='rac_1', horse_id='hrs_1')
        self.url = 'https://www.sportinglife.com/racing/results/2026-10-27/newcastle/945555/test-race'
        self.page = {'race': {'race_summary': dict(date='2026-10-27', time='14:31', course_name='Newcastle', race_stage='WEIGHEDIN', race_summary_reference={'id':945555}, ride_count=4, name='Test'), 'rides': [dict(horse={'name':'Winner', 'horse_reference':{'id':1}},finish_position=1,ride_status='RUNNER'),dict(horse={'name':'Second', 'horse_reference':{'id':3}},finish_position=2,finish_distance='sh',ride_status='RUNNER'),dict(horse={'name':'Third', 'horse_reference':{'id':4}},finish_position=3,finish_distance='1 ¼',ride_status='RUNNER'),dict(horse={'name':'Silver Hill', 'horse_reference':{'id':2}},finish_position=4,finish_distance='nk',ride_status='RUNNER')]}}
    def parse(self):
        return m.result(self.row,self.page,self.url,datetime.now(timezone.utc))[0]
    def test_public_watchlist_settles_without_daily_companions(self):
        day = self.row['race_date']
        watch = dict(self.row, result_status='PENDING', paper_booking_status='UNBOOKED')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / 'data'
            data.mkdir()
            (data / f'competition-research-{day}.json').write_text(json.dumps({
                'high_competition': [], 'competition_watchlist': [watch],
            }))
            ledger_path = data / 'watch-list.json'
            ledger_path.write_text(json.dumps({'entries': [watch]}))
            clock = datetime.fromisoformat('2026-10-27T15:00:00Z')
            with (patch.object(m, 'ROOT', root), patch.object(m, 'datetime', wraps=datetime) as dt,
                  patch.object(m, 'find_full_result', return_value=self.url),
                  patch.object(m, 'fetch', return_value=(self.page, '')),
                  patch('sys.argv', ['updater', '--write'])):
                dt.now.return_value = clock
                m.main()
            entry, = json.loads(ledger_path.read_text())['entries']
            self.assertEqual(entry['result_status'], 'WIN')
            self.assertEqual(entry['paper_booking_status'], 'UNBOOKED')
            self.assertNotIn('booked_profit_gbp', entry)
            self.assertFalse((data / f'bet-builder-{day}.json').exists())

    def test_published_unbooked_pick_settles_and_creates_result_details(self):
        day = self.row['race_date']
        pick = dict(self.row, result_status='PENDING', paper_booking_status='UNBOOKED',
                    racecard_url=self.url, official_accuracy_eligible=True)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / 'data'
            data.mkdir()
            research = data / f'competition-research-{day}.json'
            research.write_text(json.dumps({'high_competition': [pick], 'competition_watchlist': []}))
            builder = data / f'bet-builder-{day}.json'
            builder.write_text('{"rows": []}')
            clock = datetime.fromisoformat('2026-10-27T15:00:00Z')
            with (patch.object(m, 'ROOT', root), patch.object(m, 'datetime', wraps=datetime) as dt,
                  patch.object(m, 'find_full_result', return_value=self.url),
                  patch.object(m, 'fetch', return_value=(self.page, '')),
                  patch('sys.argv', ['updater', '--write'])):
                dt.now.return_value = clock
                m.main()
                m.main()
            entry, = json.loads(research.read_text())['high_competition']
            self.assertEqual(entry['result_status'], 'WIN')
            self.assertEqual(entry['paper_booking_status'], 'UNBOOKED')
            self.assertTrue(entry['official_accuracy_eligible'])
            self.assertNotIn('booked_profit_gbp', entry)
            details = data / f'result-card-details-{day}.json'
            detail, = json.loads(details.read_text())['details']
            self.assertEqual(detail['winner'], 'Winner')
            self.assertEqual(builder.read_text(), '{"rows": []}')

    def test_uses_actual_start_for_delayed_race(self):
        summary = self.page['race']['race_summary']
        summary.update(off_time='14:32:00', winning_time='6m 12.25s')
        with self.assertRaisesRegex(ValueError, 'ten minutes after the start'):
            m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:41:59Z'))
        update, _ = m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:42:00Z'))
        self.assertEqual(update['result_status'], 'WIN')
        summary['race_stage'] = 'RESULT'
        with self.assertRaisesRegex(ValueError, 'Awaiting weighed-in full result'):
            m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:42:00Z'))

    def test_prefers_actual_start_even_without_a_winning_time(self):
        self.page['race']['race_summary']['off_time'] = '14:32:00'
        with self.assertRaisesRegex(ValueError, 'ten minutes after the start'):
            m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:41:00Z'))
        update, _ = m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:42:00Z'))
        self.assertEqual(update['result_status'], 'WIN')

    def test_uses_scheduled_off_when_actual_start_is_unavailable(self):
        with self.assertRaisesRegex(ValueError, 'ten minutes after the start'):
            m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:40:59Z'))
        update, _ = m.result(self.row, self.page, self.url, datetime.fromisoformat('2026-10-27T14:41:00Z'))
        self.assertEqual(update['result_status'], 'WIN')

    def test_loss_success_and_nr(self):
        self.assertEqual(self.parse()['result_status'],'WIN')
        self.page['race']['rides'][3]['finish_position']=1
        self.assertEqual(self.parse()['result_status'],'LOSS')
        self.page['race']['rides'][3].update(ride_status='NONRUNNER',finish_position=0)
        self.assertEqual(self.parse()['result_status'],'NR')
    def test_wrong_date_time_course(self):
        for key,val in [('date','2026-10-26'),('time','14:32'),('course_name','Kempton')]:
            with self.subTest(key=key):
                p=copy.deepcopy(self.page);self.page['race']['race_summary'][key]=val
                with self.assertRaises(ValueError):self.parse()
                self.page=p
    def test_incomplete_and_missing_horse(self):
        self.page['race']['race_summary']['race_stage']='RESULT'
        with self.assertRaises(ValueError):self.parse()
        self.page['race']['race_summary']['race_stage']='WEIGHEDIN'
        self.page['race']['rides'].pop()
        with self.assertRaises(ValueError):self.parse()
    def test_stored_noncompletion_code_is_preserved_on_refresh(self):
        existing = [
            {'position':'1','horse':'Winner','margin_from_previous':None,'cumulative_beaten_lengths':'0'},
            {'position':'PU','horse':'Pulled Up','margin_from_previous':None,'cumulative_beaten_lengths':None},
        ]
        fresh = [{'position':'1','horse':'Winner','margin_from_previous':None,'cumulative_beaten_lengths':'0'}]
        merged = m.preserve_noncompletion_margins(existing, fresh)
        self.assertEqual(merged[-1]['position'], 'PU')
        self.assertEqual(merged[-1]['horse'], 'Pulled Up')
        self.assertEqual(len(merged), 2)

    def test_noncompletion_not_invented(self):
        self.page['race']['rides'][3]['finish_position']=0
        with self.assertRaises(ValueError):self.parse()

    def test_explicit_noncompletion_settles_without_invented_margin(self):
        self.row.update(lay_odds=13, simulation=dict(liability_gbp=500, commission_rate=.05, booked_profit_gbp=0))
        ride = self.page['race']['rides'][3]
        ride.update(finish_position=0, finish_distance=None)
        for reason, code in [('PulledUp','PU'), ('Fell','F'), ('UnseatedRider','UR'), ('RanOut','RO')]:
            ride['casualty'] = {'reason': reason}
            update = self.parse()
            self.assertEqual(update['position'], code)
            self.assertEqual(update['result_status'], 'WIN')
            self.assertIsNone(update['selected_beaten_lengths'])
            self.assertAlmostEqual(update['booked_profit_gbp'], 39.5833333333333)
            self.assertEqual(update['finish_margins'][-1]['position'], code)
        ride['casualty'] = {'reason': 'Unknown'}
        with self.assertRaises(ValueError): self.parse()

    def test_bst_source_utc_matches_exact_scheduled_instant(self):
        self.row.update(race_date='2026-10-24', off_time_uk='16:05',
                        scheduled_off_dt='2026-10-24T16:05:00+01:00')
        self.url = self.url.replace('2026-10-27', '2026-10-24')
        self.page['race']['race_summary'].update(date='2026-10-24', time='15:05')
        self.assertEqual(self.parse()['result_status'], 'WIN')

    def test_bst_local_clock_is_not_accepted_as_source_utc(self):
        self.row.update(race_date='2026-10-24', off_time_uk='16:05',
                        scheduled_off_dt='2026-10-24T16:05:00+01:00')
        self.url = self.url.replace('2026-10-27', '2026-10-24')
        self.page['race']['race_summary'].update(date='2026-10-24', time='16:05')
        with self.assertRaises(ValueError): self.parse()

    def test_stored_local_clock_must_agree_with_schedule(self):
        self.row['scheduled_off_dt'] = '2026-10-27T14:32:00+00:00'
        with self.assertRaises(ValueError): self.parse()

    def test_naive_schedule_is_rejected(self):
        self.row['scheduled_off_dt'] = '2026-10-27T14:31:00'
        with self.assertRaises(ValueError): self.parse()

    def test_verified_winning_and_cumulative_margins(self):
        update, detail = m.result(self.row,self.page,self.url,datetime.now(timezone.utc))
        self.assertEqual(update['winning_margin_lengths'], 'sh')
        self.assertEqual(update['selected_beaten_lengths'], '1.65')
        self.assertEqual(detail['finish_margins'][2]['cumulative_beaten_lengths'], '1.35')
        self.assertEqual(detail['margin_stage'], 'WEIGHEDIN')

    def test_unknown_margin_is_preserved_without_inventing_total(self):
        self.page['race']['rides'][2]['finish_distance'] = 'dist'
        update, detail = m.result(self.row,self.page,self.url,datetime.now(timezone.utc))
        self.assertIsNone(update['selected_beaten_lengths'])
        self.assertEqual(detail['finish_margins'][2]['margin_from_previous'], 'dist')

    def test_dead_heat_winning_margin(self):
        self.page['race']['rides'][1]['finish_position'] = 1
        update, _ = m.result(self.row,self.page,self.url,datetime.now(timezone.utc))
        self.assertEqual(update['winning_margin_lengths'], 'dh')

    def test_amended_result_uses_official_placings_without_invented_margins(self):
        self.page['race']['rides'][0].update(finish_position=1, amended_position=2)
        self.page['race']['rides'][1].update(finish_position=2, amended_position=1, finish_distance='nse')
        update, detail = m.result(self.row,self.page,self.url,datetime.now(timezone.utc))
        self.assertEqual(detail['winner'], 'Second')
        self.assertTrue(update['result_amended'])
        self.assertIsNone(update['winning_margin_lengths'])
        self.assertIsNone(update['selected_beaten_lengths'])
        self.assertEqual(detail['finish_margins'][0]['horse'], 'Second')
        self.assertEqual(detail['finish_margins'][1]['horse'], 'Winner')

if __name__=='__main__':unittest.main()


