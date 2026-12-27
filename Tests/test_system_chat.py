from Frontend.system_chat import FAQS, chat_answer, clear_answer_cache, clear_chat_history, find_faq, submit_chat_question
from Helpers import knowledge_base
from LLMs import llm_factory
from Prompts import load_prompt


def test_ten_clickable_questions_still_exist_and_are_searchable():
    assert len(FAQS) == 10
    assert find_faq("Can you explain the demand factor?")["question"] == "How does the demand multiplier work?"


def test_chat_retrieves_current_sources_for_faq_and_free_text(monkeypatch):
    calls = []
    answer_calls = []
    passages = [{"source": "Docs/DATA_SCHEMA.pdf", "text": "Scenario fields", "distance": 0.1}]

    def retrieve(question, limit=6):
        calls.append(question)
        return passages

    def answer(question, context, provider, conversation_history=None):
        assert "Docs/DATA_SCHEMA.pdf" in context
        answer_calls.append((question, provider, conversation_history))
        return "Answer [Docs/DATA_SCHEMA.pdf]"

    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", retrieve)
    monkeypatch.setattr(llm_factory, "answer_system_question", answer)
    history = chat_answer(FAQS[0]["question"], [], "ollama")
    history = chat_answer("Why does that happen?", history, "ollama")
    assert calls == [FAQS[0]["question"], "Prior questions: " + FAQS[0]["question"] + "\nCurrent question: Why does that happen?"]
    assert history[-1]["content"] == "Answer [Docs/DATA_SCHEMA.pdf]"
    assert answer_calls[-1][2][-2]["content"] == FAQS[0]["question"]


def test_chat_uses_sole_configured_provider_when_picker_is_blank(monkeypatch):
    from Frontend import settings

    calls = []
    monkeypatch.setattr(settings, "allowed_providers", lambda: ["none", "ollama"])
    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", lambda question, limit=6: [{
        "source": "Docs/ARCHITECTURE.pdf", "text": "Agent workflow", "distance": 0.1,
    }])
    monkeypatch.setattr(llm_factory, "answer_system_question",
                        lambda question, context, provider, conversation_history=None:
                        calls.append((provider, conversation_history)) or "Grounded answer")

    history = chat_answer("List the agents and their jobs.", [], None)
    assert calls[0][0] == "ollama"
    assert history[-1]["content"] == "Grounded answer"



def test_chat_caches_repeated_answers_and_clear_resets_memory_and_cache(monkeypatch):
    calls = []
    passages = [{"source": "Docs/ARCHITECTURE.pdf", "text": "Project architecture", "distance": 0.1}]
    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", lambda question, limit=6: passages)
    monkeypatch.setattr(llm_factory, "answer_system_question",
                        lambda question, context, provider, conversation_history=None:
                        calls.append(question) or "Cached answer")
    clear_answer_cache()
    first = chat_answer("What does the project do?", [], "ollama")
    second = chat_answer("What does the project do?", [], "ollama")
    assert first[-1]["content"] == second[-1]["content"] == "Cached answer"
    assert calls == ["What does the project do?"]
    cleared = clear_chat_history()
    assert len(cleared) == 1 and "Conversation cleared" in cleared[0]["content"]
    third = chat_answer("What does the project do?", [], "ollama")
    assert third[-1]["content"] == "Cached answer"
    assert calls == ["What does the project do?", "What does the project do?"]

def test_empty_input_is_ignored_and_submit_clears_composer():
    history = [{"role": "assistant", "content": "Welcome"}]
    assert chat_answer("   ", history, "none") == history
    message, updated = submit_chat_question("Where are results saved?", history, "none")
    assert message == ""
    assert updated[-1]["role"] == "assistant"
    assert "configured Ollama or OpenAI provider" in updated[-1]["content"]


def test_retrieved_context_citations_are_formatted():
    context = knowledge_base.format_knowledge([
        {"source": "Docs/_HowItWorks.pdf", "page": 3, "text": "The solver allocates passengers."}
    ])
    assert "SOURCE: Docs/_HowItWorks.pdf, page 3" in context
    assert "The solver allocates passengers." in context


def test_every_docs_pdf_is_indexed_for_rag_and_has_extractable_text():
    docs = knowledge_base.ROOT / "Docs"
    pdfs = {path for path in docs.rglob("*.pdf") if path.is_file()}
    sources = set(knowledge_base._source_files())
    assert pdfs
    assert pdfs <= sources
    assert not list(docs.rglob("*.md"))
    _, _, metadata = knowledge_base._load_documents()
    indexed_sources = {item["source"] for item in metadata}
    for pdf in pdfs:
        assert pdf.relative_to(knowledge_base.ROOT).as_posix() in indexed_sources
        assert any(text.strip() for text, _page in knowledge_base._extract_text(pdf))


def test_supported_files_are_chunked_and_prompt_requires_kb_only_answers():
    chunks = knowledge_base._chunks("A" * 2500, size=1000, overlap=100)
    assert len(chunks) > 1
    assert max(map(len, chunks)) <= 1000
    prompt = load_prompt("system_chat")
    assert "only source of factual claims" in prompt
    assert "Answer the user's actual question directly" in prompt
    assert "identify each item's input, output, and responsibility separately" in prompt
    assert "Network builds the active graph" in prompt
    assert "Do not list Report/failure helpers as agents" in prompt
    assert "Every row in a table must include a citation in a Source column" in prompt
    assert "I don’t know based on the project knowledge base." in prompt


def test_markdown_and_json_sources_are_read(tmp_path):
    markdown = tmp_path / "note.md"
    markdown.write_text("A grounded project note.", encoding="utf-8")
    json_file = tmp_path / "data.json"
    json_file.write_text('{"answer": 42}', encoding="utf-8")
    assert knowledge_base._extract_text(markdown)[0][0] == "A grounded project note."
    assert '"answer": 42' in knowledge_base._extract_text(json_file)[0][0]


def test_source_fingerprint_changes_when_a_knowledge_file_changes(tmp_path, monkeypatch):
    docs = tmp_path / "Docs"
    docs.mkdir()
    source = docs / "note.md"
    source.write_text("First version.", encoding="utf-8")
    monkeypatch.setattr(knowledge_base, "ROOT", tmp_path)
    monkeypatch.setattr(knowledge_base, "SOURCE_DIRS", (docs,))
    first_fingerprint, first_documents, _ = knowledge_base._load_documents()
    source.write_text("Updated version.", encoding="utf-8")
    next_fingerprint, next_documents, _ = knowledge_base._load_documents()
    assert first_fingerprint != next_fingerprint
    assert first_documents != next_documents
