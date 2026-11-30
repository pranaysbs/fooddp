# FoodSavo Demo Credentials

## 🚀 Quick Start

### Backend Setup
```bash
cd backend
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt

# Create database
python seed_and_train.py

# Start backend server
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend Setup
```bash
cd frontend
npm install
npm start
```

## 📝 Demo Account Credentials

### Option 1: Create New Account (14-day free trial)
1. Go to http://localhost:3000
2. Click **"Get Started Free"** or **"Create Account"**
3. Fill in signup form:
   - **Full Name:** Your Name
   - **Restaurant Name:** Demo Kitchen
   - **Business Type:** Full-Service Restaurant
   - **Email:** your-email@example.com
   - **Password:** Password123!
4. You'll be redirected to onboarding
5. After onboarding, access the dashboard

### Option 2: Use Pre-Seeded Demo Account
```
Email: demo@foodsavo.com
Password: Demo@123456
```

To create this account in the database, run:
```bash
python -c "
from app.database import engine, get_db
from app.models.db_models import Base, User, Organization, Subscription, SubscriptionPlan, UserRole, SubscriptionStatus
from app.auth import hash_password
from datetime import datetime, timedelta
from sqlalchemy.orm import Session

Base.metadata.create_all(bind=engine)

db = next(get_db())

# Check if demo account exists
existing = db.query(User).filter(User.email == 'demo@foodsavo.com').first()
if not existing:
    # Create org
    org = Organization(
        name='Demo Kitchen',
        business_type='restaurant',
        email='demo@foodsavo.com',
    )
    db.add(org)
    db.flush()
    
    # Create user
    user = User(
        organization_id=org.id,
        email='demo@foodsavo.com',
        password_hash=hash_password('Demo@123456'),
        full_name='Demo User',
        role=UserRole.OWNER,
        is_active=True,
    )
    db.add(user)
    db.flush()
    
    # Create plan
    plan = SubscriptionPlan(
        name='Starter',
        description='Starter plan',
        monthly_price=14900,
        annual_price=159900,
        max_locations=1,
        max_users=5,
        features='{\"demand_prediction\": true}'
    )
    db.add(plan)
    db.flush()
    
    # Create subscription
    sub = Subscription(
        organization_id=org.id,
        plan_id=plan.id,
        status=SubscriptionStatus.TRIAL,
        trial_end_date=datetime.utcnow() + timedelta(days=14),
    )
    db.add(sub)
    db.commit()
    print('✅ Demo account created!')
    print('Email: demo@foodsavo.com')
    print('Password: Demo@123456')
else:
    print('✓ Demo account already exists')
"
```

## 🔗 Feature Links After Login

Once signed in, access:

- **Dashboard:** http://localhost:3000/dashboard
  - View stats: meals logged, waste reduction, savings
  - See tomorrow's prep plan
  - Weekly waste chart
  - Demand trend chart

- **Predictions:** http://localhost:3000/predictions
  - Make custom demand predictions
  - View prediction confidence scores

- **Analytics:** http://localhost:3000/analytics
  - Detailed waste analysis
  - Demand trends over time

- **Quick Entry:** http://localhost:3000/quick-entry
  - Quickly log meals and waste data

- **History:** http://localhost:3000/history
  - View all logged data

- **Feedback:** http://localhost:3000/feedback
  - Provide feedback on predictions

## 🐛 Troubleshooting

### Backend not running?
```bash
# Check if port 8000 is in use
netstat -ano | findstr :8000

# Kill process if needed
taskkill /PID <PID> /F

# Restart backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### CORS errors?
- Make sure backend is running on http://localhost:8000
- Check `app/middleware.py` for CORS configuration

### Database errors?
```bash
# Reset database
rm backend/food_predictor.db
python seed_and_train.py
```

### Frontend not loading?
```bash
# Clear npm cache
npm cache clean --force
npm install
npm start
```

## 📊 What You Can Do

1. **Sign up** with new account (auto creates 14-day trial)
2. **Log in** with demo credentials
3. **View dashboard** with sample data
4. **Make predictions** for different meal types
5. **Track waste** and see analytics
6. **Check demand trends** over time

## 🎯 Next Steps

After login, you'll have access to:
- Real-time demand predictions
- Waste tracking and optimization
- Multi-location support (on higher plans)
- AI-powered recommendations
- Analytics and reporting

---

Need help? Check `backend/requirements.txt` and `frontend/package.json` for all dependencies.
