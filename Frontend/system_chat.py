"""Knowledge-base grounded project chat."""
from collections import OrderedDict
import hashlib
import json
import re
import threading
import time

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


def _cached_answer(key):
    now = time.monotonic()
    with _ANSWER_CACHE_LOCK:
        entry = _ANSWER_CACHE.get(key)
        if entry is None:
            return None
        expires_at, answer = entry
        if expires_at <= now:
            del _ANSWER_CACHE[key]
            return None
        _ANSWER_CACHE.move_to_end(key)
        return answer


def _store_cached_answer(key, answer):
    with _ANSWER_CACHE_LOCK:
        _ANSWER_CACHE[key] = (time.monotonic() + _ANSWER_CACHE_TTL_SECONDS, answer)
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
            is_follow_up = bool(previous_questions and re.search(
                r"^\s*(it|that|this|those|they|them|these|why|how|what about)\b", question.lower()
            ))
            retrieval_query = question
            if is_follow_up:
                retrieval_query = "Prior questions: " + " | ".join(previous_questions) + "\nCurrent question: " + question
            passages = retrieve_knowledge(retrieval_query, limit=8)
            knowledge = format_knowledge(passages)
            history_context = messages[-6:] if is_follow_up else []
            cache_key = _answer_cache_key(question, provider, knowledge, history_context)
            answer = _cached_answer(cache_key)
            if answer is not None:
                messages.extend([
                    {"role": "user", "content": question},
                    {"role": "assistant", "content": answer},
                ])
                return messages
            answer = answer_system_question(
                question, knowledge, provider,
                conversation_history=history_context,
            )
            _store_cached_answer(cache_key, answer)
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
