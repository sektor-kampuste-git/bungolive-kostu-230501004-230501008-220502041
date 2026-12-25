import unittest

from pydantic import ValidationError

from ai_schemas import GroundedRecommendation, SearchOutput


class AiSchemaTests(unittest.TestCase):
    def test_provider_fields_require_expected_types_and_ranges(self):
        for content in (
            '{"guests":"2"}',
            '{"guests":31}',
            '{"budget":0}',
            '{"pets_allowed":"true"}',
            '{"check_in":"25-12-2026"}',
        ):
            with self.subTest(content=content), self.assertRaises(ValidationError):
                SearchOutput.model_validate_json(content)

    def test_recommendation_checks_listing_id_and_quoted_text(self):
        source = {
            "ilan_id": 1,
            "parca_no": 1,
            "alan": "description",
            "metin": "Göl manzaralı",
            "kaynak": "Test kaydı",
            "guncelleme_tarihi": "2026-12-25",
        }
        for listing_id, explanation in ((2, source["metin"]), (1, "Orman içinde")):
            with self.subTest(listing_id=listing_id), self.assertRaises(ValidationError):
                GroundedRecommendation(
                    ilan_id=listing_id,
                    rag_score=0.5,
                    rag_sources=[source],
                    rag_explanation=explanation,
                )
