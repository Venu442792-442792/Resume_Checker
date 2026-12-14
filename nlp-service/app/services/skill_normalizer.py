
import re

SKILL_ALIASES = {
    "ml": "machine learning",
    "ai": "artificial intelligence",
    "react.js": "react",
    "reactjs": "react",
    "springboot": "spring boot",
    "nodejs": "node.js",
    "postgres": "postgresql",
    "postgres sql": "postgresql",
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "dotnet": ".net",
}

def normalize_skill(skill: str) -> str:
    skill = skill.lower().strip()

    # Remove unnecessary spaces around punctuation
    skill = re.sub(r"\s*\.\s*", ".", skill)
    skill = re.sub(r"\s+", " ", skill)

    # Resolve known aliases
    return SKILL_ALIASES.get(skill, skill)


def normalize_skills(skills: list[str]) -> set[str]:
    return {normalize_skill(skill) for skill in skills}
