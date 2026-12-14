"""Chat API routes: conversations, LangGraph execution, SSE streaming, and feedback."""

from datetime import datetime, timedelta, timezone
import json
import queue
import re
import threading
import time
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.agents.cache import CachedResponse, shared_response_cache
from app.agents.checkpointer import CopilotTurnSaver, SQLAlchemyCheckpointSaver
from app.agents.graph import build_copilot_graph
from app.agents.llm import (
    LLMProvider,
    LLMProviderError,
    MultiModelLLMProvider,
    get_multimodel_status,
)
from app.agents.public_web import PublicWebSearchClient
from app.agents.tavily_client import TavilySearchClient
from app.api.routes.approvals import compute_approval_hash, serialize_approval
from app.api.routes.knowledge import get_hybrid_retriever
from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.core.middleware import get_request_id
from app.core.redaction import redact_sensitive_secrets as _redact_sensitive_secrets
from app.database.session import get_db
from app.models.approval import ActionApproval
from app.models.conversation import ChatMessage, Conversation
from app.tools.diagnostics import run_readonly_diagnostic
from app.models.document import AccessScope, Document, DocumentStatus
from app.models.user import User, UserRole
from app.rag.ingestion import ingest_uploaded_document
from app.rag.retriever import HybridRetriever
from app.services.audit_service import record_audit_event
from app.schemas.auth import MessageResponse
from app.schemas.knowledge import DocumentOut, DocumentUploadResponse, IngestionJobOut
from app.schemas.chat import (
    ChatMessageOut,
    ChatMessageRequest,
    ChatStatusOut,
    ConversationCreateRequest,
    ConversationOut,
    ConversationUpdateRequest,
    FeedbackRequest,
)

router = APIRouter(prefix="/chat", tags=["chat"])

def get_llm_provider() -> LLMProvider:
    """Dependency provider for LLMProvider (overridable in tests)."""
    return MultiModelLLMProvider()


def get_tavily_client() -> TavilySearchClient:
    """Dependency provider for TavilySearchClient (overridable in tests)."""
    return TavilySearchClient()


def get_checkpointer(
    request: Request,
    db: Session = Depends(get_db),
) -> SQLAlchemyCheckpointSaver:
    """Return the app-lifespan durable checkpointer, or create one bound to the active DB."""
    saver = getattr(request.app.state, "checkpointer", None)
    bind = db.get_bind()
    if saver is not None and saver.engine is bind:
        return saver
    return SQLAlchemyCheckpointSaver(bind)


def _derive_thread_id(user: User, conv: Conversation) -> str:
    return f"{user.organization_id}:{user.id}:{conv.id}"


def _serialize_message(msg: ChatMessage, user: User, db: Session | None = None) -> ChatMessageOut:
    out = ChatMessageOut.model_validate(msg)
    # Keep internal agent trace hidden from employees; expose to support_agent and admin
    if user.role == UserRole.EMPLOYEE:
        out.workflow_trace = None
    if db is not None and msg.approval_id:
        row = db.query(ActionApproval).filter(ActionApproval.id == msg.approval_id).first()
        if row is not None:
            out.approval_request = serialize_approval(row).model_dump(mode="json")
    return out


def _get_owned_conversation(db: Session, conversation_id: str, user: User) -> Conversation:
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.organization_id == user.organization_id,
            Conversation.user_id == user.id,
        )
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv


_FOLLOW_UP = re.compile(
    r"\b(?:that (?:same |last |previous )?(?:error|issue|step|problem)|"
    r"the (?:same|previous|last) (?:error|issue|step|problem)|same (?:one|device)|"
    r"still (?:fails|doesn't work|isn't working)|try that|what (?:next|about (?:it|that))|"
    r"did i|have i|was i|i asked|i faced|i mentioned|earlier|before|previously|last time|"
    r"which error|what error|my error)\b|"
    r"^\s*(?:how long\b|and\b|what if (?:it|that)\b|how (?:do|can) i (?:fix|do) (?:it|that)\b)",
    re.I,
)
_SIMULATION_REQUEST = re.compile(
    r"\b(?:simulate (?:an? |the )?|run (?:an? |the )?simulated )(?:diagnostic|remediation)\b",
    re.I,
)


def _derive_chat_title(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= 56:
        return cleaned or "New IT Support Chat"
    return cleaned[:53].rsplit(" ", 1)[0].rstrip() + "..."


def _run_copilot_turn(
    *,
    db: Session,
    conv: Conversation,
    user: User,
    question: str,
    retriever: HybridRetriever,
    llm: LLMProvider,
    tavily: TavilySearchClient,
    checkpointer: SQLAlchemyCheckpointSaver,
    turn_id: UUID | None = None,
    progress_cb: Any = None,
) -> ChatMessage:
    safe_question, was_redacted = _redact_sensitive_secrets(question.strip())
    thread_id = _derive_thread_id(user, conv)
    config = {"configurable": {"thread_id": thread_id}}
    assistant_id = str(uuid5(NAMESPACE_URL, f"{thread_id}:{turn_id}:assistant")) if turn_id else str(uuid4())
    if turn_id and (saved := db.get(ChatMessage, assistant_id)) is not None:
        return saved

    def commit_reply(reply: ChatMessage, saver: CopilotTurnSaver | None = None) -> ChatMessage:
        # Reject concurrent changes to this conversation before committing a new turn.
        now = datetime.now(timezone.utc)
        changed = db.execute(
            update(Conversation)
            .where(Conversation.id == conv.id, Conversation.updated_at == conv.updated_at)
            .values(updated_at=now, title=title)
        )
        if changed.rowcount != 1:
            db.rollback()
            if turn_id and (saved := db.get(ChatMessage, assistant_id)) is not None:
                return saved
            raise HTTPException(status_code=409, detail="The conversation changed. Please retry.")
        db.add(reply)
        if saver is not None:
            saver.persist_completed_turn(config, db)
        db.commit()
        db.refresh(reply)
        return reply

    previous = checkpointer.get_tuple(config) if not was_redacted else None
    history: list[dict[str, str]] = []
    if not was_redacted and previous is None:
        recent = (
            db.query(ChatMessage.role, ChatMessage.content, ChatMessage.model_name)
            .filter(
                ChatMessage.conversation_id == conv.id,
                ChatMessage.organization_id == user.organization_id,
                ChatMessage.user_id == user.id,
            )
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(12)
            .all()
        )
        history = [
            {"role": role, "content": _redact_sensitive_secrets(content)[0][:400]}
            for role, content, model in reversed(recent)
            if model != "security-guard" and "[REDACTED" not in content
        ]
    previous_question = (
        "\n".join(item["content"] for item in history if item["role"] == "user")
        if _FOLLOW_UP.search(safe_question) else ""
    )
    wants_simulation = bool(_SIMULATION_REQUEST.search(safe_question))
    user_msg = ChatMessage(
        conversation_id=conv.id,
        organization_id=user.organization_id,
        user_id=user.id,
        role="user",
        content=safe_question,
    )
    db.add(user_msg)
    title = _derive_chat_title(safe_question) if conv.title == "New IT Support Chat" else conv.title

    if was_redacted:
        if progress_cb:
            progress_cb("complete", "Security guard redacted sensitive credential input")
        assistant_msg = ChatMessage(
            id=assistant_id,
            conversation_id=conv.id,
            organization_id=user.organization_id,
            user_id=user.id,
            role="assistant",
            content=(
                "For your security, I detected and redacted a **password, PIN, OTP, or API key** from your message. "
                "Please never share credentials or MFA codes in IT Support chat.\n\n"
                "Describe the issue (for example: *locked account*, *MFA reset*, or *VPN error code*) and I will guide you safely."
            ),
            source_used="direct_response",
            citations=[],
            verification_status=None,
            verification_reasons=["Security guard intercepted and redacted sensitive credentials before LLM execution."],
            issue_category="Identity & Access",
            suggested_priority="P3",
            needs_clarification=False,
            suggested_next_step="Ask your IT question without sharing passwords or MFA codes.",
            ticket_draft=None,
            workflow_trace=[
                {
                    "node": "secret_redaction_guard",
                    "duration_ms": 0.1,
                    "summary": "Detected and redacted sensitive credential before LLM or web search.",
                }
            ],
            model_name="security-guard",
            latency_ms=1,
        )
        return commit_reply(assistant_msg)

    t0 = time.perf_counter()
    has_private_docs = (
        db.query(Document.id)
        .filter(
            Document.organization_id == user.organization_id,
            Document.conversation_id == conv.id,
        )
        .first()
        is not None
    )
    kb_count = (
        db.query(Document.id)
        .filter(
            Document.organization_id == user.organization_id,
            Document.conversation_id.is_(None),
            Document.status == DocumentStatus.INDEXED,
        )
        .count()
    )
    kb_fingerprint = f"v{kb_count}"
    if (
        llm.is_configured
        and user.role == UserRole.EMPLOYEE
        and not has_private_docs
        and not previous_question
        and previous is None
        and not history
        and not wants_simulation
    ):
        cached = shared_response_cache.get(user.organization_id, safe_question, kb_fingerprint)
        if cached is not None:
            if progress_cb:
                progress_cb("cache_hit", "Served verified answer from response cache...")
            cached_msg = ChatMessage(
                id=assistant_id,
                conversation_id=conv.id,
                organization_id=user.organization_id,
                user_id=user.id,
                role="assistant",
                content=cached.content,
                source_used=cached.source_used,
                citations=list(cached.citations),
                verification_status=cached.verification_status,
                verification_reasons=list(cached.verification_reasons),
                issue_category=cached.issue_category,
                suggested_priority=cached.suggested_priority,
                needs_clarification=False,
                model_name=f"cache ({cached.model_name})",
                latency_ms=max(1, int((time.perf_counter() - t0) * 1000)),
            )
            return commit_reply(cached_msg)

    turn_saver = CopilotTurnSaver(checkpointer, previous)
    graph = build_copilot_graph(
        db=db,
        retriever=retriever,
        llm=llm,
        tavily=tavily,
        checkpointer=turn_saver,
        progress_cb=progress_cb,
    )
    turn_input = {
            "organization_id": user.organization_id,
            "user_id": user.id,
            "user_role": user.role.value,
            "conversation_id": conv.id,
            "thread_id": thread_id,
            "original_question": safe_question,
            "previous_question": previous_question,
            "workflow_trace": [],
            "prompt_tokens": 0,
            "completion_tokens": 0,
    }
    if history:
        turn_input["conversation_history"] = history
    final_state = graph.invoke(turn_input, config=config)
    latency_ms = int((time.perf_counter() - t0) * 1000)

    answer_text = str(final_state.get("answer") or "")
    source_used = final_state.get("source_used")
    approval_id: str | None = None

    if wants_simulation and source_used in {"private_kb", "insufficient_evidence"} and final_state.get("issue_priority") != "P1":
        diag = run_readonly_diagnostic(
            str(final_state.get("issue_category") or ""), safe_question
        )
        if diag is not None:
            proposal = diag["proposal"]
            answer_text = (
                f"{answer_text}\n\n**Simulated diagnostic (`{diag['tool']}`).** "
                f"This demo scenario illustrates a possible cause. {diag['finding']}"
            )
            approval_row = ActionApproval(
                id=str(uuid4()),
                organization_id=user.organization_id,
                user_id=user.id,
                conversation_id=conv.id,
                action_name=proposal.action_name,
                reason=proposal.reason,
                impact_summary=proposal.impact_summary,
                parameters_json=proposal.parameters,
                payload_hash=compute_approval_hash(proposal.action_name, proposal.parameters),
                status="pending",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
            )
            db.add(approval_row)
            approval_id = approval_row.id

    assistant_msg = ChatMessage(
        id=assistant_id,
        conversation_id=conv.id,
        organization_id=user.organization_id,
        user_id=user.id,
        role="assistant",
        content=answer_text,
        source_used=source_used,
        citations=list(final_state.get("citations") or []),
        verification_status=final_state.get("verification_status"),
        verification_reasons=list(final_state.get("verification_reasons") or []),
        issue_category=final_state.get("issue_category"),
        suggested_priority=final_state.get("issue_priority"),
        needs_clarification=bool(final_state.get("needs_clarification", False)),
        suggested_next_step=final_state.get("suggested_next_step"),
        ticket_draft=final_state.get("ticket_draft"),
        approval_id=approval_id,
        workflow_trace=list(final_state.get("workflow_trace") or []),
        model_name=final_state.get("model_name"),
        prompt_tokens=final_state.get("prompt_tokens") or None,
        completion_tokens=final_state.get("completion_tokens") or None,
        latency_ms=latency_ms,
    )
    assistant_msg = commit_reply(assistant_msg, turn_saver)

    if (
        llm.is_configured
        and not has_private_docs
        and not previous_question
        and previous is None
        and not history
        and not wants_simulation
        and approval_id is None
        and not assistant_msg.ticket_draft
        and source_used == "private_kb"
        and assistant_msg.verification_status == "verified"
    ):
        shared_response_cache.set(
            user.organization_id,
            safe_question,
            kb_fingerprint,
            CachedResponse(
                content=answer_text,
                source_used=str(source_used),
                citations=list(assistant_msg.citations or []),
                verification_status="verified",
                verification_reasons=list(assistant_msg.verification_reasons or []),
                issue_category=assistant_msg.issue_category,
                suggested_priority=assistant_msg.suggested_priority,
                model_name=str(assistant_msg.model_name or llm.model_name),
                expires_at=0.0,
            ),
        )
    return assistant_msg


@router.get("/status", response_model=ChatStatusOut)
async def get_chat_status(
    _current_user: User = Depends(get_current_user),
    llm: LLMProvider = Depends(get_llm_provider),
    tavily: TavilySearchClient = Depends(get_tavily_client),
) -> ChatStatusOut:
    """Report which model, vision, and public web search integrations are configured."""
    providers = get_multimodel_status()
    multimodal_ready = (
        bool(providers["groq"]["vision_model"])
        or providers["gemini"]["status"] == "configured"
        or providers["ollama"]["vision_model"] in providers["ollama"]["available_models"]
        or any(
            m.startswith(providers["ollama"]["vision_model"].split(":")[0])
            for m in providers["ollama"]["available_models"]
        )
    )
    return ChatStatusOut(
        llm_configured=llm.is_configured,
        llm_model=llm.model_name,
        tavily_configured=tavily.is_configured,
        public_web_configured=PublicWebSearchClient(tavily=tavily).is_configured,
        multimodal_ready=multimodal_ready,
        providers=providers,
    )


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    """List the current user's conversations within their organization."""
    rows = (
        db.query(Conversation)
        .filter(
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    return [ConversationOut.model_validate(c) for c in rows]


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    """Create a new support conversation."""
    conv = Conversation(
        organization_id=current_user.organization_id,
        user_id=current_user.id,
        title=payload.title.strip(),
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.delete("/conversations", response_model=MessageResponse)
async def delete_all_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    checkpointer: SQLAlchemyCheckpointSaver = Depends(get_checkpointer),
) -> MessageResponse:
    """Delete all conversations owned by the current user."""
    convs = (
        db.query(Conversation)
        .filter(
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
        )
        .all()
    )
    count = len(convs)
    thread_ids = [_derive_thread_id(current_user, conv) for conv in convs]
    for conv in convs:
        db.delete(conv)
    db.flush()
    for thread_id in thread_ids:
        checkpointer.delete_thread(thread_id, transaction=db)
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="conversation.deleted_all",
        resource_type="conversation",
        resource_id=None,
        details={"deleted_count": count},
        commit=True,
    )
    return MessageResponse(detail=f"Deleted {count} conversation(s)")


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationOut:
    """Rename an owned conversation."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    old_title = conv.title
    conv.title = payload.title.strip()
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="conversation.renamed",
        resource_type="conversation",
        resource_id=conversation_id,
        details={"old_title": old_title, "new_title": conv.title},
        commit=True,
    )
    db.refresh(conv)
    return ConversationOut.model_validate(conv)


@router.get("/conversations/{conversation_id}/export", response_class=PlainTextResponse)
async def export_conversation_markdown(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    """Export an owned conversation transcript as Markdown."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    lines = [
        f"# {conv.title}",
        "",
        f"- **Exported by:** {current_user.full_name} ({current_user.email})",
        f"- **Created:** {conv.created_at.isoformat()}",
        "",
        "---",
        "",
    ]
    for msg in rows:
        speaker = "Employee" if msg.role == "user" else "IT Support Copilot"
        lines.append(f"### {speaker}")
        lines.append("")
        lines.append(msg.content)
        if msg.role == "assistant" and msg.citations:
            lines.append("")
            lines.append("**Sources:**")
            for cit in msg.citations:
                if cit.get("source_type") == "public_web" and cit.get("url"):
                    lines.append(f"- [{cit.get('title', 'Web Source')}]({cit['url']})")
                else:
                    lines.append(
                        f"- {cit.get('title', 'IT Guide')} (v{cit.get('version', 1)}, p.{cit.get('page_number', 1)})"
                    )
        lines.append("")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="chat-{conv.id[:8]}.md"'
        },
    )


@router.get("/conversations/{conversation_id}/documents", response_model=list[DocumentOut])
async def list_conversation_documents(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    """List private files attached to an owned conversation."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    docs = (
        db.query(Document)
        .filter(
            Document.organization_id == current_user.organization_id,
            Document.conversation_id == conv.id,
            Document.status != DocumentStatus.ARCHIVED,
        )
        .order_by(Document.created_at.desc())
        .all()
    )
    return [DocumentOut.model_validate(d) for d in docs]


@router.post(
    "/conversations/{conversation_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_conversation_document(
    conversation_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    """Attach a private document (.pdf, .docx, .txt, .md) scoped exclusively to this conversation."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    raw_bytes = await file.read()
    filename = file.filename or "attachment.txt"
    doc, job, deduplicated = ingest_uploaded_document(
        db=db,
        organization_id=current_user.organization_id,
        uploaded_by=current_user.id,
        title=filename,
        filename=filename,
        content_type=file.content_type,
        raw_bytes=raw_bytes,
        access_scope=AccessScope.ROLE_RESTRICTED,
        allowed_roles=[current_user.role.value],
        conversation_id=conv.id,
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="conversation.document_attached",
        resource_type="document",
        resource_id=doc.id,
        details={"conversation_id": conv.id, "filename": doc.original_filename},
    )
    return DocumentUploadResponse(
        document=DocumentOut.model_validate(doc),
        job=IngestionJobOut.model_validate(job),
        deduplicated=deduplicated,
    )


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    checkpointer: SQLAlchemyCheckpointSaver = Depends(get_checkpointer),
) -> MessageResponse:
    """Delete an owned conversation and its messages."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    title = conv.title
    thread_id = _derive_thread_id(current_user, conv)
    db.delete(conv)
    db.flush()
    checkpointer.delete_thread(thread_id, transaction=db)
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        action="conversation.deleted",
        resource_type="conversation",
        resource_id=conversation_id,
        details={"title": title},
        commit=True,
    )
    return MessageResponse(detail="Conversation deleted")


@router.get("/conversations/{conversation_id}/messages", response_model=list[ChatMessageOut])
async def list_conversation_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatMessageOut]:
    """Return all messages in an owned conversation."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [_serialize_message(m, current_user, db) for m in rows]


@router.post("/conversations/{conversation_id}/messages", response_model=ChatMessageOut)
async def send_chat_message(
    conversation_id: str,
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    retriever: HybridRetriever = Depends(get_hybrid_retriever),
    llm: LLMProvider = Depends(get_llm_provider),
    tavily: TavilySearchClient = Depends(get_tavily_client),
    checkpointer: SQLAlchemyCheckpointSaver = Depends(get_checkpointer),
) -> ChatMessageOut:
    """Execute the LangGraph Agentic RAG workflow and persist the response."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    if isinstance(llm, MultiModelLLMProvider) and payload.model_preference:
        llm = MultiModelLLMProvider(routing_mode=payload.model_preference)
    assistant_msg = _run_copilot_turn(
        db=db,
        conv=conv,
        user=current_user,
        question=payload.message,
        retriever=retriever,
        llm=llm,
        tavily=tavily,
        checkpointer=checkpointer,
        turn_id=payload.turn_id,
    )
    return _serialize_message(assistant_msg, current_user, db)


@router.post("/conversations/{conversation_id}/stream")
async def stream_chat_message(
    conversation_id: str,
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    retriever: HybridRetriever = Depends(get_hybrid_retriever),
    llm: LLMProvider = Depends(get_llm_provider),
    tavily: TavilySearchClient = Depends(get_tavily_client),
    checkpointer: SQLAlchemyCheckpointSaver = Depends(get_checkpointer),
) -> StreamingResponse:
    """Stream safe progress events via SSE and emit the final persisted message."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    if isinstance(llm, MultiModelLLMProvider) and payload.model_preference:
        llm = MultiModelLLMProvider(routing_mode=payload.model_preference)
    event_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()
    request_id = get_request_id()

    def _progress(stage: str, message: str) -> None:
        event_queue.put({"event": "progress", "data": {"stage": stage, "message": message}})

    def _worker() -> None:
        try:
            msg = _run_copilot_turn(
                db=db,
                conv=conv,
                user=current_user,
                question=payload.message,
                retriever=retriever,
                llm=llm,
                tavily=tavily,
                checkpointer=checkpointer,
                turn_id=payload.turn_id,
                progress_cb=_progress,
            )
            serialized = _serialize_message(msg, current_user, db).model_dump(mode="json")
            event_queue.put({"event": "complete", "data": serialized})
        except Exception:
            db.rollback()
            event_queue.put(
                {
                    "event": "error",
                    "data": {
                        "detail": "Unable to complete the support response right now. Please retry.",
                        "request_id": request_id,
                    },
                }
            )
        finally:
            event_queue.put(None)

    threading.Thread(target=_worker, daemon=True).start()

    def _event_stream():
        while True:
            item = event_queue.get()
            if item is None:
                break
            yield f"event: {item['event']}\ndata: {json.dumps(item['data'])}\n\n"

    return StreamingResponse(_event_stream(), media_type="text/event-stream")


_ALLOWED_IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


@router.post("/conversations/{conversation_id}/analyze-image", response_model=ChatMessageOut)
async def analyze_screenshot_message(
    conversation_id: str,
    file: UploadFile = File(...),
    question: str = Form(default=""),
    model_preference: str = Form(default="auto"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    retriever: HybridRetriever = Depends(get_hybrid_retriever),
    llm: LLMProvider = Depends(get_llm_provider),
    tavily: TavilySearchClient = Depends(get_tavily_client),
    checkpointer: SQLAlchemyCheckpointSaver = Depends(get_checkpointer),
) -> ChatMessageOut:
    """Analyze an uploaded IT error screenshot with multimodal vision and run Agentic RAG."""
    conv = _get_owned_conversation(db, conversation_id, current_user)
    filename = (file.filename or "screenshot.png").lower()
    ext = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""
    mime_type = _ALLOWED_IMAGE_MIME.get(ext)
    if not mime_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image type. Upload PNG, JPG, JPEG, or WEBP.",
        )
    max_image_mb = min(10, get_settings().max_upload_size_mb)
    max_image_bytes = max_image_mb * 1024 * 1024
    image_bytes = await file.read(max_image_bytes + 1)
    if not image_bytes or len(image_bytes) > max_image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Image must be non-empty and no larger than {max_image_mb} MB.",
        )

    if isinstance(llm, MultiModelLLMProvider) and model_preference in {"auto", "groq", "gemini", "ollama"}:
        llm = MultiModelLLMProvider(routing_mode=model_preference)

    vision_prompt = (
        "You are an enterprise IT support vision analyzer. "
        "Extract any visible error codes, application names, status messages, hostnames, or UI symptoms "
        "from this screenshot concisely in 3-5 sentences. Do not invent details not visible."
    )
    try:
        vision_res = llm.analyze_image(
            image_bytes=image_bytes,
            mime_type=mime_type,
            prompt=vision_prompt,
        )
        vision_summary = vision_res.text.strip()
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Multimodal vision analysis is temporarily unavailable.",
        ) from exc

    user_q = question.strip() or "Please diagnose this IT error screenshot."
    combined_prompt = (
        f"{user_q}\n\n"
        f"[Screenshot Visual Analysis ({file.filename})]: {vision_summary}"
    )
    assistant_msg = _run_copilot_turn(
        db=db,
        conv=conv,
        user=current_user,
        question=combined_prompt,
        retriever=retriever,
        llm=llm,
        tavily=tavily,
        checkpointer=checkpointer,
    )
    return _serialize_message(assistant_msg, current_user, db)


@router.post("/messages/{message_id}/feedback", response_model=ChatMessageOut)
async def submit_message_feedback(
    message_id: str,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatMessageOut:
    """Record employee thumbs-up/down feedback on an owned assistant message."""
    msg = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.id == message_id,
            ChatMessage.organization_id == current_user.organization_id,
            ChatMessage.user_id == current_user.id,
            ChatMessage.role == "assistant",
        )
        .first()
    )
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    msg.feedback_rating = payload.rating
    msg.feedback_comment = payload.comment
    db.commit()
    db.refresh(msg)
    return _serialize_message(msg, current_user, db)
