"""Update only fresh-project selections from explicit Sporting Life full results."""
import argparse
import copy
import json
import re
import urllib.request
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HOST = 'https://www.sportinglife.com'
RESULT_CHECK_DELAY = timedelta(minutes=10)
NON_COMPLETION_CODES = {'PulledUp': 'PU', 'Fell': 'F', 'UnseatedRider': 'UR', 'RanOut': 'RO'}
SHORT_DISTANCES = {
    'nse': Decimal('0.05'), 'nose': Decimal('0.05'),
    'sh': Decimal('0.1'), 'short head': Decimal('0.1'),
    'hd': Decimal('0.2'), 'head': Decimal('0.2'),
    'snk': Decimal('0.25'), 'short neck': Decimal('0.25'),
    'nk': Decimal('0.3'), 'neck': Decimal('0.3'),
}


def normal(value):
    value = re.sub(r'\s*\((?:AW|IRE|GB|FR|USA|GER|DEN|AUS|NZ)\)\s*$', '', value, flags=re.I)
    return re.sub(r'[^a-z0-9]', '', value.lower())


def course_key(value):
    key = normal(value)
    return 'chelmsford' if key == 'chelmsfordcity' else key


def publication_time(summary, scheduled):
    # Prefer the actual UTC off. The weighed-in test separately requires the race to finish.
    actual = re.fullmatch(r'(\d{2}:\d{2}:\d{2})', summary.get('off_time') or '')
    if not actual:
        return scheduled + RESULT_CHECK_DELAY
    start = datetime.fromisoformat(summary['date'] + 'T' + actual[1]).replace(tzinfo=timezone.utc)
    # An actual off shortly after midnight belongs to the next UTC date.
    if start < scheduled - timedelta(hours=12):
        start += timedelta(days=1)
    return start + RESULT_CHECK_DELAY

def fetch(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != 'www.sportinglife.com':
        raise ValueError('Unexpected source host')
    request = urllib.request.Request(url, headers={'User-Agent': 'JCM-Results-Checker/1.0', 'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(request, timeout=25) as response:
        if urlsplit(response.url).hostname != parsed.hostname:
            raise ValueError('Unexpected redirect')
        html = response.read(5_000_000).decode('utf-8')
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.S)
    for script in scripts:
        try:
            data = json.loads(script)
        except ValueError:
            continue
        if isinstance(data, dict) and 'pageProps' in data.get('props', {}):
            return data['props']['pageProps'], html
    raise ValueError('Sporting Life page structure unavailable')


def clean_distance(value):
    """Preserve Sporting Life's explicit margin while rejecting empty values."""
    if value is None:
        return None
    text = re.sub(r'\s+', ' ', str(value)).strip()
    return text or None


def booked_accounting(row, status):
    """Book verified modern paper rows at their frozen price, never reprice history."""
    if not isinstance(row.get('simulation'), dict):
        return {}
    simulation = copy.deepcopy(row['simulation'])
    if row.get('result_status') == status and row.get('booked_profit_gbp') not in (None, 0):
        # Existing nonzero historical accounting may use per-race penny rounding.
        # Preserve that basis; only synchronise a stale companion simulation field.
        profit = Decimal(str(row['booked_profit_gbp']))
    elif status in ('PENDING', 'NR'):
        profit = Decimal('0')
    elif status == 'LOSS':
        profit = -Decimal(str(simulation['liability_gbp']))
    elif status == 'WIN':
        odds = Decimal(str(row['lay_odds']))
        if not odds.is_finite() or odds <= 1:
            raise ValueError('Invalid frozen Lay odds for accounting')
        profit = (Decimal(str(simulation['liability_gbp'])) /
                  (odds - 1) * (1 - Decimal(str(simulation['commission_rate']))))
    else:
        raise ValueError('Unknown paper outcome')
    simulation['booked_profit_gbp'] = float(profit)
    return dict(booked_profit_gbp=float(profit), booked_profit_decimal=str(profit), simulation=simulation)


def distance_number(value):
    """Convert standard racing margins to lengths solely for cumulative display."""
    text = clean_distance(value)
    if text is None:
        return None
    lowered = text.lower()
    if lowered in SHORT_DISTANCES:
        return SHORT_DISTANCES[lowered]
    replacements = {'¼': ' 1/4', '½': ' 1/2', '¾': ' 3/4'}
    for symbol, fraction in replacements.items():
        text = text.replace(symbol, fraction)
    try:
        total = sum((Fraction(part) for part in text.split()), Fraction(0))
        value = Decimal(total.numerator) / Decimal(total.denominator)
    except (ValueError, ZeroDivisionError, InvalidOperation):
        return None
    return value if value >= 0 else None


def display_number(value):
    text = format(value.normalize(), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def official_position(ride):
    """Use an explicit amended placing when Sporting Life publishes one."""
    amended = ride.get('amended_position')
    if str(amended or '').isdigit() and int(amended) >= 1:
        return int(amended)
    original = ride.get('finish_position')
    return int(original) if str(original or '').isdigit() else original


def margins(rides, selected, winners):
    """Return verified adjacent margins plus the selected horse's cumulative deficit."""
    amended = any(
        str(r.get('amended_position') or '').isdigit()
        and int(r['amended_position']) >= 1
        and int(r['amended_position']) != int(r.get('finish_position') or 0)
        for r in rides
    )
    finishers = sorted(
        (r for r in rides if str(official_position(r) or '').isdigit() and int(official_position(r)) >= 1),
        key=lambda r: int(official_position(r)),
    )
    cumulative = Decimal('0')
    cumulative_known = True
    all_margins = []
    selected_beaten = None
    for runner in finishers:
        position = int(official_position(runner))
        # Sporting Life keeps finish_distance on the original runner after a
        # stewards' amendment. Do not move that distance to a different horse
        # or manufacture a cumulative margin in the amended order.
        unchanged = position == int(runner.get('finish_position') or 0)
        raw = None if position == 1 or (amended and not unchanged) else clean_distance(runner.get('finish_distance'))
        if position > 1:
            amount = distance_number(raw)
            if amount is None:
                cumulative_known = False
            elif cumulative_known:
                cumulative += amount
        beaten = '0' if position == 1 else (display_number(cumulative) if cumulative_known else None)
        all_margins.append({
            'position': str(position),
            'horse': runner['horse']['name'],
            'margin_from_previous': raw,
            'cumulative_beaten_lengths': beaten,
        })
        if runner is selected and position > 1:
            selected_beaten = beaten
    if amended:
        winning = None
    elif len(winners) > 1:
        winning = 'dh'
    else:
        runner_up = next((item for item in all_margins if item['position'] == '2'), None)
        winning = runner_up['margin_from_previous'] if runner_up else None
    return winning, selected_beaten, all_margins


def preserve_noncompletion_margins(existing, fresh):
    """Keep explicit stored non-completion codes when refreshing numeric margins."""
    merged = copy.deepcopy(fresh)
    seen = {(str(item.get('position', '')).upper(), normal(item.get('horse', ''))) for item in merged}
    for item in existing or []:
        position = str(item.get('position', '')).upper()
        horse = item.get('horse')
        if not position or position.isdigit() or position == 'NR' or not horse:
            continue
        key = (position, normal(horse))
        if key not in seen:
            merged.append(copy.deepcopy(item))
            seen.add(key)
    return merged


def result(row, page, url, now):
    race = page['race']
    summary = race['race_summary']
    ref = str(summary['race_summary_reference']['id'])
    path = urlsplit(url).path
    if not re.fullmatch(r'/racing/results/' + re.escape(row['race_date']) + r'/[a-z0-9-]+/' + ref + r'/[a-z0-9-]+', path):
        raise ValueError('Result URL identity mismatch')
    # Sporting Life's embedded race_summary clock is UTC; stored off_time_uk
    # is Europe/London. Compare exact instants, never accept either clock or
    # apply a fixed one-hour tolerance (which could match the wrong race).
    scheduled = datetime.fromisoformat(row['scheduled_off_dt'])
    if scheduled.tzinfo is None or scheduled.utcoffset() is None:
        raise ValueError('Scheduled off must include a timezone')
    local = scheduled.astimezone(ZoneInfo('Europe/London'))
    source_off = datetime.strptime(summary['date'] + ' ' + summary['time'], '%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
    if (local.date().isoformat() != row['race_date']
            or local.strftime('%H:%M') != row['off_time_uk']
            or source_off != scheduled.astimezone(timezone.utc)
            or course_key(summary['course_name']) != course_key(row['course'])):
        raise ValueError('Result race identity mismatch')
    if summary['race_stage'] != 'WEIGHEDIN':
        raise ValueError('Awaiting weighed-in full result')
    if row.get('sporting_life_race_id') and ref != str(row['sporting_life_race_id']):
        raise ValueError('Sporting Life race ID mismatch')
    if now < publication_time(summary, scheduled):
        raise ValueError('Awaiting ten minutes after the start')
    rides = race['rides']
    matches = [r for r in rides if normal(r['horse']['name']) == normal(row['horse'])]
    if len(matches) != 1:
        raise ValueError('Selected horse missing or ambiguous')
    ride = matches[0]
    non_runners = [r['horse']['name'] for r in rides if r.get('ride_status') in ('NONRUNNER', 'NON_RUNNER')]
    if ride.get('ride_status') in ('NONRUNNER', 'NON_RUNNER'):
        position, status = 'NR', 'NR'
    else:
        position = str(official_position(ride) or '')
        if not position.isdigit() or int(position) < 1:
            # Only explicit provider casualty evidence supports a non-completion.
            position = NON_COMPLETION_CODES.get(
                (ride.get('casualty') or {}).get('reason'))
            if not position:
                raise ValueError('Non-numeric finish needs manual review; left pending')
        status = 'LOSS' if position == '1' else 'WIN'
    winners = [r['horse']['name'] for r in rides if official_position(r) == 1 and r.get('ride_status') == 'RUNNER']
    if not winners:
        raise ValueError('Winner not explicit')
    stamp = now.isoformat().replace('+00:00', 'Z')
    winning_margin, selected_beaten, finish_margins = margins(rides, ride, winners)
    if position in NON_COMPLETION_CODES.values():
        finish_margins.append(dict(position=position, horse=ride['horse']['name'],
                                   margin_from_previous=None, cumulative_beaten_lengths=None))
    margin_data = dict(
        winning_margin_lengths=winning_margin,
        selected_beaten_lengths=selected_beaten,
        finish_margins=finish_margins,
        margin_source='SPORTING_LIFE',
        margin_source_url=url,
        margin_retrieved_at=stamp,
        margin_stage='WEIGHEDIN',
        margin_verification_status='WEBSITE_CONFIRMED',
    )
    update = dict(position=position, result_status=status, result_source='SPORTING_LIFE', verification_status='WEBSITE_CONFIRMED', official_accuracy_eligible=False,
                  result_date=row['race_date'], result_off_time_uk=row['off_time_uk'], result_course=row['course'], result_horse=row['horse'],
                  result_off_dt=row['scheduled_off_dt'], result_retrieved_at=stamp, result_race_id=row.get('race_id'), result_horse_id=row.get('horse_id'),
                  result_website_race_id=ref, result_source_url=url, result_non_runners=non_runners,
                  result_website_horse_id=str(ride['horse']['horse_reference']['id']), result_stage='WEIGHEDIN')
    amended_result = any(
        str(r.get('amended_position') or '').isdigit()
        and int(r['amended_position']) >= 1
        and int(r['amended_position']) != int(r.get('finish_position') or 0)
        for r in rides
    )
    if amended_result:
        update['result_amended'] = True
    update.update(margin_data)
    update.update(booked_accounting(row, status))
    n = int(position) if position.isdigit() else 0
    suffix = 'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')
    update['placing'] = str(n) + suffix if n else position
    detail = dict(position=position, placing=update['placing'], result_status=status, winner=' / '.join(winners),
                  field_size=summary['ride_count'], results_url=url, race_name=summary['name'],
                  **margin_data)
    return update, detail



def find_full_result(day, card_url, links_by_day):
    card = urlsplit(card_url or '')
    match = re.fullmatch(r'/racing/racecards/' + day + r'/([a-z0-9-]+)/racecard/(\d+)/[a-z0-9-]+', card.path)
    if card.scheme != 'https' or card.hostname != 'www.sportinglife.com' or not match:
        raise ValueError('Exact Sporting Life racecard not recorded')
    pattern = r'href="(/racing/results/' + day + r'/[a-z0-9-]+/\d+/[a-z0-9-]+)"'

    def exact_links(links):
        return sorted({link for link in links
                       if course_key(link.split('/')[4]) == course_key(match[1]) and link.split('/')[5] == match[2]})

    if day not in links_by_day:
        _, html = fetch(HOST + '/racing/results/' + day)
        links_by_day[day] = re.findall(pattern, html)
    candidates = exact_links(links_by_day[day])
    if not candidates:
        _, html = fetch(HOST + card.path)
        candidates = exact_links(re.findall(pattern, html))
    if len(candidates) != 1:
        raise ValueError('Full result link not available or ambiguous')
    return HOST + candidates[0]


def settle_watch_list(now, write, links_by_day):
    path = ROOT / 'data' / 'watch-list.json'
    if not path.exists():
        return 0, []
    ledger = json.loads(path.read_text())
    changes = 0
    pending = []
    for row in ledger['entries']:
        if row['result_status'] != 'PENDING':
            # Repair stale monetary fields only for recent explicitly verified rows.
            if (row.get('result_source') == 'SPORTING_LIFE'
                    and str(now.date() - timedelta(days=3)) <= row.get('race_date', '') <= str(now.date())):
                accounting = booked_accounting(row, row['result_status'])
                if accounting and (row.get('booked_profit_gbp') != accounting['booked_profit_gbp']
                                   or row['simulation'].get('booked_profit_gbp') != accounting['booked_profit_gbp']):
                    row.setdefault('accounting_history', []).append(dict(
                        corrected_at=now.isoformat(), previous_booked_profit_gbp=row.get('booked_profit_gbp'),
                        reason='Reconcile verified result at unchanged frozen Lay price'))
                    row.update(accounting)
                    changes += 1
            continue
        off = datetime.fromisoformat(row['scheduled_off_dt'])
        if now < off + RESULT_CHECK_DELAY:
            continue
        try:
            url = find_full_result(row['race_date'], row.get('racecard_url'), links_by_day)
            page, _ = fetch(url)
            update, detail = result(row, page, url, now)
        except (ValueError, KeyError, OSError) as error:
            pending.append(row['race_date'] + ' ' + row['horse'] + ': ' + str(error))
            continue
        row.update(update)
        row['winner'] = detail['winner']
        changes += 1
        print(row['race_date'], row['horse'], 'Watch List', row['result_status'])
    if write and changes:
        path.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + '\n')
    return changes, pending


def settle_international(now, today, write, links_by_day):
    path = ROOT / 'data' / 'international-racing.json'
    if not path.exists():
        return 0, []
    feed = json.loads(path.read_text())
    changes, pending = 0, []
    for day in feed['days']:
        if not str(today - timedelta(days=3)) <= day['date'] <= str(today):
            continue
        for row in day['picks'] + day['watchlist']:
            if row.get('result_status', 'PENDING') != 'PENDING':
                continue
            off = datetime.fromisoformat(row['scheduled_off_dt'])
            if now < off + RESULT_CHECK_DELAY:
                continue
            local = off.astimezone(ZoneInfo('Europe/London'))
            if local.date().isoformat() != day['date']:
                pending.append(day['date'] + ' ' + row['horse'] + ': date mismatch')
                continue
            entry = dict(row, race_date=day['date'], off_time_uk=local.strftime('%H:%M'))
            try:
                url = find_full_result(day['date'], row.get('sporting_life_racecard_url') or row.get('racecard_url'), links_by_day)
                page, _ = fetch(url)
                update, detail = result(entry, page, url, now)
            except (ValueError, KeyError, OSError) as error:
                pending.append(day['date'] + ' ' + row['horse'] + ': ' + str(error))
                continue
            row.update(update, winner=detail['winner'], field_size=detail['field_size'], race_name=detail['race_name'])
            if row.get('researchOnly'):
                row['booked_profit_gbp'] = 0
            changes += 1
            print(day['date'], row['horse'], 'International', row['result_status'])
    if write and changes:
        path.write_text(json.dumps(feed, indent=2, ensure_ascii=False) + '\n')
    return changes, pending


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--reconcile', action='store_true', help='Recheck the complete fresh project for settled margin details')
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    if args.probe:
        page, _ = fetch(HOST + '/racing/results/2026-10-27/newcastle/945555/sunday-lunch-at-the-border-minstrel-novices-limited-handicap-chase-gbb-race')
        sample = dict(race_date='2026-10-27', off_time_uk='14:31', course='Newcastle', horse='Silver Hill', race_id='rac_32302523266', horse_id='hrs_44975042', scheduled_off_dt='2026-10-27T14:31:00+00:00')
        update, _ = result(sample, page, HOST + '/racing/results/2026-10-27/newcastle/945555/sunday-lunch-at-the-border-minstrel-novices-limited-handicap-chase-gbb-race', now)
        assert update['position'] == '4'
        print('Sporting Life network probe passed: exact Silver Hill race, fourth, weighed in')
        return
    today = now.astimezone(ZoneInfo('Europe/London')).date()
    changes = 0
    pending = []
    issues = []
    links_by_day = {}
    identity_keys = ('horse', 'race_id', 'horse_id', 'race_date', 'course', 'off_time_uk', 'scheduled_off_dt')
    watch_path = ROOT / 'data' / 'watch-list.json'
    watch_identities = {
        tuple(row.get(key) for key in identity_keys)
        for row in json.loads(watch_path.read_text())['entries']
    } if watch_path.exists() else set()
    for path in sorted((ROOT / 'data').glob('competition-research-*.json')):
        day = path.stem.removeprefix('competition-research-')
        earliest = '2026-10-21' if args.reconcile else str(today - timedelta(days=3))
        if day < earliest or day > str(today):
            continue
        research = json.loads(path.read_text())
        # Current Watchlist entries are settled through their own public ledger.
        # Older research-only records can still have daily companions.
        daily_rows = research['high_competition'] + [
            row for row in research['competition_watchlist']
            if tuple(row.get(key) for key in identity_keys) not in watch_identities
        ]
        if not daily_rows:
            continue
        details_path = ROOT / 'data' / f'result-card-details-{day}.json'
        builder_path = ROOT / 'data' / f'bet-builder-{day}.json'
        if not details_path.exists() or not builder_path.exists():
            issues.append(day + ': missing companion files')
            continue
        details = json.loads(details_path.read_text())
        builder = json.loads(builder_path.read_text())
        dirty = False
        for row in daily_rows:
            off = datetime.fromisoformat(row['scheduled_off_dt'])
            if now < off + RESULT_CHECK_DELAY or (not args.reconcile and row.get('result_status') != 'PENDING'):
                continue
            # The daily sweep may enrich a settled fallback result, but never rewrites its outcome.
            fallback_settled = row.get('result_status') in ('WIN', 'LOSS', 'NR') and row.get('result_source') != 'SPORTING_LIFE'
            if fallback_settled and not args.reconcile:
                continue
            try:
                companions = [x for x in details['details'] if x['horse'] == row['horse'] and x['race_id'] == row['race_id'] and x['horse_id'] == row['horse_id'] and x['off_time_uk'] == row['off_time_uk'] and x['course'] == row['course']]
                booked = [x for x in builder['rows'] if all(x.get(k) == row.get(k) for k in identity_keys)]
                if len(companions) != 1 or len(booked) != 1:
                    raise ValueError('Companion identity mismatch')
                url = find_full_result(day, companions[0].get('racecard_url'), links_by_day)
                page, _ = fetch(url)
                update, detail = result(row, page, url, now)
                preserved_margins = preserve_noncompletion_margins(row.get('finish_margins'), update['finish_margins'])
                update['finish_margins'] = preserved_margins
                detail['finish_margins'] = copy.deepcopy(preserved_margins)
                margin_keys = ('winning_margin_lengths', 'selected_beaten_lengths', 'finish_margins', 'margin_source', 'margin_source_url', 'margin_stage', 'margin_verification_status')
                if fallback_settled:
                    if row.get('position') != update['position'] or row.get('result_status') != update['result_status']:
                        raise ValueError('Sporting Life conflicts with stored settled outcome; left unchanged')
                    if all(row.get(k) == update[k] for k in margin_keys) and all(companions[0].get(k) == detail[k] for k in margin_keys):
                        continue
                    margin_update = {k: update[k] for k in margin_keys + ('margin_retrieved_at',)}
                    row.update(margin_update)
                    booked[0].update(copy.deepcopy(margin_update))
                    companions[0].update(copy.deepcopy(margin_update))
                    companions[0].update({k: copy.deepcopy(detail[k]) for k in margin_keys})
                    dirty = True
                    changes += 1
                    print(day, row['horse'], 'verified margins reconciled')
                    continue
                comparison_keys = ('position', 'result_status', 'result_source_url', 'result_stage') + margin_keys
                if 'booked_profit_gbp' in update:
                    comparison_keys += ('booked_profit_gbp', 'simulation')
                if update.get('result_amended'):
                    comparison_keys += ('result_amended',)
                if all(row.get(k) == update[k] for k in comparison_keys) and all(companions[0].get(k) == detail[k] for k in margin_keys):
                    continue
                old = {k: v for k, v in row.items() if (k.startswith('result_') and k != 'result_history') or k in ('position', 'placing', 'verification_status')}
                if row.get('result_source') == 'SPORTING_LIFE':
                    row.setdefault('result_history', []).append(old)
                    booked[0].setdefault('result_history', []).append(copy.deepcopy(old))
                row.update(update)
                booked[0].update(update)
                companions[0].update(update)
                companions[0].update(detail)
                dirty = True
                changes += 1
                print(day, row['horse'], update['placing'], update['result_status'])
            except (ValueError, KeyError, OSError) as error:
                message = str(error)
                expected_waits = (
                    'Full result link not available or ambiguous',
                    'Awaiting weighed-in full result',
                    'Awaiting ten minutes after the start',
                    'Non-numeric finish needs manual review; left pending',
                    'Winner not explicit',
                )
                item = day + ' ' + row['horse'] + ': ' + message
                if isinstance(error, OSError) or message in expected_waits:
                    pending.append(item)
                else:
                    issues.append(item)
        if dirty and args.write:
            for target, data in ((path, research), (details_path, details), (builder_path, builder)):
                target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    watch_changes, watch_pending = settle_watch_list(now, args.write, links_by_day)
    international_changes, international_pending = settle_international(now, today, args.write, links_by_day)
    changes += watch_changes + international_changes
    pending.extend(watch_pending + international_pending)
    print(f'{changes} supported changes; write={args.write}')
    for item in pending:
        print('PENDING:', item)
    for issue in issues:
        print('ERROR:', issue)
    if issues:
        raise SystemExit(1)


if __name__ == '__main__':
    main()


