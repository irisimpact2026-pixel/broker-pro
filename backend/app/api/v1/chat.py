"""
Endpoint chat IA — orchestrateur des 7 agents BrokerPro.
"""
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from beanie import PydanticObjectId
import asyncio
import json

from app.models.schemas import User, Conversation, Offre, Contrat, Compagnie
from app.core.dependencies import get_current_user
from app.services.agent import detect_intent, get_system_prompt, call_llm

router = APIRouter()


class MessageRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None


async def _build_context(user: User, contrat_id: Optional[str] = None) -> dict:
    ctx = {
        "prenom": user.prenom,
        "nom": user.nom,
        "telephone": user.telephone,
        "kyc_status": user.kyc_status,
        "workflow_step": user.workflow_step,
        "cin_numero": user.cin_numero,
        "role_utilisateur": user.role,
    }

    # Catalogue d'offres
    offres = await Offre.find(Offre.is_active == True).limit(20).to_list()
    offres_lines = []
    for o in offres:
        compagnie = await Compagnie.get(o.compagnie_id)
        c_nom = compagnie.nom if compagnie else "?"
        offres_lines.append(
            f"- [{c_nom}] {o.nom} ({o.type_assurance}) : {o.prime_annuelle_min}–{o.prime_annuelle_max} DT/an | Franchise : {o.franchise} DT | Garanties : {', '.join(o.garanties[:3])}"
        )
    ctx["offres_catalogue"] = "\n".join(offres_lines) or "Aucune offre disponible"

    # Contrats actifs du client
    contrats = await Contrat.find(Contrat.client_id == user.id).to_list()
    if contrats:
        ctx["contrats_client"] = "\n".join(
            [f"- {c.numero_contrat} | {c.type_assurance} | {c.statut} | {c.prime_annuelle} DT | expire {c.date_fin.strftime('%d/%m/%Y')}"
             for c in contrats]
        )
        # Échéances dans 30 jours
        from datetime import timezone, timedelta
        now = datetime.utcnow()
        prochaines = [c for c in contrats if 0 < (c.date_fin - now).days <= 30]
        ctx["echeances"] = "\n".join(
            [f"- {c.numero_contrat} expire le {c.date_fin.strftime('%d/%m/%Y')}" for c in prochaines]
        ) or "Aucune échéance dans les 30 prochains jours"

    # Contrat spécifique
    if contrat_id:
        contrat = await Contrat.get(PydanticObjectId(contrat_id))
        if contrat:
            ctx["contrat_data"] = (
                f"Numéro : {contrat.numero_contrat}\n"
                f"Type : {contrat.type_assurance}\n"
                f"Prime : {contrat.prime_annuelle} DT\n"
                f"Franchise : {contrat.franchise} DT\n"
                f"Statut : {contrat.statut}\n"
                f"Signé client : {contrat.signe_client} | Signé conseiller : {contrat.signe_conseiller}"
            )

    return ctx


@router.post("/message")
async def send_message(
    body: MessageRequest,
    current_user: User = Depends(get_current_user),
):
    # Récupérer ou créer la conversation
    if body.conversation_id:
        conversation = await Conversation.get(PydanticObjectId(body.conversation_id))
        if not conversation or str(conversation.client_id) != str(current_user.id):
            raise HTTPException(status_code=404, detail="Conversation introuvable")
    else:
        conversation = Conversation(client_id=current_user.id)
        await conversation.insert()

    # Détection d'intention et routing
    agent = detect_intent(body.message)

    # Construction du contexte
    contrat_id = str(conversation.contrat_en_cours_id) if conversation.contrat_en_cours_id else None
    context = await _build_context(current_user, contrat_id)
    context["workflow_step"] = current_user.workflow_step

    # Appel LLM
    system_prompt = get_system_prompt(agent, context)
    history = conversation.messages[-10:] if conversation.messages else []

    try:
        response_text = await call_llm(system_prompt, history, body.message)
    except Exception as e:
        response_text = "Je suis momentanément indisponible. Veuillez réessayer dans quelques instants."

    # Sauvegarde des messages
    now = datetime.utcnow()
    conversation.messages.append({"role": "user", "content": body.message, "timestamp": now.isoformat(), "agent": agent})
    conversation.messages.append({"role": "assistant", "content": response_text, "timestamp": now.isoformat(), "agent": agent})
    conversation.updated_at = now
    await conversation.save()

    return {
        "conversation_id": str(conversation.id),
        "agent": agent,
        "response": response_text,
        "timestamp": now.isoformat(),
    }


@router.get("/history/{conversation_id}")
async def get_history(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
):
    conversation = await Conversation.get(PydanticObjectId(conversation_id))
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    if str(conversation.client_id) != str(current_user.id) and current_user.role not in ("admin", "conseiller"):
        raise HTTPException(status_code=403, detail="Accès refusé")
    return {
        "conversation_id": str(conversation.id),
        "messages": conversation.messages,
        "created_at": conversation.created_at.isoformat(),
    }


@router.get("/conversations")
async def list_conversations(current_user: User = Depends(get_current_user)):
    convs = await Conversation.find(Conversation.client_id == current_user.id).to_list()
    return [
        {
            "id": str(c.id),
            "nb_messages": len(c.messages),
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in convs
    ]


@router.get("/stream/{conversation_id}")
async def stream_last_response(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
):
    """SSE — diffuse le dernier message assistant caractère par caractère."""
    conversation = await Conversation.get(PydanticObjectId(conversation_id))
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation introuvable")

    last_assistant = next(
        (m for m in reversed(conversation.messages) if m["role"] == "assistant"),
        None,
    )
    if not last_assistant:
        raise HTTPException(status_code=404, detail="Aucun message assistant")

    async def event_generator():
        text = last_assistant["content"]
        for char in text:
            yield f"data: {json.dumps({'char': char})}\n\n"
            await asyncio.sleep(0.01)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
