import unittest
from rag import recommend


def listing(id, description, pets=None):
    return dict(id=id, name=f'Ev {id}', area='Sapanca', description=description,
                pets_allowed=pets, source='Test kaydı', updated_on='2026-12-24')


class RagTests(unittest.TestCase):
    def test_ranking_and_source(self):
        items = [listing(1, 'Orman içinde'), listing(2, 'Göl manzaralı')]
        result = recommend('göl manzaralı', items)
        self.assertEqual(result[0]['id'], 2)
        self.assertEqual(result[0]['rag_sources'][0]['parca_no'], 1)
        self.assertEqual(result[0]['rag_sources'][0]['ilan_id'], 2)

    def test_only_eligible_and_limit(self):
        items = [listing(i, 'Teras') for i in range(1, 6)]
        self.assertEqual([x['id'] for x in recommend('teras', items)], [1, 2, 3])
        self.assertEqual(recommend('teras', []), [])

    def test_policy_unknown(self):
        result = recommend('evcil hayvan politikası', [listing(1, 'Orman')])
        self.assertIn('bilinmiyor', result[0]['rag_explanation'])
        self.assertEqual(result[0]['rag_sources'][0]['parca_no'], 2)

    def test_no_match(self):
        items = [listing(2, 'Teras'), listing(1, 'Göl')]
        result = recommend('xyz', items)
        self.assertEqual([x['id'] for x in result], [2, 1])
        self.assertEqual(result[0]['rag_score'], 0)

    def test_no_mutation(self):
        item = listing(1, 'Teras')
        recommend('teras', [item])
        self.assertNotIn('rag_sources', item)
