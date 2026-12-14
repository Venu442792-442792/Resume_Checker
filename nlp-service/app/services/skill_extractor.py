import json
import logging

import spacy
from spacy.matcher import PhraseMatcher
from spacy.util import filter_spans

from app.core.config import settings
from app.services.skill_normalizer import CASE_SENSITIVE_SKILLS, SKILL_ALIASES, skill_key

logger = logging.getLogger(__name__)

# Tokens spaCy's default English tokenizer would otherwise split apart
# (e.g. "C++" -> "C", "+", "+"), which would break phrase matching.
_SPECIAL_CASE_TOKENS = ["C++", "C#", ".NET"]


class SkillExtractor:
    """
    Loads spaCy once and builds a PhraseMatcher over the skills taxonomy
    PLUS the alias table (see skill_normalizer.SKILL_ALIASES).

    Matching is case-insensitive (attr="LOWER") and multi-word-aware, so
    "spring boot", "Spring Boot" and "SPRING BOOT" all resolve to the
    canonical entry "Spring Boot". Aliases such as "ReactJS", "Postgres",
    "K8s" or "ML" resolve to their canonical skill ("React", "PostgreSQL",
    "Kubernetes", "Machine Learning").

    Very short / ambiguous entries (e.g. "Go", "R", "ML") are only accepted
    with their exact casing so ordinary English words don't become skills.
    """

    def __init__(self) -> None:
        logger.info("Loading spaCy model '%s'...", settings.spacy_model)
        self.nlp = spacy.load(settings.spacy_model, disable=["ner", "lemmatizer"])

        for token_text in _SPECIAL_CASE_TOKENS:
            self.nlp.tokenizer.add_special_case(token_text, [{"ORTH": token_text}])

        self.taxonomy: list[str] = self._load_taxonomy()
        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")

        # surface form (lowercase) -> canonical taxonomy name
        self._canonical_by_lower: dict[str, str] = {}
        # surface forms that must match with exact casing
        self._exact_case: dict[str, str] = {}

        for skill in self.taxonomy:
            self._register(skill, skill)

        taxonomy_keys = {skill_key(s) for s in self.taxonomy}
        for alias, canonical in SKILL_ALIASES.items():
            if skill_key(canonical) not in taxonomy_keys:
                logger.warning("Alias '%s' -> '%s' ignored: target not in taxonomy", alias, canonical)
                continue
            if alias.lower() not in self._canonical_by_lower:
                self._register(alias, canonical)

        patterns = [self.nlp.make_doc(surface) for surface in self._canonical_by_lower]
        self.matcher.add("SKILLS", patterns)

        logger.info(
            "Skill extractor ready: %d taxonomy entries, %d match patterns (incl. aliases).",
            len(self.taxonomy), len(patterns),
        )

    def _register(self, surface: str, canonical: str) -> None:
        self._canonical_by_lower[surface.lower()] = canonical
        if surface in CASE_SENSITIVE_SKILLS:
            self._exact_case[surface.lower()] = surface

    def _load_taxonomy(self) -> list[str]:
        with open(settings.skills_taxonomy_path, "r", encoding="utf-8") as f:
            skills = json.load(f)
        # De-duplicate while preserving order, in case the taxonomy file
        # ever gets edited with an accidental repeat.
        seen = set()
        unique = []
        for skill in skills:
            key = skill.lower()
            if key not in seen:
                seen.add(key)
                unique.append(skill)
        return unique

    def extract(self, text: str) -> list[str]:
        """Returns the sorted, de-duplicated list of canonical skills found in text."""
        if not text or not text.strip():
            return []

        doc = self.nlp(text)
        # Keep only the LONGEST match for any stretch of text, so "Spring Boot"
        # doesn't also yield "Spring Framework" (from the short alias "Spring").
        spans = filter_spans([doc[start:end] for _id, start, end in self.matcher(doc)])

        found: set[str] = set()
        for span in spans:
            span_text = span.text
            lower = span_text.lower()
            canonical = self._canonical_by_lower.get(lower)
            if canonical is None:
                continue
            required_case = self._exact_case.get(lower)
            if required_case is not None and span_text != required_case:
                continue  # e.g. the English word "go" is not the Go language
            found.add(canonical)

        return sorted(found, key=str.lower)


# Loaded once at process startup and reused for every request — spaCy model
# loading and matcher construction are too expensive to repeat per-request.
skill_extractor = SkillExtractor()
