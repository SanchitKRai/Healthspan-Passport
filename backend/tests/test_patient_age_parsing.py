"""Regression: 'age' must not match inside 'PAGE 1' page markers (which produced age=1)."""
import pytest

from app.llm.client import _extract_local_patient_info


@pytest.mark.parametrize(
    "text, expected",
    [
        ("--- PAGE 1 ---\nPatient Name: A B\nAge / Gender: 47 Yrs / Male", 47.0),
        ("--- PAGE 1 ---\nAge: 34", 34.0),
        ("--- PAGE 1 ---\nPatient: Mr X  62 Years", 62.0),
        ("--- PAGE 1 ---\nNo demographics here", None),
        ("Age / Gender: 999 Yrs / Male", None),
    ],
)
def test_age_parsing_ignores_page_markers(text, expected):
    assert _extract_local_patient_info(text).age == expected
