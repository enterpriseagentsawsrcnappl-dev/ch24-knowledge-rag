from app.agent import NO_SOURCE_ANSWER, select_sentences
from tests.unit.helpers import EMPLOYEE, OWNER, principal


def test_ac_every_answer_returns_source_references(seeded, agent):
    result = agent.answer(principal(*EMPLOYEE), seeded["collection_id"], "How many days of annual leave can carry over?")
    assert result.grounded is True
    assert result.sources and all(s["citation"] and s["chunk_id"] for s in result.sources)
    assert "(source: hr/leave-policy.md" in result.answer
    assert "carry over" in result.answer.lower()


def test_agent_denies_when_no_cleared_source_matches(seeded, agent):
    result = agent.answer(principal(*EMPLOYEE), seeded["collection_id"], "What is the salary band for grade 5?")
    assert result.grounded is False
    assert result.answer == NO_SOURCE_ANSWER
    assert result.sources == []
    assert "deny:no_cleared_source" in result.trace


def test_agent_denies_restricted_content_even_to_knowledge_owner(seeded, agent):
    # knowledge_owner is cleared to confidential only; the restricted payroll document stays invisible.
    result = agent.answer(principal(*OWNER), seeded["collection_id"], "What is the salary band for grade 5?")
    assert result.grounded is False and result.sources == []


def test_agent_answer_is_masked_before_it_is_returned(seeded, agent):
    result = agent.answer(principal(*EMPLOYEE), seeded["collection_id"],
                          "Where do I send questions about expense claims?")
    assert result.grounded is True
    assert "finance-help@example.com" not in result.answer
    assert "f***@example.com" in result.answer


def test_agent_trace_records_steps_without_personal_data(seeded, agent):
    result = agent.answer(principal(*EMPLOYEE), seeded["collection_id"], "VPN client install for jane@example.com")
    assert result.trace[0].startswith("retrieved:")
    assert all("jane@example.com" not in step for step in result.trace)


def test_select_sentences_takes_the_top_overlap_in_document_order():
    content = "Annual leave is 25 days. Leave requests need approval from a manager in the portal today."
    assert select_sentences("annual leave days", content) == (["Annual leave is 25 days."], 3)
    assert select_sentences("anything", "") == ([], 0)


def test_select_sentences_keeps_tied_sentences_up_to_two():
    content = "Up to 5 days carry over. Unused days carry over into next year. Other text."
    sentences, overlap = select_sentences("carry over days", content)
    assert sentences == ["Up to 5 days carry over.", "Unused days carry over into next year."]
    assert overlap == 3


def test_select_sentences_is_not_cut_at_a_wrapped_line():
    content = "Employees receive 25 days of annual leave.\nUp to 5 unused days carry over into the\nnext year."
    sentences, _ = select_sentences("carry over unused days", content)
    assert sentences == ["Up to 5 unused days carry over into the next year."]
