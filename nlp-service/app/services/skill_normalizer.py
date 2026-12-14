"""
Skill normalization helpers shared by the extractor and the matcher.

Three problems are solved here:

1. LIST SHAPE  - the backend may send required skills as ONE comma-joined
   string (["Java, React, Spring Boot"]) instead of a real list.
   `split_skill_list` turns that back into individual skills.

2. SPELLING    - "React.js", "ReactJS", "react js" and "React" are one skill;
   "REST API" and "REST APIs" are one skill. `skill_key` reduces any
   spelling to a comparison key, so punctuation/spacing/case never matter.

3. ALIASES     - "ML" -> "Machine Learning", "Postgres" -> "PostgreSQL".
   Only add genuinely identical skills here (Java != JavaScript!).
"""

import json
import re
from functools import lru_cache

# alias (any spelling) -> canonical name. Canonical names should exist in
# skills_taxonomy.json so reports show the same label everywhere.
SKILL_ALIASES: dict[str, str] = {
    # Languages
    "JS": "JavaScript",
    "ECMAScript": "JavaScript",
    "TS": "TypeScript",
    "Golang": "Go",
    "CPP": "C++",
    "CSharp": "C#",
    # Frontend
    "React.js": "React",
    "ReactJS": "React",
    "Vue": "Vue.js",
    "VueJS": "Vue.js",
    "Angular.js": "Angular",
    "AngularJS": "Angular",
    "NextJS": "Next.js",
    "TailwindCSS": "Tailwind CSS",
    "Tailwind": "Tailwind CSS",
    # Backend
    "Node": "Node.js",
    "NodeJS": "Node.js",
    "Express": "Express.js",
    "ExpressJS": "Express.js",
    "Spring": "Spring Framework",
    "SpringBoot": "Spring Boot",
    "Nest.js": "NestJS",
    "RoR": "Ruby on Rails",
    "Rails": "Ruby on Rails",
    # Databases
    "Postgres": "PostgreSQL",
    "Postgre SQL": "PostgreSQL",
    "Mongo": "MongoDB",
    "Mongo DB": "MongoDB",
    "Elastic Search": "Elasticsearch",
    "My SQL": "MySQL",
    "Oracle": "Oracle Database",
    # Cloud / DevOps
    "Amazon Web Services": "AWS",
    "GCP": "Google Cloud Platform",
    "Google Cloud": "Google Cloud Platform",
    "K8s": "Kubernetes",
    "CICD": "CI/CD",
    "CI CD": "CI/CD",
    "Github Actions": "GitHub Actions",
    "Gitlab CI": "GitLab CI",
    # Data / ML
    "ML": "Machine Learning",
    "DL": "Deep Learning",
    "NLP": "Natural Language Processing",
    "Sklearn": "scikit-learn",
    "Scikit Learn": "scikit-learn",
    "Pyspark": "Apache Spark",
    "Spark": "Apache Spark",
    "PowerBI": "Power BI",
    "Data Viz": "Data Visualization",
    # APIs / architecture
    "REST API": "REST APIs",
    "RESTful API": "REST APIs",
    "RESTful APIs": "REST APIs",
    "RESTful Web Services": "REST APIs",
    "REST": "REST APIs",
    "Microservice": "Microservices",
    "Micro services": "Microservices",
    "Web Sockets": "WebSockets",
    "WebSocket": "WebSockets",
    "OAuth2": "OAuth",
    "OAuth 2.0": "OAuth",
    "Message Queue": "Message Queues",
    # Testing / process
    "TDD": "Test-Driven Development",
    "Unit Testing with JUnit": "JUnit",
    "Py Test": "PyTest",
    # Mobile
    "Android": "Android Development",
    "iOS": "iOS Development",
    "ReactNative": "React Native",
}

# Entries this short (or ambiguous common words) are only accepted by the
# extractor when written with the exact casing below, so that the English
# word "go" or the unit "ml" in a resume don't turn into skills.
CASE_SENSITIVE_SKILLS: set[str] = {"Go", "C", "R", "ML", "DL", "JS", "TS", "NLP", "Rails", "Spark", "Node", "Spring", "Express", "Oracle", "Mongo", "Android", "iOS", "Tailwind", "Vue", "REST"}

_SPLIT_RE = re.compile(r"[,;|\n\r•·●▪]+")
_BULLET_RE = re.compile(r"^\s*(?:[-–—*•·●▪>]+\s+|\d+[.)]\s+)")


def skill_key(skill: str) -> str:
    """Comparison key: lowercase, keep only letters, digits, '+' and '#'.

    'React.js' -> 'reactjs'   'Spring Boot' -> 'springboot'
    'C++' -> 'c++'            'REST APIs' -> 'restapis'
    """
    return re.sub(r"[^a-z0-9+#]", "", (skill or "").lower())


@lru_cache(maxsize=1)
def _canonical_by_key() -> dict[str, str]:
    """key -> canonical display name, built from the taxonomy + alias table."""
    # Imported lazily so this module has no hard dependency on spaCy.
    from app.core.config import settings

    mapping: dict[str, str] = {}
    try:
        with open(settings.skills_taxonomy_path, "r", encoding="utf-8") as f:
            for skill in json.load(f):
                mapping[skill_key(skill)] = skill
    except (OSError, ValueError):
        pass  # taxonomy unavailable -> aliases only (still safe)

    for alias, canonical in SKILL_ALIASES.items():
        mapping.setdefault(skill_key(alias), canonical)
    return mapping


def canonicalize(skill: str) -> str:
    """Return the canonical display name for a skill, or the cleaned original."""
    cleaned = re.sub(r"\s+", " ", (skill or "").strip())
    return _canonical_by_key().get(skill_key(cleaned), cleaned)


def split_skill_list(skills: list[str] | str | None) -> list[str]:
    """
    Flatten whatever the backend sent into a clean list of individual skills.

    ["Java, React, Spring Boot"]  -> ["Java", "React", "Spring Boot"]
    "Java; React\\nMySQL"          -> ["Java", "React", "MySQL"]
    Duplicates (by key) are removed, original order is kept.
    """
    if skills is None:
        return []
    if isinstance(skills, str):
        skills = [skills]

    result: list[str] = []
    seen: set[str] = set()
    for entry in skills:
        for part in _SPLIT_RE.split(entry or ""):
            part = _BULLET_RE.sub("", part).strip()
            key = skill_key(part)
            if key and key not in seen:
                seen.add(key)
                result.append(part)
    return result
