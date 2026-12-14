import pytest
from fastapi.testclient import TestClient

from app.services.similarity_engine import compute_match
from app.services.skill_normalizer import canonicalize, skill_key, split_skill_list
from main import app

client = TestClient(app)

RESUME_TEXT = (
    "Software engineer. Skills: Java, JavaScript, MySQL, PostgreSQL, Python, "
    "React, Spring Boot, REST APIs. Built web applications."
)
RESUME_SKILLS = ["Java", "JavaScript", "MySQL", "PostgreSQL", "Python", "React", "Spring Boot", "REST APIs"]
JOB_TEXT = "Full stack developer. Required: Java, React, Spring Boot, MySQL, REST API."


def test_comma_joined_job_skills_are_split():
    """The screenshot bug: ONE string holding five skills."""
    score, matched, missing = compute_match(
        RESUME_TEXT, RESUME_SKILLS, JOB_TEXT, ["Java, React, Spring Boot, MySQL, REST API"]
    )
    assert set(matched) == {"Java", "React", "Spring Boot", "MySQL", "REST APIs"}
    assert missing == []
    assert score >= 70


def test_singular_plural_and_punctuation_variants_match():
    _, matched, missing = compute_match(
        "x", ["ReactJS", "Postgres", "NodeJS", "Spring Boot"], "y",
        ["React.js", "PostgreSQL", "Node.js", "SpringBoot"],
    )
    assert len(matched) == 4 and missing == []


def test_aliases_match():
    _, matched, _ = compute_match("x", ["Machine Learning"], "y", ["ML"])
    assert matched == ["Machine Learning"]


def test_java_is_not_javascript():
    _, matched, missing = compute_match("x", ["JavaScript"], "y", ["Java"])
    assert matched == [] and missing == ["Java"]


def test_split_and_keys():
    assert split_skill_list(["Java, React;MySQL\n- Docker", " ", None]) == ["Java", "React", "MySQL", "Docker"]
    assert split_skill_list(["CI/CD, .NET"]) == ["CI/CD", ".NET"]
    assert skill_key("C++") == "c++" and skill_key("React.js") == "reactjs"
    assert canonicalize("rest api") == "REST APIs"


@pytest.mark.parametrize("job_skills", [
    ["Java, React, Spring Boot, MySQL, REST API"],   # one joined string
    ["Java", "React", "Spring Boot", "MySQL", "REST API"],  # singular variant
    [],                                              # nothing sent -> extracted from job text
])
def test_match_endpoint_end_to_end(job_skills):
    res = client.post("/match", json={
        "resume_text": RESUME_TEXT, "resume_skills": RESUME_SKILLS,
        "job_text": JOB_TEXT, "job_skills": job_skills,
    })
    body = res.json()
    assert res.status_code == 200
    assert len(body["matched_skills"]) == 5 and body["missing_skills"] == []
    assert body["match_score"] >= 70


def test_endpoint_recovers_when_resume_skills_list_is_empty():
    res = client.post("/match", json={
        "resume_text": RESUME_TEXT, "resume_skills": [],
        "job_text": JOB_TEXT, "job_skills": ["Java", "React"],
    })
    assert res.json()["missing_skills"] == []


def test_endpoint_still_reports_genuinely_missing_skills():
    res = client.post("/match", json={
        "resume_text": "Graphic designer. Photoshop, Illustrator.", "resume_skills": [],
        "job_text": "Needs Java, Spring Boot, PostgreSQL.", "job_skills": [],
    })
    body = res.json()
    assert body["matched_skills"] == []
    assert set(body["missing_skills"]) == {"Java", "Spring Boot", "PostgreSQL"}
    assert body["match_score"] < 15


def test_extractor_aliases_and_false_positives():
    from app.services.skill_extractor import skill_extractor as ex
    found = ex.extract("Worked with ReactJS, Postgres, K8s and ML. Ready to go to the store, 5 ml dose.")
    assert {"React", "PostgreSQL", "Kubernetes", "Machine Learning"} <= set(found)
    assert "Go" not in found
