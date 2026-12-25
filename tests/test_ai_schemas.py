import unittest

from pydantic import ValidationError

from ai_schemas import GroundedRecommendation, SearchOutput
from ai_search import explicit_filters, response_settings, token_usage, unsupported_amenity_name


class AiSchemaTests(unittest.TestCase):
    def test_usage_records_only_provider_counters(self):
        result = token_usage({"usage": {
            "prompt_tokens": 90, "completion_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": 30, "other": 1},
            "unknown": "ignored",
        }})
        self.assertEqual(result, {"prompt_tokens": 90, "completion_tokens": 20, "cached_prompt_tokens": 30})
        self.assertIsNone(token_usage({"usage": {"prompt_tokens": True, "completion_tokens": 20}}))

    def test_unsupported_requirement_retains_original_turkish_wording(self):
        message = "Tenis kortu zorunlu."
        self.assertEqual(unsupported_amenity_name(message, "Tennis court"), "Tenis kortu")
        self.assertEqual(unsupported_amenity_name(message, "Tenis kortu"), "Tenis kortu")

    def test_explicit_search_facts_preserve_declared_group_and_typed_budget(self):
        self.assertEqual(
            explicit_filters("Yedi kişiyiz, gecelik en çok 9.500 TL. Manzara tercihtir."),
            {"guests": 7, "budget": 9500, "budget_type": "nightly"},
        )
        self.assertEqual(explicit_filters("İki kişilik bir yer. Bütçe 9500 TL."), {})

    def test_groq_strict_schema_requires_nullable_fields_and_excludes_unknown_fields(self):
        settings = response_settings("https://api.groq.com/openai/v1", "openai/gpt-oss-20b")
        output = settings["response_format"]["json_schema"]
        self.assertTrue(output["strict"])
        schema = output["schema"]
        self.assertCountEqual(schema["required"], SearchOutput.model_fields)
        self.assertFalse(schema["additionalProperties"])
        self.assertIn({"type": "null"}, schema["properties"]["guests"]["anyOf"])

    def test_other_providers_keep_portable_json_mode(self):
        settings = response_settings("https://example.invalid/v1", "openai/gpt-oss-20b")
        self.assertEqual(settings["response_format"], {"type": "json_object"})
        self.assertNotIn("reasoning_effort", settings)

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
