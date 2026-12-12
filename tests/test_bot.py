"""Unit tests for California region mapping, topic classification, compensation parsing, and DB queries."""

from pathlib import Path

from fastapi.testclient import TestClient

from bot.app import app
from bot.classifier import classify_topics
from bot.db import get_summary, init_db, query_jobs, upsert_source_jobs
from bot.models import JobPosting, extract_compensation_from_description, parse_compensation
from bot.regions import REGIONS, classify_california_region, is_california_location


def test_california_regions_mapping():
    assert classify_california_region("San Francisco, CA") == "Bay Area"
    assert classify_california_region("San Jose, California") == "Bay Area"
    assert classify_california_region("Sacramento, CA") == "Sacramento"
    assert classify_california_region("Roseville, CA") == "Sacramento"
    assert classify_california_region("Los Angeles, CA") == "Los Angeles"
    assert classify_california_region("Santa Ana, CA") == "Los Angeles"
    assert classify_california_region("San Diego, CA") == "San Diego"
    assert classify_california_region("Carlsbad, CA") == "San Diego"
    assert classify_california_region("Riverside, CA") == "Inland Empire"
    assert classify_california_region("Ontario, CA") == "Inland Empire"
    assert classify_california_region("Redding, CA") == "Northern California"
    assert classify_california_region("Chico, CA") == "Northern California"
    assert classify_california_region("Eureka, CA") == "Northern California"


def test_non_california_rejected():
    assert not is_california_location("Austin, TX")
    assert not is_california_location("New York, NY")
    assert not is_california_location("Seattle, WA")
    assert not is_california_location("Washington, DC")
    assert classify_california_region("Denver, CO") is None
    assert classify_california_region("Portland, OR") is None


def test_compensation_parsing():
    disp, lo, hi = parse_compensation("$90,492.00 - $121,308.00 Annually")
    assert disp == "$90,492 – $121,308 / yr"
    assert lo == 90492 and hi == 121308

    disp2, lo2, hi2 = parse_compensation("$240,000.00/yr - $250,000.00/yr")
    assert disp2 == "$240,000 – $250,000 / yr"
    assert lo2 == 240000 and hi2 == 250000

    disp3, lo3, hi3 = parse_compensation("$45.00 - $55.00 Hourly")
    assert disp3 == "$45.00 – $55.00 / hr"
    assert lo3 == 93600 and hi3 == 114400

    disp4, lo4, hi4 = extract_compensation_from_description(
        "In accordance with California law, the base salary range for this role is $165,000 - $210,000 per year."
    )
    assert disp4 == "$165,000 – $210,000 / yr"
    assert lo4 == 165000 and hi4 == 210000


def test_topic_classification_and_noise_rejection():
    topics, score = classify_topics("Director, Privacy & AI Governance (DPO)")
    assert "Privacy" in topics
    assert "AI Governance" in topics
    assert score >= 15

    topics2, score2 = classify_topics("Records Management Specialist", department="City Clerk")
    assert "Records Management" in topics2
    assert score2 >= 9

    topics3, score3 = classify_topics("Enterprise Data Governance & Data Risk Lead")
    assert "Data Governance" in topics3
    assert "Data Risk" in topics3
    assert score3 >= 15

    # Promoted noise on governmentjobs should be filtered out
    topics_bad, score_bad = classify_topics("Employee Relations Manager (CMM)", department="Human Resources")
    assert topics_bad == [] and score_bad == 0


def test_db_upsert_and_filters(tmp_path: Path):
    db = tmp_path / "test_jobs.db"
    init_db(db)

    sample = [
        JobPosting(
            source="governmentjobs",
            external_id="g1",
            title="Records Management Coordinator",
            organization="City of Sacramento",
            location_raw="Sacramento, CA",
            region="Sacramento",
            url="https://www.governmentjobs.com/jobs/g1",
            compensation_display="$88,000 – $110,000 / yr",
            salary_min_annual=88000,
            salary_max_annual=110000,
            topics=["Records Management"],
            relevance_score=10,
        ),
        JobPosting(
            source="linkedin",
            external_id="l1",
            title="AI Governance & Privacy Counsel",
            organization="Pacific Tech",
            location_raw="San Francisco, CA",
            region="Bay Area",
            url="https://www.linkedin.com/jobs/view/l1/",
            compensation_display="$210,000 – $260,000 / yr",
            salary_min_annual=210000,
            salary_max_annual=260000,
            topics=["AI Governance", "Privacy"],
            relevance_score=22,
        ),
    ]
    upsert_source_jobs("governmentjobs", [sample[0]], db_path=db)
    upsert_source_jobs("linkedin", [sample[1]], db_path=db)

    all_jobs = query_jobs(db_path=db)
    assert len(all_jobs) == 2

    sac = query_jobs(region="Sacramento", db_path=db)
    assert len(sac) == 1 and sac[0]["external_id"] == "g1"

    ai = query_jobs(topic="AI Governance", db_path=db)
    assert len(ai) == 1 and ai[0]["external_id"] == "l1"

    summary = get_summary(db_path=db)
    assert summary["total_jobs"] == 2
    assert set(REGIONS).issubset(summary["region_counts"].keys())
    assert summary["region_counts"]["Sacramento"] == 1
    assert summary["region_counts"]["Bay Area"] == 1


def test_api_endpoints(monkeypatch, tmp_path: Path):
    db = tmp_path / "api_test.db"
    monkeypatch.setenv("DB_PATH", str(db))
    init_db(db)

    client = TestClient(app)
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["schedule"]["cadence"] == "weekly"

    r_summary = client.get("/api/summary")
    assert r_summary.status_code == 200
    assert r_summary.json()["regions"] == REGIONS

    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "Records &amp; Information Governance Jobs" in r_index.text
