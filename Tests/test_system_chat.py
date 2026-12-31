from Frontend.system_chat import (
    FAQS, begin_chat_question, chat_answer, clear_answer_cache,
    clear_chat_history, find_faq, finish_chat_display, finish_chat_question, stream_chat_answer,
    stream_finish_chat_question,
    submit_chat_question,
)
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
    similar = chat_answer("What does this project do?", [], "ollama")
    assert first[-1]["content"] == second[-1]["content"] == similar[-1]["content"] == "Cached answer"
    assert calls == ["What does the project do?"]
    cleared = clear_chat_history()
    assert len(cleared) == 1 and "Conversation cleared" in cleared[0]["content"]
    third = chat_answer("What does the project do?", [], "ollama")
    assert third[-1]["content"] == "Cached answer"
    assert calls == ["What does the project do?", "What does the project do?"]


def test_streamed_chat_emits_partial_answer_and_uses_similar_question_cache(monkeypatch):
    calls = []
    passages = [{"source": "Docs/ARCHITECTURE.pdf", "text": "The project routes passengers.", "distance": 0.1}]
    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", lambda question, limit=6: passages)

    def stream(question, knowledge, provider, conversation_history=None):
        calls.append(question)
        yield "It routes "
        yield "passengers."

    monkeypatch.setattr(llm_factory, "stream_system_question_answer", stream)
    clear_answer_cache()
    first = list(stream_chat_answer("What does the project do?", [], "ollama"))
    repeated = list(stream_chat_answer("What does this project do?", [], "ollama"))
    assert len(first) >= 2
    assert first[0][-1]["content"] == "It routes "
    assert first[-1][-1]["content"] == "It routes passengers."
    assert repeated[-1][-1]["content"] == "It routes passengers."
    assert calls == ["What does the project do?"]


def test_ordinal_follow_up_resolves_against_previous_agent_list(monkeypatch):
    retrievals = []
    model_calls = []
    history = [
        {"role": "user", "content": "List the agents."},
        {"role": "assistant", "content": (
            "1. Supervisor\n2. Network\n3. Demand\n4. Risk\n5. Cost\n"
            "6. Routing\n7. Optimization\n8. Validation\n9. Disruption"
        )},
    ]
    monkeypatch.setattr(
        knowledge_base, "retrieve_knowledge",
        lambda question, limit=6: retrievals.append(question) or [{
            "source": "Docs/AGENT_DESIGN.pdf", "text": "Cost agent estimates per-flight cost.", "distance": 0.1,
        }],
    )

    def stream(question, knowledge, provider, conversation_history=None):
        model_calls.append((question, knowledge, conversation_history))
        yield "The fifth agent is Cost."

    monkeypatch.setattr(llm_factory, "stream_system_question_answer", stream)
    clear_answer_cache()
    result = list(stream_chat_answer("Explain fifth one.", history, "ollama"))[-1]
    assert retrievals[0].startswith("Cost agent input output job responsibility")
    assert "Explain the Cost agent" in model_calls[0][0]
    assert "Cost agent estimates per-flight cost." in model_calls[0][1]
    assert model_calls[0][2] == history
    assert result[-1]["content"] == "The fifth agent is Cost."


def test_ordinal_resolution_uses_table_row_order_not_title_mentions():
    from Frontend.system_chat import _resolve_agent_ordinal

    history = [{"role": "assistant", "content": """Here are the agents in Agentic Routing:
| Agent | Job |
| --- | --- |
| Supervisor | Starts the graph |
| Demand | Prepares OD counts |
| Risk | Estimates delays |
| Cost | Estimates costs |
| Routing | Finds paths |
| Optimization | Allocates passengers |
| Validation | Checks results |
| Disruption | Recovery |
"""}]
    assert _resolve_agent_ordinal("Explain fifth one", history) == "Routing"


def test_ordinal_resolution_finds_agent_name_in_any_table_column():
    from Frontend.system_chat import _resolve_agent_ordinal

    history = [{"role": "assistant", "content": """| Job | Agent | Inputs |
| --- | --- | --- |
| Lead | Supervisor | Scenario |
| Train | Trainer | Data |
| Build | Network | Flights |
| Count | Demand | OD table |
| Delay | Risk | Flight rows |
| Price | Cost | Flight rows |
"""}]
    assert _resolve_agent_ordinal("Explain fifth one", history) == "Risk"


def test_last_agent_follow_up_resolves_from_previous_table_and_retrieves_agent_docs(monkeypatch):
    from Frontend.system_chat import _resolve_agent_ordinal

    history = [{"role": "assistant", "content": """| Agent | Job | Inputs | Output |
| --- | --- | --- | --- |
| Supervisor | Starts graph | Scenario | Plan |
| Network | Builds graph | Flights | Network |
| Demand | Prepares OD | Tables | Demand |
| Risk | Estimates delay | Flights | Risk |
| Cost | Estimates cost | Flights | Cost |
| Routing | Finds paths | Graph | Paths |
| Optimization | Allocates | Paths | Allocation |
| Validation | Checks result | Allocation | Status |
| Disruption | Recovery after infeasible | Status | Retry |
"""}]
    assert _resolve_agent_ordinal("Explain the last one", history) == "Disruption"
    assert _resolve_agent_ordinal("What happened last week?", history) is None

    retrievals = []
    model_inputs = []
    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", lambda question, limit=6:
                        retrievals.append(question) or [
                            {"source": "Data/Synthetic/historical_delays.csv",
                             "text": "Unrelated delay rows for a flight."},
                            {"source": "Docs/ARCHITECTURE.pdf", "text": "The Network agent builds the graph."},
                            {"source": "Docs/AGENT_DESIGN.pdf",
                             "text": "Disruption authorizes one partial-service retry only after strict service is infeasible and partial service was enabled.",
                             "page": 1},
                        ])

    def stream(question, knowledge, provider, conversation_history=None):
        model_inputs.append((question, knowledge))
        yield "Disruption authorizes one partial-service retry after strict infeasibility when enabled."

    monkeypatch.setattr(llm_factory, "stream_system_question_answer", stream)
    clear_answer_cache()
    result = list(stream_chat_answer("Explain the last one", history, "ollama"))[-1]
    assert retrievals[0].startswith("Disruption agent input output job responsibility")
    assert "Answer only about Disruption" in model_inputs[0][0]
    assert "historical_delays.csv" not in model_inputs[0][1]
    assert "Network agent" not in model_inputs[0][1]
    assert "partial-service retry" in model_inputs[0][1]
    assert result[-1]["content"].startswith("Disruption authorizes")


def test_thinking_clears_with_first_visible_reply_even_after_blank_chunks(monkeypatch):
    clear_answer_cache()
    monkeypatch.setattr(knowledge_base, "retrieve_knowledge", lambda *args, **kwargs: [
        {"source": "Docs/_HowItWorks.pdf", "text": "Shared capacity limits allocations."}
    ])
    monkeypatch.setattr(llm_factory, "stream_system_question_answer",
                        lambda *args, **kwargs: iter(("   ", "\n", "Shared", " capacity.")))
    status, _, pending, _, _ = begin_chat_question("What limits allocations?", [])
    assert status["value"] == "Thinking..."
    updates = list(stream_finish_chat_question(pending, "ollama"))
    assert updates[0][0][-1]["content"].strip() == "Shared"
    assert updates[0][3]["value"] == ""
    assert updates[-1][0][-1]["content"].strip() == "Shared capacity."
    assert updates[-1][2] == updates[-1][0]
    assert all("value" not in update[3] for update in updates[1:])
    cached = list(stream_finish_chat_question(pending, "ollama"))
    assert len(cached) == 1
    assert cached[0][0] == updates[-1][0]
    assert cached[0][3]["value"] == ""
    composer, send_button = finish_chat_display()
    assert composer["value"] == ""
    assert composer["interactive"] is True
    assert send_button["interactive"] is True

def test_empty_input_is_ignored_and_submit_clears_composer():
    history = [{"role": "assistant", "content": "Welcome"}]
    assert chat_answer("   ", history, "none") == history
    message, updated = submit_chat_question("Where are results saved?", history, "none")
    assert message == ""
    assert updated[-1]["role"] == "assistant"
    assert "configured Ollama or OpenAI provider" in updated[-1]["content"]


def test_chat_shows_thinking_immediately_then_replaces_it_with_answer(monkeypatch):
    prior = [{"role": "assistant", "content": "Welcome"}]
    composer, visible, pending, memory, send_button = begin_chat_question(
        "Where are results saved?", prior
    )
    assert composer["value"] == "Thinking..." and composer["interactive"] is False
    assert visible[-1] == {"role": "user", "content": "Where are results saved?"}
    assert all(item.get("content") != "Thinking..." for item in visible)
    assert pending == {"question": "Where are results saved?", "history": prior}
    assert memory == visible
    assert send_button["interactive"] is False

    monkeypatch.setattr(
        "Frontend.system_chat.chat_answer",
        lambda question, history, provider: history + [
            {"role": "user", "content": question},
            {"role": "assistant", "content": "Answer."},
        ],
    )
    answered, cleared_pending, composer_update, send_update = finish_chat_question(
        pending, "none"
    )
    assert answered[-1]["content"] == "Answer."
    assert cleared_pending is None
    assert composer_update["value"] == ""
    assert composer_update["interactive"] is True
    assert send_update["interactive"] is True


def test_session_memory_preserves_prior_answer_for_follow_up():
    from Frontend.system_chat import clear_chat_session

    visible, memory = clear_chat_session()
    _composer, visible, _pending, memory, _send = begin_chat_question("List the agents.", memory)
    assert visible == memory
    answer = visible + [{"role": "assistant", "content": "1. Supervisor\n2. Trainer\n3. Network\n4. Demand\n5. Risk"}]
    memory = answer
    _composer, _visible, pending, memory, _send = begin_chat_question("Explain fifth one.", memory)
    assert pending["history"] == answer
    assert memory[-1] == {"role": "user", "content": "Explain fifth one."}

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


def test_matching_persisted_chroma_store_skips_document_extraction(tmp_path, monkeypatch):
    docs = tmp_path / "Docs"
    store = docs / "chroma_vector_store"
    docs.mkdir()
    (docs / "guide.txt").write_text("Stable project knowledge.", encoding="utf-8")
    monkeypatch.setattr(knowledge_base, "ROOT", tmp_path)
    monkeypatch.setattr(knowledge_base, "SOURCE_DIRS", (docs,))
    monkeypatch.setattr(knowledge_base, "CHROMA_DIR", store)
    monkeypatch.setattr(knowledge_base, "MANIFEST_PATH", store / "source_manifest.json")
    fingerprint = knowledge_base._source_fingerprint()
    knowledge_base._write_manifest(fingerprint, 1)

    class Collection:
        def count(self):
            return 1

        def query(self, **kwargs):
            assert kwargs["n_results"] == 1
            return {"documents": [["Cached passage"]],
                    "metadatas": [[{"source": "Docs/guide.txt"}]],
                    "distances": [[0.1]]}

    collection = Collection()
    monkeypatch.setattr(knowledge_base, "_client_collection", lambda: (object(), collection))
    monkeypatch.setattr(knowledge_base, "_load_documents",
                        lambda *_args: (_ for _ in ()).throw(AssertionError("unexpected re-index")))

    passages = knowledge_base.retrieve_knowledge("question", limit=8)

    assert passages == [{"text": "Cached passage", "source": "Docs/guide.txt", "distance": 0.1}]
