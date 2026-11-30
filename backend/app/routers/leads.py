from app.access import platform_admin
"""
Lead management for sales pipeline.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from app.database import get_db
from app.models.db_models import Lead, User, UserRole, LeadStatus, AuditLog
from app.middleware import CurrentUser, RoleRequired
from pydantic import BaseModel, EmailStr
from typing import Optional, List

router = APIRouter(prefix="/leads", tags=["leads"])


class LeadCreate(BaseModel):
    """Create lead request."""
    name: str
    email: EmailStr
    phone: Optional[str] = None
    business_name: str
    business_type: Optional[str] = None
    location_count: Optional[int] = None
    avg_daily_meals: Optional[int] = None
    source: Optional[str] = "website"


class LeadOut(BaseModel):
    """Lead response."""
    id: int
    name: str
    email: str
    phone: Optional[str]
    business_name: str
    business_type: Optional[str]
    location_count: Optional[int]
    avg_daily_meals: Optional[int]
    status: str
    source: Optional[str]
    notes: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class LeadUpdate(BaseModel):
    """Update lead request."""
    status: Optional[str] = None
    notes: Optional[str] = None


@router.post("/", response_model=LeadOut)
def create_lead(
    req: LeadCreate,
    db: Session = Depends(get_db)
):
    """Create a new lead (public endpoint)."""
    lead = Lead(
        name=req.name,
        email=req.email,
        phone=req.phone,
        business_name=req.business_name,
        business_type=req.business_type,
        location_count=req.location_count,
        avg_daily_meals=req.avg_daily_meals,
        source=req.source,
        status=LeadStatus.NEW,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    
    # TODO: Send notification email to admin
    
    return lead


@router.get("/", response_model=List[LeadOut])
def list_leads(
    status: Optional[str] = None,
    current_user: User = Depends(platform_admin),
    db: Session = Depends(get_db)
):
    """List all leads (admin only)."""
    query = db.query(Lead)
    
    if status:
        query = query.filter(Lead.status == status)
    
    return query.order_by(Lead.created_at.desc()).all()


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(
    lead_id: int,
    current_user: User = Depends(platform_admin),
    db: Session = Depends(get_db)
):
    """Get a specific lead."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    return lead


@router.put("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: int,
    req: LeadUpdate,
    current_user: User = Depends(platform_admin),
    db: Session = Depends(get_db)
):
    """Update lead status and notes."""
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    
    if req.status:
        try:
            lead.status = LeadStatus(req.status)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid status")
    
    if req.notes:
        lead.notes = req.notes
    
    lead.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(lead)
    
    return lead


@router.get("/stats/summary")
def get_lead_stats(
    current_user: User = Depends(platform_admin),
    db: Session = Depends(get_db)
):
    """Get lead conversion stats."""
    total = db.query(Lead).count()
    new = db.query(Lead).filter(Lead.status == LeadStatus.NEW).count()
    contacted = db.query(Lead).filter(Lead.status == LeadStatus.CONTACTED).count()
    demo_scheduled = db.query(Lead).filter(Lead.status == LeadStatus.DEMO_SCHEDULED).count()
    pilot = db.query(Lead).filter(Lead.status == LeadStatus.PILOT).count()
    trial = db.query(Lead).filter(Lead.status == LeadStatus.TRIAL).count()
    converted = db.query(Lead).filter(Lead.status == LeadStatus.CONVERTED).count()
    lost = db.query(Lead).filter(Lead.status == LeadStatus.LOST).count()
    
    conversion_rate = (converted / total * 100) if total > 0 else 0
    
    return {
        "total_leads": total,
        "new": new,
        "contacted": contacted,
        "demo_scheduled": demo_scheduled,
        "pilot": pilot,
        "trial": trial,
        "converted": converted,
        "lost": lost,
        "conversion_rate": round(conversion_rate, 1),
    }
