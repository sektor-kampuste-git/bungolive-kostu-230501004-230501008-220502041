"""Run labeled Turkish search cases against a fresh demo database."""
import argparse
import io
import json
import os
import subprocess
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
        return f'HTTP {response.status_code}'
    result = response.get_json()
    expected = case['expected_filters']
    expected_ids = case['expected_ids']
    if expected_ids is None:
        if not isinstance(result.get('question'), str) or not result['question'].strip() or 'listings' in result:
            return 'Açıklayıcı soru bekleniyordu.'
        return None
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


def main():
    parser = argparse.ArgumentParser(description='Bungolive Türkçe arama ve RAG senaryoları')
    parser.add_argument('--live', action='store_true', help='Yapılandırılmış gerçek modele istek gönder')
    args = parser.parse_args()
    run_cases = cases()
    records = []
    commit, dirty = commit_info()
    now = datetime.now(timezone.utc)
    with TemporaryDirectory() as directory:
        client = create_app(Path(directory) / 'eval.sqlite3').test_client()
        if args.live and not ai_search.enabled():
            parser.exit(2, 'Canlı kontrol için üç LLM ayarı da gerekli.\n')
        mode = 'live' if args.live else 'offline_mock'
        model = os.getenv('LLM_MODEL') if args.live else 'stub'
        print(f'Mod: {mode} | Model: {model}')
        for case in run_cases:
            if args.live:
                response = client.post('/api/ai-search', json={'message': case['message']})
            else:
                stub = case.get('mock_output', case['expected_filters'])
                body = json.dumps({'choices': [{'message': {'content': json.dumps(stub)}}]})
                env = {'LLM_BASE_URL': 'https://example.invalid', 'LLM_API_KEY': 'stub', 'LLM_MODEL': 'stub'}
                with patch.dict(os.environ, env), patch.object(ai_search, 'urlopen', return_value=io.BytesIO(body.encode())):
                    response = client.post('/api/ai-search', json={'message': case['message']})
            problem = check_result(response, case)
            records.append({'id': case['id'], 'name': case['name'], 'group': case['group'],
                            'passed': problem is None, 'problem': problem})
            print(f"{'BAŞARISIZ' if problem else 'GEÇTİ'} | {case['id']} | {case['name']}" + (f' | {problem}' if problem else ''))
    passed = sum(record['passed'] for record in records)
    report = {'date_utc': now.isoformat(), 'mode': mode, 'model': model, 'commit': commit,
              'dirty_worktree': dirty, 'total': len(records), 'passed': passed,
              'failed': len(records)-passed, 'cases': records}
    path = ROOT / 'reports' / f"{now.strftime('%Y%m%dT%H%M%S%fZ')}_{mode}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'Sonuç: {passed}/{len(records)} | Rapor: {path}')
    return int(passed != len(records))


if __name__ == '__main__':
    raise SystemExit(main())
