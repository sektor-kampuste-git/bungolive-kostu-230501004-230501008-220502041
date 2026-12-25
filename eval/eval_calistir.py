"""Run labeled Turkish search cases against a fresh demo database."""
import argparse
import io
import json
import os
import subprocess
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import ai_search
from app import create_app
from rag import chunks

ROOT = Path(__file__).resolve().parent


def cases():
    today = date.today()
    dates = {'today': str(today), 'tomorrow': str(today + timedelta(days=1))}
    dates.update({f'day{i}': str(today + timedelta(days=i)) for i in range(2, 5)})
    def expand(value):
        if isinstance(value, str):
            return value.format(**dates)
        if isinstance(value, dict):
            return {key: expand(val) for key, val in value.items()}
        return value
    return [expand(case) for case in json.loads((ROOT / 'evaller.json').read_text(encoding='utf-8'))]


def check_result(response, case):
    if response.status_code != 200:
        reason = (response.get_json(silent=True) or {}).get('reason')
        return f'HTTP {response.status_code}' + (f' ({reason})' if reason else '')
    result = response.get_json()
    expected = case['expected_filters']
    expected_ids = case['expected_ids']
    if expected_ids is None:
        question = result.get('question')
        if not isinstance(question, str) or not question.strip() or 'listings' in result:
            return 'Açıklayıcı soru bekleniyordu.'
        if any(term.casefold() not in question.casefold() for term in case.get('expected_question_terms', [])):
            return 'Açıklama beklenen koşuldan söz etmedi.'
        return None
    if 'question' in result:
        return 'Geçerli arama için gereksiz açıklayıcı soru döndü.'
    actual = {key: value for key, value in result.get('filters', {}).items()
              if value is not False and value is not None}
    if actual != expected:
        return 'Filtreler beklenen değerlerle eşleşmedi.'
    listings = result.get('listings', [])
    if sorted(item['id'] for item in listings) != sorted(expected_ids):
        return 'İlanlar beklenen sonuçlarla eşleşmedi.'
    if case.get('expected_first') is not None and (not listings or listings[0]['id'] != case['expected_first']):
        return 'Beklenen ilk RAG önerisi bulunamadı.'
    all_sources = []
    for item in listings:
        sources = item.get('rag_sources', [])
        if not sources or any(source not in chunks(item) for source in sources):
            return 'Kaynak ilan kaydıyla eşleşmedi.'
        if any(source['metin'] not in item.get('rag_explanation', '') for source in sources):
            return 'Açıklama kaynak metnini içermiyor.'
        all_sources.extend(sources)
    expected_source = case.get('expected_source')
    if expected_source and not any(all(source.get(k) == v for k, v in expected_source.items()) for source in all_sources):
        return 'Beklenen kaynak parçası ilk üç öneride bulunamadı.'
    return None


def commit_info():
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True))
        return commit, dirty
    except (OSError, subprocess.CalledProcessError):
        return None, None


def live_response(client, message, interval, retries):
    """Retry only transient failures; return the final response and attempt count."""
    for attempt in range(1, retries + 2):
        response = client.post('/api/ai-search', json={'message': message})
        data = response.get_json(silent=True) or {}
        reason = data.get('reason', '')
        transient = reason in {'provider_http_429', 'provider_http_500', 'provider_http_502',
                               'provider_http_503', 'provider_http_504', 'connection_error'}
        if response.status_code != 503 or not transient or attempt > retries:
            return response, attempt
        retry_after = data.get('retry_after') or 0
        delay = max(interval, retry_after, 60 if reason == 'provider_http_429' else 0)
        if delay > 120:
            return response, attempt
        print(f'Yeniden deneme: {reason} | Bekleme: {delay} sn', flush=True)
        time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description='Bungolive Türkçe arama ve RAG senaryoları')
    parser.add_argument('--live', action='store_true', help='Yapılandırılmış gerçek modele istek gönder')
    parser.add_argument('--case', action='append', dest='case_ids', help='Yalnız bu vaka kimliğini çalıştır (tekrarlanabilir)')
    parser.add_argument('--interval', type=int, default=12, help='Canlı vakalar arası bekleme (saniye)')
    parser.add_argument('--retries', type=int, default=1, help='Geçici hata başına ek deneme (0-2)')
    args = parser.parse_args()
    if not 0 <= args.interval <= 120 or not 0 <= args.retries <= 2:
        parser.error('interval 0-120, retries 0-2 arasında olmalı.')
    run_cases = cases()
    if args.case_ids:
        selected = set(args.case_ids)
        known = {case['id'] for case in run_cases}
        if unknown := selected - known:
            parser.error(f"Bilinmeyen vaka kimlikleri: {', '.join(sorted(unknown))}")
        run_cases = [case for case in run_cases if case['id'] in selected]
    records = []
    commit, dirty = commit_info()
    now = datetime.now(timezone.utc)
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / 'eval.sqlite3', demo_limit=4)
        client = app.test_client()
        if args.live and not ai_search.enabled():
            parser.exit(2, 'Canlı kontrol için üç LLM ayarı da gerekli.\n')
        mode = 'live' if args.live else 'offline_mock'
        model = os.getenv('LLM_MODEL') if args.live else 'stub'
        print(f'Mod: {mode} | Model: {model}')
        for index, case in enumerate(run_cases):
            attempts = 1
            usage = []
            if args.live:
                if index:
                    time.sleep(args.interval)
                app.config['LLM_USAGE_RECORDER'] = usage.append
                started = time.perf_counter()
                response, attempts = live_response(client, case['message'], args.interval, args.retries)
                elapsed_ms = round((time.perf_counter() - started) * 1000)
            else:
                stub = case.get('mock_output', case['expected_filters'])
                body = json.dumps({'choices': [{'message': {'content': json.dumps(stub)}}]})
                env = {'LLM_BASE_URL': 'https://example.invalid', 'LLM_API_KEY': 'stub', 'LLM_MODEL': 'stub'}
                with patch.dict(os.environ, env), patch.object(ai_search, 'urlopen', return_value=io.BytesIO(body.encode())):
                    response = client.post('/api/ai-search', json={'message': case['message']})
            problem = check_result(response, case)
            data = response.get_json(silent=True) or {}
            records.append({'id': case['id'], 'name': case['name'], 'group': case['group'],
                            'passed': problem is None, 'problem': problem, 'attempts': attempts,
                            'http_status': response.status_code, 'error_reason': data.get('reason'),
                            'expected_filters': case['expected_filters'], 'actual_filters': data.get('filters'),
                            'asked_question': bool(data.get('question'))})
            if args.live:
                records[-1].update(token_usage=usage, elapsed_ms=elapsed_ms)
            detail = f' | {problem}' if problem else ''
            print(f"{'BAŞARISIZ' if problem else 'GEÇTİ'} | {case['id']} | {case['name']}{detail}", flush=True)
    passed = sum(record['passed'] for record in records)
    report = {'date_utc': now.isoformat(), 'mode': mode, 'model': model, 'commit': commit,
              'selected_cases': args.case_ids,
              'dirty_worktree': dirty, 'total': len(records), 'passed': passed,
              'failed': len(records)-passed, 'service_errors': sum(r['http_status'] == 503 for r in records),
              'api_attempts': sum(r['attempts'] for r in records) if args.live else 0, 'cases': records}
    path = ROOT / 'reports' / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}_{mode}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'Sonuç: {passed}/{len(records)} | Rapor: {path}')
    return int(passed != len(records))


if __name__ == '__main__':
    raise SystemExit(main())
