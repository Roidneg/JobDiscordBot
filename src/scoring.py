from __future__ import annotations

from dataclasses import dataclass
import re

from src.models import Job



@dataclass(frozen=True)
class ScoredJob:
    job: Job
    score: int
    reasons: tuple[str, ...]
    categories: tuple[str, ...]


def _haystack(job: Job) -> str:
    metadata = " ".join(str(v) for v in job.metadata.values())
    return f" {job.title} {job.location} {job.description} {metadata} ".lower()


def is_remote(job: Job) -> bool:
    workplace_type = str(
        job.metadata.get("workplace_type", "")
    ).lower()

    location_text = (
        f"{job.location} {workplace_type}"
    ).lower()

    remote_terms = (
        "remote",
        "distributed",
        "work from home",
        "anywhere",
    )

    return any(
        term in location_text
        for term in remote_terms
    )

def get_remote_warnings(job: Job) -> list[str]:
    """Find possible in-office requirements in a job description."""
    description = job.description.lower()

    warning_phrases = (
        "hybrid schedule",
        "hybrid role",
        "onsite required",
        "on-site required",
        "in-office required",
        "days in the office",
        "days per week in the office",
        "must work in the office",
    )

    return [
        phrase
        for phrase in warning_phrases
        if phrase in description
    ]


def title_is_relevant(job: Job, config: dict) -> bool:
    title = job.title.lower()

    excluded = [str(x).lower() for x in config.get("excluded_title_terms", [])]
    if any(term in title for term in excluded):
        return False

    required = [str(x).lower() for x in config.get("title_terms", [])]
    return not required or any(term in title for term in required)


def location_is_allowed(
    job: Job,
    config: dict,
) -> bool:
    location = job.location.lower()

    allowed = [
        str(term).lower()
        for term in config.get(
            "allowed_location_terms",
            [],
        )
    ]

    if allowed:
        return any(
            re.search(rf"(?<!\w){re.escape(term)}(?!\w)", location)
            for term in allowed
        )

    excluded = [
        str(term).lower()
        for term in config.get(
            "excluded_location_terms",
            [],
        )
    ]

    return not any(
        term in location
        for term in excluded
    )

def get_matching_categories(
    job: Job,
    config: dict,
) -> list[str]:

    title = job.title.lower()
    normalized_title = re.sub(r"[\W_]+", " ", title).strip()
    matches = []

    categories = config.get("categories") or {}

    for category_name, category_config in categories.items():
        terms = category_config.get("title_terms") or []
        patterns = category_config.get("title_patterns") or []

        if any(str(term).lower() in title for term in terms) or any(
            re.search(pattern, normalized_title) for pattern in patterns
        ):
            matches.append(category_name)

    return matches


def _match_description_signals(
    description: str,
    category: dict,
) -> dict[str, int]:
    return {
        reason: int(signal["weight"])
        for reason, signal in (category.get("description_signals") or {}).items()
        if re.search(signal["pattern"], description)
    }


def score_job(job: Job, config: dict) -> ScoredJob | None:
    if not title_is_relevant(job, config):
        return None

    if not location_is_allowed(job, config):
        return None

    if config.get("require_remote", False) and not is_remote(job):
        return None

    title_categories = get_matching_categories(job, config)
    category_configs = config.get("categories") or {}
    description = re.sub(r"[\W_]+", " ", job.description.casefold()).strip()
    categories = []
    description_matches: dict[str, int] = {}

    for name, category in category_configs.items():
        match_rule = category.get("description_match")
        title_matched = name in title_categories
        if not title_matched and not match_rule:
            continue

        signals = _match_description_signals(description, category)
        if not title_matched and (
            len(signals) < int(match_rule["minimum_signals"])
            or not any(reason in signals for reason in match_rule["required_any"])
        ):
            continue

        categories.append(name)
        for reason, weight in signals.items():
            description_matches[reason] = max(weight, description_matches.get(reason, 0))

    if not categories:
        return None

    text = _haystack(job)
    score = 0
    reasons: list[str] = []

    for phrase, weight in (config.get("weights") or {}).items():
        phrase_l = str(phrase).lower()
        if phrase_l in text:
            points = int(weight)
            score += points
            clean = phrase_l.strip()
            if clean and clean not in reasons:
                reasons.append(clean)

    title_score_floor = max(
        (int(category_configs[name].get("title_score_floor", score)) for name in title_categories),
        default=score,
    )
    if title_score_floor > score:
        score = title_score_floor
        reasons.insert(0, "matching title")

    score += sum(description_matches.values())
    reasons = list(dict.fromkeys([*description_matches, *reasons]))

    if score < int(config.get("minimum_score", 0)):
        return None

    return ScoredJob(
        job=job,
        score=score,
        reasons=tuple(reasons[:6]),
        categories=tuple(categories),
    )
