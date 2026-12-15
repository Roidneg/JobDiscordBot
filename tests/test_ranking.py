from dataclasses import replace
from unittest.mock import patch

from src.main import _match_key, collect_all, load_config, rank_new_jobs
from src.models import Job
from src.scoring import ScoredJob


def make_job(job_id: str, title: str) -> Job:
    return Job(
        job_id=job_id,
        title=title,
        company="Example",
        location="Remote - United States",
        url=f"https://example.com/{job_id}",
        source="test",
    )


def test_ranking_balances_categories_without_repeating_jobs():
    project_job = make_job("1", "Project Manager")
    shared_job = make_job("2", "AI Project Manager")
    art_job = make_job("3", "AI Artist")
    another_project_job = make_job("4", "Program Manager")

    scored = {
        "1": ScoredJob(project_job, 20, (), ("project_management",)),
        "2": ScoredJob(
            shared_job,
            15,
            (),
            ("project_management", "design_art"),
        ),
        "3": ScoredJob(art_job, 5, (), ("design_art",)),
        "4": ScoredJob(
            another_project_job,
            10,
            (),
            ("project_management",),
        ),
    }

    config = {
        "search": {
            "max_jobs_per_run": 4,
            "categories": {
                "project_management": {},
                "design_art": {},
            },
        }
    }

    jobs = [project_job, shared_job, art_job, another_project_job]

    with patch("src.main.score_job", side_effect=lambda job, _: scored[job.job_id]):
        result = rank_new_jobs(jobs, config, seen=set())

    selected_ids = [item.job.job_id for item in result]

    assert selected_ids == ["1", "2", "4", "3"]
    assert len(selected_ids) == len(set(selected_ids))


def test_small_digest_includes_different_categories():
    project_job = make_job("1", "Project Manager")
    another_project_job = make_job("2", "Program Manager")
    art_job = make_job("3", "AI Artist")

    scored = {
        "1": ScoredJob(project_job, 20, (), ("project_management",)),
        "2": ScoredJob(another_project_job, 15, (), ("project_management",)),
        "3": ScoredJob(art_job, 5, (), ("design_art",)),
    }

    config = {
        "search": {
            "max_jobs_per_run": 2,
            "categories": {
                "project_management": {},
                "design_art": {},
            },
        }
    }

    jobs = [project_job, another_project_job, art_job]

    with patch("src.main.score_job", side_effect=lambda job, _: scored[job.job_id]):
        result = rank_new_jobs(jobs, config, seen=set())

    assert [item.job.job_id for item in result] == ["1", "3"]


def test_personal_profile_prioritizes_role_matches_then_rotates_other_categories():
    config = load_config()
    config["search"]["max_jobs_per_run"] = 5
    project = replace(
        make_job("project", "Technical Program Manager"),
        description="Coordinate LLM evaluation projects with Python and SQL.",
    )
    data = replace(
        make_job("data", "Data Analyst"),
        description="Analyze reports using Python and SQL.",
    )
    artist = make_job("artist", "AI Artist")
    eval_job = replace(
        make_job("eval", "Model Quality Engineer"),
        description="Evaluate LLM outputs and maintain regression suites.",
    )
    ops = make_job("ops", "AI Operations Lead")
    shared = make_job("shared", "LLM Evals Engineer")
    jobs = [project, data, artist, shared, ops, eval_job, shared]

    ranked = rank_new_jobs(jobs, config, seen=set())

    assert [item.job.job_id for item in ranked] == ["eval", "ops", "shared", "project", "data"]
    assert ranked[3].score > ranked[0].score

    config["search"]["active_profile"] = None
    rotated = rank_new_jobs(jobs, config, seen=set())

    assert [item.job.job_id for item in rotated] == ["project", "data", "shared", "eval", "ops"]


def test_personal_profile_respects_seen_keys_eligibility_and_digest_limit():
    config = load_config()
    config["search"]["max_jobs_per_run"] = 1
    seen_job = make_job("seen-id", "AI Trust Engineer")
    seen_other_source = make_job("seen-other-source", "AI Operations Lead")
    ineligible = replace(
        make_job("canada", "LLM Evals Engineer"),
        location="Remote - Canada",
    )
    ops = make_job("ops", "Data Annotator")
    project = make_job("project", "Technical Program Manager")
    jobs = [seen_job, seen_other_source, ineligible, project, ops]
    seen = {"seen-id", _match_key(seen_other_source)}

    ranked = rank_new_jobs(jobs, config, seen=seen)

    assert [item.job.job_id for item in ranked] == ["ops"]

    config["search"]["max_jobs_per_run"] = 0
    assert rank_new_jobs(jobs, config, seen=seen) == []


def test_collection_prefers_direct_listing_over_remotive_duplicate():
    direct_job = make_job("direct:1", "AI Artist")
    remotive_job = make_job("remotive:1", "AI Artist")

    config = {
        "sources": {
            "ashby": [
                {"company": "Example", "board": "example"},
            ],
            "remotive": {"enabled": True},
        }
    }

    with (
        patch("src.main.collect_ashby", return_value=[direct_job]),
        patch("src.main.collect_remotive", return_value=[remotive_job]),
    ):
        jobs = collect_all(config)

    assert len(jobs) == 1
    assert jobs[0].job_id == "direct:1"
