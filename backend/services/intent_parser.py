import os
import time
import logging
import instructor
from openai import OpenAI
from backend.models.schemas import B2BUserIntent, IntentType
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

HF_TOKEN = os.getenv("HUGGINGFACE_API_KEY")
DEMO_MODE = os.getenv("DEMO_MODE", "False").lower() in ("true", "1", "yes")

# OPT-004: Cache resolved provider and reuse OpenAI client to avoid
# an HTTP round-trip to HuggingFace on every intent parse call.
_cached_provider = None
_cached_provider_time = 0
_cached_hf_client = None
_PROVIDER_TTL = 300  # 5 minutes

def _resolve_provider(model_name: str) -> str:
    """Resolves a live HuggingFace inference provider, caching the result for _PROVIDER_TTL seconds."""
    global _cached_provider, _cached_provider_time
    if _cached_provider and (time.time() - _cached_provider_time) < _PROVIDER_TTL:
        return _cached_provider

    import requests
    provider = "hf-inference"
    try:
        res = requests.get(f"https://huggingface.co/api/models/{model_name}?expand=inferenceProviderMapping", timeout=5)
        if res.status_code == 200:
            mapping = res.json().get("inferenceProviderMapping", {})
            for p, data in mapping.items():
                if data.get("status") == "live":
                    provider = p
                    break
    except Exception:
        pass

    _cached_provider = provider
    _cached_provider_time = time.time()
    logger.info(f"Resolved HuggingFace provider: {provider} (cached for {_PROVIDER_TTL}s)")
    return provider

def get_hf_client(model_name: str) -> OpenAI:
    """
    Returns a cached OpenAI client configured for Hugging Face Inference API with a strict timeout.
    Reuses the client instance and caches the provider resolution to avoid redundant HTTP calls.
    """
    global _cached_hf_client, _cached_provider, _cached_provider_time

    provider = _resolve_provider(model_name)

    # Rebuild client only if provider changed or client doesn't exist yet
    if _cached_hf_client is None or not hasattr(_cached_hf_client, '_cached_for_provider') or _cached_hf_client._cached_for_provider != provider:
        _cached_hf_client = OpenAI(
            base_url=f"https://router.huggingface.co/{provider}/v1",
            api_key=HF_TOKEN,
            timeout=15
        )
        _cached_hf_client._cached_for_provider = provider
        logger.info(f"Created new HuggingFace OpenAI client for provider: {provider}")

    return _cached_hf_client

def truncate_text(text: str, max_words: int = 1000) -> str:
    """
    Truncates text to the first `max_words` to avoid context window overflow.
    """
    words = text.split()
    if len(words) > max_words:
        return " ".join(words[:max_words])
    return text

def parse_client_intent(raw_text: str, invoice_context: str = "") -> B2BUserIntent:
    """
    Parses the client's unstructured text into a structured B2BUserIntent object 
    using Hugging Face + Instructor.
    """
    if DEMO_MODE:
        raw_lower = raw_text.lower()
        if "lost" in raw_lower or "missing" in raw_lower:
            return B2BUserIntent(intent_type=IntentType.MISSING_PO, is_angry=False, extracted_amount=None, promise_date=None)
        elif "dispute" in raw_lower or "wrong" in raw_lower:
            return B2BUserIntent(intent_type=IntentType.DISPUTE, is_angry=True, extracted_amount=None, promise_date=None)
        elif "pay" in raw_lower or "friday" in raw_lower:
            return B2BUserIntent(intent_type=IntentType.PROMISE_TO_PAY, is_angry=False, extracted_amount=45000.0, promise_date="next friday")
        elif "send" in raw_lower or "@" in raw_lower or "forward" in raw_lower or "contact" in raw_lower:
            import re
            email_match = re.search(r'[\w\.-]+@[\w\.-]+', raw_text)
            email = email_match.group(0) if email_match else "accounts@acmecorp.com"
            return B2BUserIntent(intent_type=IntentType.PAYMENT_CONTACT_UPDATE, is_angry=False, contact_email=email)
        else:
            return B2BUserIntent(intent_type=IntentType.UNKNOWN, is_angry=False, extracted_amount=None, promise_date=None)

    truncated_text = truncate_text(raw_text)
    model_name = "meta-llama/Llama-3.2-3B-Instruct"
    logger.info(f"Using model: {model_name} for LLM call")
    
    hf_client = get_hf_client(model_name)
    client = instructor.from_openai(hf_client, mode=instructor.Mode.JSON)

    valid_intents = ", ".join([e.value for e in IntentType])
    system_prompt = (
        "You are an AI assistant for a B2B Accounts Receivable department. "
        "Your task is to parse the client's email or message and extract the core intent, "
        "any mentioned payment amounts, and promise dates. "
        f"The intent_type MUST be one of: {valid_intents}. "
        f"Context regarding this invoice: {invoice_context}"
    )
    
    try:
        intent_data = client.chat.completions.create(
            model=model_name,
            response_model=B2BUserIntent,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": truncated_text}
            ],
            max_retries=2
        )
        return intent_data
    except Exception as e:
        # Fallback for API failures or unrecoverable validation errors.
        # Ensure we return a safe default to trigger the Zero Trust Hard Lock logic.
        logger.error(f"Error parsing intent via LLM: {e}")
        
        # OPT-003: Alert DevOps via non-blocking background job
        try:
            from backend.core.config import settings
            if settings.SLACK_WEBHOOK_URL:
                from backend.core.queue import task_queue
                task_queue.enqueue(
                    'backend.state_machine.callbacks._send_slack_alert_sync',
                    f"⚠️ *LLM DEGRADATION ALERT* ⚠️\n"
                    f"Intent parsing failed: `{e}`\n"
                    f"Defaulting to UNKNOWN (Zero Trust Hard Lock).",
                    job_timeout=30
                )
        except Exception:
            pass  # Alerting failure should never block the fallback
        
        return B2BUserIntent(
            intent_type=IntentType.UNKNOWN,
            is_angry=False,
            extracted_amount=None,
            promise_date=None
        )
