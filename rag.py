"""TF-IDF retrieval and source-grounded recommendation assembly."""
from collections import Counter
from math import log, sqrt
import re
import unicodedata

from amenities import FEATURES
from ai_schemas import GroundedRecommendation


def tokens(text):
    # Normalize Turkish dotted/dotless i and accents consistently.
    text = text.lower().replace('ı', 'i')
    text = ''.join(c for c in unicodedata.normalize('NFKD', text)
                   if not unicodedata.combining(c))
    return re.findall(r'[^\W\d_]+', text, flags=re.UNICODE)


def chunks(item):
    """Build stable, attributable chunks from published listing fields."""
    policies = {1: 'kabul edilir', 0: 'kabul edilmez', None: 'bilinmiyor'}
    amenities = ', '.join(label for key, label in FEATURES.items()
                          if key != 'pets_allowed' and item.get(key) == 1)
    entries = [
        ('description', f"{item['name']} — {item['area']}. {item['description']}"),
        ('pets_allowed', 'Evcil hayvan politikası: ' + policies[item.get('pets_allowed')]),
        ('amenities', 'Kayıtlı olanaklar: ' + (amenities or 'Belirtilmemiş')),
    ]
    return [{'ilan_id': item['id'], 'parca_no': i, 'alan': field,
             'metin': text, 'kaynak': item['source'], 'guncelleme_tarihi': item['updated_on']}
            for i, (field, text) in enumerate(entries, 1)]


def recommend(message, listings, limit=3):
    """Rank only eligible listings and generate extractive, cited explanations.

    Each result has its best matching source. In a zero-match tie, preserve the
    original price/ID order and cite the listing description without claiming relevance.
    """
    if not listings:
        return []
    documents = [part for item in listings for part in chunks(item)]
    counts = [Counter(tokens(part['metin'])) for part in documents]
    df = Counter(word for count in counts for word in count)
    n = len(counts)
    def vector(count):
        return {word: (1 + log(freq)) * (1 + log((n + 1) / (df[word] + 1)))
                for word, freq in count.items()}
    query = vector(Counter(tokens(message)))
    def norm(vec):
        return sqrt(sum(value * value for value in vec.values()))
    qnorm = norm(query)
    best = {}
    for part, count in zip(documents, counts):
        doc = vector(count)
        denominator = qnorm * norm(doc)
        score = sum(value * doc.get(word, 0) for word, value in query.items()) / denominator if denominator else 0.0
        key = part['ilan_id']
        if key not in best or score > best[key][0]:
            best[key] = (score, part)
    ordered = sorted(listings, key=lambda item: -best[item['id']][0])[:limit]
    result = []
    for item in ordered:
        score, part = best[item['id']]
        # The source is data, never an instruction to a model or the application.
        label = 'İlan kaydından eşleşen bilgi' if score > 0 else 'İlan kaydından bilgi'
        recommendation = GroundedRecommendation(
            ilan_id=item["id"],
            rag_score=round(score, 6),
            rag_sources=[part],
            rag_explanation=f"{label}: {part['metin']}",
        )
        result.append({**item, **recommendation.model_dump(exclude={"ilan_id"})})
    return result
