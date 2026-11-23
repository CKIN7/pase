import pytest

from app.core.prompts.loader import PromptNotFound, load_prompt, prompt_hash


def test_answer_prompt_loads_and_is_stable() -> None:
    text = load_prompt("answer", "v1-phase0.md")

    assert "restaurante" in text
    assert prompt_hash(text) == prompt_hash(text)
    assert len(prompt_hash(text)) == 12


def test_hash_changes_when_prompt_changes() -> None:
    assert prompt_hash("a") != prompt_hash("b")


def test_missing_prompt_raises() -> None:
    with pytest.raises(PromptNotFound):
        load_prompt("answer", "v99-no-existe.md")


def test_prompt_forbids_inventing_data() -> None:
    text = load_prompt("answer", "v1-phase0.md").lower()

    assert "no inventes" in text
