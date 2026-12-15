import pytest

from src.main import load_config
from src.models import Job
from src.scoring import score_job


CONFIG = {
    "require_remote": True,
    "minimum_score": 5,

    "allowed_location_terms": [
        "us",
        "u.s.",
        "usa",
        "united states",
    ],

    "categories": {
        "project_management": {
            "label": "Project / Program Management",
            "title_terms": [
                "project manager",
                "program manager",
                "technical project manager",
                "technical program manager",
            ],
        },

        "data": {
            "label": "Data & Analytics",
            "title_terms": [
                "data analyst",
                "data engineer",
            ],
        },
    },

    "excluded_title_terms": [
        "sales",
    ],

    "excluded_location_terms": [
        "canada",
        "emea",
    ],

    "weights": {
        "project manager": 5,
        "llm": 4,
        "evaluation": 5,
        "python": 3,
    },
}


def test_remote_ai_project_manager_scores():
    job = Job(
        job_id="1",
        title="AI Project Manager",
        company="Example",
        location="Remote - United States",
        url="https://example.com/job/1",
        source="test",
        description="LLM evaluation workflows and Python.",
    )
    result = score_job(job, CONFIG)
    assert result is not None
    assert result.score >= 14
    assert "project_management" in result.categories


def test_non_remote_job_is_filtered():
    job = Job(
        job_id="2",
        title="Project Manager",
        company="Example",
        location="New York, NY",
        url="https://example.com/job/2",
        source="test",
        description="LLM evaluation workflows.",
    )
    assert score_job(job, CONFIG) is None


def test_excluded_location_is_filtered():
    job = Job(
        job_id="3",
        title="Data Analyst",
        company="Example",
        location="Remote - Canada",
        url="https://example.com/job/3",
        source="test",
        description="Python and evaluation.",
    )
    assert score_job(job, CONFIG) is None


@pytest.mark.parametrize("title", [
    "AI Operations Specialist",
    "AI Data Operations Manager",
    "Operations Lead, Artificial Intelligence",
    "AI/ML Ops Lead",
    "Data Annotator",
    "Annotation Quality Analyst",
    "Data Labelling Team Lead",
    "LLM Trainer",
    "AI Training Data Specialist",
    "AI Lead",
    "Lead AI Engineer",
    "AI Engineering Lead",
    "Head of Generative AI",
])
def test_ai_operations_titles_qualify_without_description_keywords(title):
    config = load_config()["search"]
    job = Job(
        job_id="1",
        title=title,
        company="Example",
        location="Remote - United States",
        url="https://example.com/1",
        source="test",
    )

    result = score_job(job, config)

    assert result is not None
    assert "ai_operations" in result.categories
    assert result.score >= config["minimum_score"]


@pytest.mark.parametrize("title", [
    "AI Lead Generation Specialist",
    "AIOps Specialist",
    "OpenAI Lead Generation Specialist",
    "Sales Coordinator",
])
def test_ai_operations_category_requires_a_relevant_title(title):
    config = load_config()["search"]
    job = Job(
        job_id="1",
        title=title,
        company="Example",
        location="Remote - United States",
        url="https://example.com/1",
        source="test",
        description="Support AI operations, LLM evaluation, and data annotation teams.",
    )

    assert score_job(job, config) is None


@pytest.mark.parametrize("location", ["United States", "Remote - Canada"])
def test_ai_operations_titles_still_require_an_eligible_remote_location(location):
    config = load_config()["search"]
    job = Job(
        job_id="1",
        title="AI Operations Lead",
        company="Example",
        location=location,
        url="https://example.com/1",
        source="test",
    )

    assert score_job(job, config) is None


def make_remote_job(title, description="", location="Remote - United States"):
    return Job(
        job_id="1",
        title=title,
        company="Example",
        location=location,
        url="https://example.com/1",
        source="test",
        description=description,
    )


@pytest.mark.parametrize("title", [
    "AI Trust Engineer",
    "AI Evaluation Engineer",
    "AI QA Engineer",
    "LLM Evals Engineer",
    "AI/ML QA Engineer",
    "Model Evaluation Engineer",
])
def test_explicit_ai_evaluation_titles_qualify_with_sparse_descriptions(title):
    config = load_config()["search"]

    result = score_job(make_remote_job(title), config)

    assert result is not None
    assert "ai_evaluation_qa" in result.categories
    assert result.score >= config["minimum_score"]


@pytest.mark.parametrize("location", ["United States", "Remote - Canada"])
def test_ai_trust_title_still_requires_an_eligible_remote_location(location):
    config = load_config()["search"]

    assert score_job(make_remote_job("AI Trust Engineer", location=location), config) is None


def test_ai_evaluation_signals_are_explained_and_each_scored_once():
    config = load_config()["search"]
    description = "Run LLM evals, test prompts, maintain regression suites, and curate golden datasets."
    job = make_remote_job("AI Trust Engineer", description)
    repeated_job = make_remote_job(job.title, f"{description} {description}")

    result = score_job(job, config)
    repeated_result = score_job(repeated_job, config)

    assert result is not None
    assert repeated_result is not None
    assert result.score == repeated_result.score
    assert result.reasons[:4] == (
        "model evaluation", "prompt testing", "regression testing", "golden datasets",
    )


def test_ai_operations_leadership_duties_raise_score():
    config = load_config()["search"]
    title = "AI Operations Lead"
    description = (
        "Own end-to-end delivery, set annotation quality standards, "
        "lead a team, and coach annotators."
    )

    sparse = score_job(make_remote_job(title), config)
    detailed = score_job(make_remote_job(title, description), config)

    assert sparse is not None
    assert detailed is not None
    assert detailed.score > sparse.score
    assert set(detailed.reasons) >= {
        "annotation quality", "annotator coaching", "delivery ownership",
        "quality standards", "team leadership",
    }


@pytest.mark.parametrize("title", ["Model Quality Engineer", "QA Engineer"])
def test_model_evaluation_duties_qualify_generic_titles(title):
    config = load_config()["search"]
    description = "Evaluate LLM outputs and maintain regression suites."

    result = score_job(make_remote_job(title, description), config)

    assert result is not None
    assert "ai_evaluation_qa" in result.categories
    assert result.reasons[:2] == ("model evaluation", "regression testing")
    assert "matching title" not in result.reasons
    if title == "QA Engineer":
        assert "qa" in result.categories


def test_annotation_duties_qualify_generic_titles():
    config = load_config()["search"]
    description = "Audit annotation quality and coach annotators."

    result = score_job(make_remote_job("Quality Program Coordinator", description), config)

    assert result is not None
    assert result.categories == ("ai_operations",)
    assert result.reasons[:2] == ("annotation quality", "annotator coaching")


@pytest.mark.parametrize("description", [
    "Own model evaluation, run LLM evals, and evaluate LLM outputs.",
    "Use AI tools while running regression tests and curating golden datasets.",
    "Support model evaluation and coach annotators.",
    "Own delivery, set quality standards, and lead a team.",
])
def test_generic_titles_need_distinct_signals_and_role_specific_evidence(description):
    config = load_config()["search"]

    assert score_job(make_remote_job("Quality Program Coordinator", description), config) is None


@pytest.mark.parametrize("title, location", [
    ("Model Quality Engineer", "United States"),
    ("Model Quality Engineer", "Remote - Canada"),
    ("Account Executive", "Remote - United States"),
])
def test_description_matches_still_require_an_eligible_title_and_remote_location(title, location):
    config = load_config()["search"]
    description = "Own model evaluation and build regression suites."

    assert score_job(make_remote_job(title, description, location), config) is None
