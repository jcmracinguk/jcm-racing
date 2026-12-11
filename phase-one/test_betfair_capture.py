import unittest
from datetime import timedelta

from betfair_capture import VerifiedMapping, import_lay_quote
from test_validate_research import fixture
from validate_research import timestamp


class BetfairCaptureTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = fixture()
        self.now = timestamp("2026-12-03T08:00:00+00:00")
        self.runner = {
            "horse": "A", "selection_id": 11, "status": "ACTIVE",
            "available_to_lay": [{"price": 4.1, "size_gbp": 300}, {"price": 4, "size_gbp": 80}],
            "available_to_back": [{"price": 3.9, "size_gbp": 500}],
        }
        self.market = {
            "market_id": "1.01", "venue": "Synthetic Course", "country_code": "GB",
            "scheduled_off_utc": self.snapshot["scheduled_off"],
            "scheduled_off_uk": self.snapshot["scheduled_off"], "race_date_uk": "2026-12-03",
            "market_type": "WIN", "market_status": "OPEN", "inplay": False,
            "is_market_data_delayed": True, "currency": "GBP", "runners": [self.runner],
            "retrieved_at_utc": (self.now - timedelta(seconds=30)).isoformat(),
        }
        self.capture = {
            "schema_version": 1, "mode": "PRIVATE_DELAYED_QUOTE_RESEARCH",
            "source": "Betfair Exchange API", "currency": "GBP", "indicative_only": True,
            "retrieved_at_utc": self.now.isoformat(), "markets": [self.market],
        }
        self.mapping = VerifiedMapping("synthetic", "a", "A", "Synthetic Course", "GB", "1.01", 11)

    def quote(self, **overrides):
        options = {"commit": "a" * 40, "now": self.now, "max_age_seconds": 60}
        return import_lay_quote(self.capture, self.snapshot, self.mapping, **(options | overrides))

    def test_preserves_exact_level_and_immutable_provenance(self):
        quote = self.quote()
        self.assertEqual((quote["odds"], quote["available_gbp"]), (4, 80))
        self.assertEqual((quote["side"], quote["delay_status"]), ("LAY", "delayed"))
        self.assertEqual(quote["retrieved_at"], self.market["retrieved_at_utc"])
        self.assertIn("/blob/" + "a" * 40 + "/", quote["provenance"])
        self.assertEqual((quote["market_id"], quote["selection_id"]), ("1.01", "11"))

    def test_missing_lay_does_not_use_back(self):
        self.runner["available_to_lay"].clear()
        with self.assertRaisesRegex(ValueError, "Lay ladder"):
            self.quote()

    def test_fresh_cache_cannot_refresh_old_market(self):
        with self.assertRaisesRegex(ValueError, "stale"):
            self.quote(max_age_seconds=29)

    def test_mismatched_venue_date_time_or_country_fails(self):
        for key, value in {
            "venue": "", "race_date_uk": "2026-12-04", "country_code": "IE",
            "scheduled_off_utc": "2026-12-03T12:01:00Z",
        }.items():
            with self.subTest(key=key):
                original = self.market[key]
                self.market[key] = value
                with self.assertRaisesRegex(ValueError, "race identity"):
                    self.quote()
                self.market[key] = original

    def test_non_runner_and_name_mismatch_fail(self):
        self.runner["status"] = "REMOVED"
        with self.assertRaisesRegex(ValueError, "runner identity"):
            self.quote()
        self.runner.update(status="ACTIVE", horse="Different runner")
        with self.assertRaisesRegex(ValueError, "runner identity"):
            self.quote()

    def test_duplicate_selection_fails(self):
        self.market["runners"].append(self.runner.copy())
        with self.assertRaisesRegex(ValueError, "selection_id"):
            self.quote()

    def test_inplay_and_post_off_fail(self):
        self.market["inplay"] = True
        with self.assertRaisesRegex(ValueError, "market is ineligible"):
            self.quote()
        with self.assertRaisesRegex(ValueError, "pre-off"):
            self.quote(now=timestamp(self.snapshot["scheduled_off"]))

    def test_branch_name_cannot_be_capture_provenance(self):
        with self.assertRaisesRegex(ValueError, "commit SHA"):
            self.quote(commit="main")

    def test_british_summer_time_matches_the_same_utc_instant(self):
        self.snapshot["scheduled_off"] = "2026-07-03T13:00:00+00:00"
        self.market.update(
            scheduled_off_utc="2026-07-03T13:00:00+00:00",
            scheduled_off_uk="2026-07-03T14:00:00+01:00",
            race_date_uk="2026-07-03",
            retrieved_at_utc="2026-07-03T12:59:00+00:00",
        )
        quote = self.quote(now=timestamp("2026-07-03T13:59:30+01:00"))
        self.assertEqual(quote["odds"], 4)
