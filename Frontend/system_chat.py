"""Knowledge-base grounded project chat."""
from collections import OrderedDict
from difflib import SequenceMatcher
import hashlib
import json
import re
import threading
import time
import gradio as gr

_ANSWER_CACHE = OrderedDict()
_ANSWER_CACHE_LOCK = threading.RLock()
_ANSWER_CACHE_TTL_SECONDS = 300
_ANSWER_CACHE_MAX_ENTRIES = 128

FAQS = [
    {"question": "What does this pilot do?", "keywords": ["pilot", "purpose", "routing system"]},
    {"question": "What data does the system use?", "keywords": ["data", "synthetic", "inputs", "tables"]},
    {"question": "What does each agent do?", "keywords": ["agents", "agent roles", "workflow"]},
    {"question": "How are passenger allocations optimized?", "keywords": ["optimization", "solver", "allocation", "cp-sat"]},
    {"question": "How does the demand multiplier work?", "keywords": ["demand multiplier", "demand factor", "passenger count"]},
    {"question": "What do the predictive models do?", "keywords": ["predictive", "prediction", "risk model", "cost model"]},
    {"question": "How do I convert scenario text to JSON?", "keywords": ["scenario text", "scenario json", "convert text", "json"]},
    {"question": "How does partial-service recovery work?", "keywords": ["partial service", "recovery", "unserved", "disruption"]},
    {"question": "Where are my results saved?", "keywords": ["saved", "outputs", "results", "scenario snapshot"]},
    {"question": "What is saved in each run folder?", "keywords": ["run folder", "outputs runs", "plot folders", "run files"]},
]

_ORDERED_AGENT_NAMES = (
    "Supervisor", "Trainer", "Network", "Demand", "Risk", "Cost",
    "Routing", "Optimization", "Validation", "Disruption",
)
_ORDINALS = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3,
    "fourth": 4, "4th": 4, "fifth": 5, "5th": 5, "sixth": 6, "6th": 6,
    "seventh": 7, "7th": 7, "eighth": 8, "8th": 8, "ninth": 9, "9th": 9,
    "tenth": 10, "10th": 10,
}


def _normalize(text):
    return " ".join(re.findall(r"[a-z0-9/]+", str(text).lower()))


def find_faq(question):
    """Find an exact or phrase-keyword FAQ match; return None for other questions."""
    query = _normalize(question)
    for item in FAQS:
        if query == _normalize(item["question"]):
            return item
    matches = [item for item in FAQS
               if any(_normalize(keyword) in query for keyword in item["keywords"])]
    return max(matches, key=lambda item: sum(_normalize(keyword) in query for keyword in item["keywords"]),
               default=None)


def _resolve_agent_ordinal(question, history):
    """Resolve ordinal and first/last references from the latest assistant agent list."""
    match = re.search(
        r"\b(?:(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|sixth|6th|"
        r"seventh|7th|eighth|8th|ninth|9th|tenth|10th)(?:\s+(?:one|agent|item|role|node))?"
        r"|(last|final)\s+(?:one|agent|item|role|node))\b",
        str(question or ""), re.IGNORECASE,
    )
    if not match:
        return None
    ordinal = (match.group(1) or match.group(2)).lower()
    preceding_agent_lists = [
        str(item.get("content", ""))
        for item in (history or [])
        if isinstance(item, dict) and item.get("role") == "assistant"
    ]
    known = {name.casefold(): name for name in _ORDERED_AGENT_NAMES}
    for answer in reversed(preceding_agent_lists):
        found = []
        for line_number, line in enumerate(answer.splitlines()):
            if "|" in line and line.lstrip().startswith("|"):
                cells = [cell.strip().strip("*").strip("`").casefold()
                         for cell in line.strip().strip("|").split("|")]
                labels = [known[cell] for cell in cells if cell in known]
                if labels:
                    found.append((line_number, labels[0]))
                continue
            list_match = re.match(
                r"^\s*(?:\d+[.)]|[-*•])\s+(?:\*\*)?([A-Za-z]+)(?:\*\*)?\b", line
            )
            if list_match and list_match.group(1).casefold() in known:
                found.append((line_number, known[list_match.group(1).casefold()]))
        ordered = [name for _, name in found]
        index = -1 if ordinal in {"last", "final"} else _ORDINALS[ordinal] - 1
        if len(ordered) > index:
            name = ordered[index]
            return name
    return None


def _agent_reference_passages(passages, agent_name):
    """Keep documentation passages about the resolved agent, never coincidental data rows."""
    if not agent_name:
        return passages
    pattern = re.compile(rf"\b{re.escape(agent_name)}\b", re.IGNORECASE)
    return [
        passage for passage in passages
        if str(passage.get("source", "")).startswith("Docs/")
        and pattern.search(str(passage.get("text", "")))
    ]


def _answer_cache_key(question, provider, knowledge, history):
    payload = json.dumps({
        "question": question,
        "provider": provider,
        "knowledge": knowledge,
        "history": [
            {"role": item.get("role"), "content": str(item.get("content", ""))}
            for item in (history or [])[-6:]
            if isinstance(item, dict)
        ],
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _answer_cache_context(provider, knowledge, history):
    payload = json.dumps({
        "provider": provider,
        "knowledge": knowledge,
        "history": [
            {"role": item.get("role"), "content": str(item.get("content", ""))}
            for item in (history or [])[-6:]
            if isinstance(item, dict)
        ],
    }, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _cached_answer(key):
    now = time.monotonic()
    with _ANSWER_CACHE_LOCK:
        entry = _ANSWER_CACHE.get(key)
        if entry is None:
            return None
        expires_at, answer, _normalized_question, _context = entry
        if expires_at <= now:
            del _ANSWER_CACHE[key]
            return None
        _ANSWER_CACHE.move_to_end(key)
        return answer


def _cached_similar_answer(question, context):
    normalized = _normalize(question)
    tokens = set(normalized.split())
    now = time.monotonic()
    with _ANSWER_CACHE_LOCK:
        for key, entry in list(reversed(_ANSWER_CACHE.items())):
            expires_at, answer, cached_question, cached_context = entry
            if expires_at <= now:
                del _ANSWER_CACHE[key]
                continue
            if cached_context != context:
                continue
            cached_tokens = set(cached_question.split())
            union = tokens | cached_tokens
            overlap = len(tokens & cached_tokens) / len(union) if union else 1.0
            negation_matches = ("not" in tokens or "never" in tokens or "no" in tokens) == (
                "not" in cached_tokens or "never" in cached_tokens or "no" in cached_tokens
            )
            if (negation_matches and overlap >= 0.65
                    and SequenceMatcher(None, normalized, cached_question).ratio() >= 0.88):
                _ANSWER_CACHE.move_to_end(key)
                return answer
    return None


def _store_cached_answer(key, answer, question, context):
    with _ANSWER_CACHE_LOCK:
        _ANSWER_CACHE[key] = (
            time.monotonic() + _ANSWER_CACHE_TTL_SECONDS,
            answer,
            _normalize(question),
            context,
        )
        _ANSWER_CACHE.move_to_end(key)
        while len(_ANSWER_CACHE) > _ANSWER_CACHE_MAX_ENTRIES:
            _ANSWER_CACHE.popitem(last=False)


def clear_answer_cache():
    """Clear the process-local response cache."""
    with _ANSWER_CACHE_LOCK:
        _ANSWER_CACHE.clear()


def clear_chat_history():
    """Clear short-term conversation memory in the current Chat session."""
    clear_answer_cache()
    return [{"role": "assistant", "content": "Conversation cleared. Ask a question about the project."}]


def clear_chat_session():
    """Reset both the visible transcript and the dedicated session memory."""
    history = clear_chat_history()
    return history, history


def chat_answer(question, history, provider):
    """Retrieve current Data/Docs passages and answer only from those sources."""
    from LLMs.llm_factory import answer_system_question
    from Helpers.knowledge_base import format_knowledge, retrieve_knowledge
    from Frontend.settings import allowed_providers

    messages = list(history or [])
    question = str(question or "").strip()
    if not question:
        return messages
    configured = [item for item in allowed_providers() if item != "none"]
    if not provider and len(configured) == 1:
        provider = configured[0]
    if provider in ("ollama", "openai"):
        try:
            previous_questions = [
                str(item.get("content", "")).strip()
                for item in messages[-6:]
                if item.get("role") == "user" and str(item.get("content", "")).strip()
            ][-2:]
            ordinal_hint = _resolve_agent_ordinal(question, messages)
            is_follow_up = bool(previous_questions and re.search(
                r"^\s*(it|that|this|those|they|them|these|why|how|what about)\b", question.lower()
            )) or bool(ordinal_hint)
            retrieval_query = question
            if ordinal_hint:
                retrieval_query = (ordinal_hint + " agent input output job responsibility "
                                   "Agent design architecture\n" + question)
            elif is_follow_up:
                retrieval_query = "Prior questions: " + " | ".join(previous_questions) + "\nCurrent question: " + question
            passages = retrieve_knowledge(retrieval_query, limit=12 if ordinal_hint else 8)
            if ordinal_hint:
                passages = _agent_reference_passages(passages, ordinal_hint)
                if not passages:
                    return messages + [
                        {"role": "user", "content": question},
                        {"role": "assistant", "content": "I don’t know based on the project knowledge base."},
                    ]
            knowledge = format_knowledge(passages)
            history_context = messages[-6:] if is_follow_up else []
            cache_key = _answer_cache_key(question, provider, knowledge, history_context)
            cache_context = _answer_cache_context(provider, knowledge, history_context)
            answer = _cached_answer(cache_key) or _cached_similar_answer(question, cache_context)
            if answer is not None:
                messages.extend([
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": answer},
                ])
                return messages
            answer = answer_system_question(
                (f"Explain the {ordinal_hint} agent. The user's phrase refers to the selected agent in "
                 f"the previous assistant list. Answer only about {ordinal_hint}; use only the retrieved "
                 "project documentation and ignore unrelated records." if ordinal_hint else question),
                knowledge, provider,
                conversation_history=history_context,
            )
            _store_cached_answer(cache_key, answer, question, cache_context)
        except ValueError as exc:
            answer = f"I couldn't answer that just now: {exc}"
        except Exception as exc:
            answer = f"I couldn't search the project knowledge base just now: {exc}"
    else:
        answer = "I don’t know yet. Select a configured Ollama or OpenAI provider so I can answer from the project knowledge base."
    messages.extend([
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ])
    return messages


def submit_chat_question(question, history, provider):
    return "", chat_answer(question, history, provider)


def stream_chat_answer(question, history, provider):
    """Yield answer updates while preserving grounded retrieval and answer caching."""
    from Frontend.settings import allowed_providers
    from Helpers.knowledge_base import format_knowledge, retrieve_knowledge
    from LLMs.llm_factory import stream_system_question_answer

    messages = list(history or [])
    question = str(question or "").strip()
    if not question:
        yield messages
        return

    configured = [item for item in allowed_providers() if item != "none"]
    if not provider and len(configured) == 1:
        provider = configured[0]
    answer = ""
    if provider not in ("ollama", "openai"):
        answer = "I don’t know yet. Select a configured Ollama or OpenAI provider so I can answer from the project knowledge base."
    else:
        try:
            previous_questions = [
                str(item.get("content", "")).strip()
                for item in messages[-6:]
                if item.get("role") == "user" and str(item.get("content", "")).strip()
            ][-2:]
            ordinal_hint = _resolve_agent_ordinal(question, messages)
            is_follow_up = bool(previous_questions and re.search(
                r"^\s*(it|that|this|those|they|them|these|why|how|what about)\b", question.lower()
            )) or bool(ordinal_hint)
            retrieval_query = question
            if ordinal_hint:
                retrieval_query = (ordinal_hint + " agent input output job responsibility "
                                   "Agent design architecture\n" + question)
            elif is_follow_up:
                retrieval_query = "Prior questions: " + " | ".join(previous_questions) + "\nCurrent question: " + question
            passages = retrieve_knowledge(retrieval_query, limit=12 if ordinal_hint else 8)
            if ordinal_hint:
                passages = _agent_reference_passages(passages, ordinal_hint)
                if not passages:
                    answer = "I don’t know based on the project knowledge base."
                    yield messages + [
                        {"role": "user", "content": question},
                        {"role": "assistant", "content": answer},
                    ]
                    return
            knowledge = format_knowledge(passages)
            history_context = messages[-6:] if is_follow_up else []
            cache_key = _answer_cache_key(question, provider, knowledge, history_context)
            cache_context = _answer_cache_context(provider, knowledge, history_context)
            answer = _cached_answer(cache_key) or _cached_similar_answer(question, cache_context) or ""
            if not answer:
                last_sent_length = 0
                last_flush = 0.0
                for fragment in stream_system_question_answer(
                    (f"Explain the {ordinal_hint} agent. The user's phrase refers to the selected agent in "
                     f"the previous assistant list. Answer only about {ordinal_hint}; use only the retrieved "
                     "project documentation and ignore unrelated records." if ordinal_hint else question),
                    knowledge, provider, conversation_history=history_context
                ):
                    answer += fragment
                    if not last_sent_length and not answer.strip():
                        continue
                    now = time.monotonic()
                    if (last_sent_length == 0 or len(answer) - last_sent_length >= 48
                            or now - last_flush >= 0.15):
                        partial = messages + [
                            {"role": "user", "content": question},
                            {"role": "assistant", "content": answer},
                        ]
                        yield partial
                        last_sent_length = len(answer)
                        last_flush = now
                if not answer.strip():
                    raise ValueError("The LLM returned an empty answer.")
                _store_cached_answer(cache_key, answer, question, cache_context)
        except ValueError as exc:
            answer = f"I couldn't answer that just now: {exc}"
        except Exception as exc:
            answer = f"I couldn't search the project knowledge base just now: {exc}"

    yield messages + [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ]


def begin_chat_question(question, history):
    """Put an immediate thinking label in the composer while answering."""
    question = str(question or "").strip()
    messages = list(history or [])
    if not question:
        return (gr.update(value="", interactive=True), messages, None, messages,
                gr.update(interactive=True))
    pending = {"question": question, "history": messages}
    visible = messages + [{"role": "user", "content": question}]
    return (gr.update(value="Thinking...", interactive=False), visible, pending, visible,
            gr.update(interactive=False))


def finish_chat_question(pending, provider):
    """Append the grounded answer and restore the question composer."""
    if not pending:
        return gr_skip(), None, gr.update(value="", interactive=True), gr.update(interactive=True)
    answer_history = chat_answer(
        pending.get("question", ""), pending.get("history", []), provider
    )
    return answer_history, None, gr.update(value="", interactive=True), gr.update(interactive=True)


def stream_finish_chat_question(pending, provider):
    """Clear the status in the same update that displays the first reply text."""
    if not pending:
        yield gr.skip(), None, gr.skip(), gr.skip()
        return
    first_reply = True
    for answer_history in stream_chat_answer(
        pending.get("question", ""), pending.get("history", []), provider
    ):
        composer = gr.update(value="") if first_reply else gr.skip()
        yield answer_history, None, answer_history, composer
        first_reply = False


def finish_chat_display():
    """Re-enable submission after the stream ends, including on failure."""
    return gr.update(value="", interactive=True), gr.update(interactive=True)


def gr_skip():
    """Return Gradio's skip sentinel for an empty submitted question."""
    return gr.skip()
