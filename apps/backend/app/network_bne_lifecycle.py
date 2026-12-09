"""Protect internal withdrawal against confirmed or potentially active BNE offers."""
from sqlalchemy import select
from fastapi import HTTPException
from .network_models import NetworkBnePublication

def ensure_bne_retired(db, req):
    row = db.scalar(select(NetworkBnePublication).where(
        NetworkBnePublication.org_id == req.org_id,
        NetworkBnePublication.requirement_id == req.id))
    if row and row.state not in {"draft","rejected","deactivated","cancelled"}:
        raise HTTPException(409,"Primero retira la oferta BNE o concilia su estado en el Centro BNE.")
    return row
