# FoodFlowAI Setup & Deployment Guide
## Complete Instructions for Local Development and Production

---

## Table of Contents
1. [Local Development Setup](#local-development-setup)
2. [Database Configuration](#database-configuration)
3. [Backend Setup](#backend-setup)
4. [Frontend Setup](#frontend-setup)
5. [Testing the System](#testing-the-system)
6. [Production Deployment](#production-deployment)
7. [Troubleshooting](#troubleshooting)

---

## Local Development Setup

### System Requirements
- **OS**: Windows, macOS, or Linux
- **Python**: 3.10 or higher
- **Node.js**: 18 or higher  
- **PostgreSQL**: 12 or higher
- **RAM**: Minimum 4GB
- **Disk**: Minimum 2GB free

### Step 1: Clone and Navigate

```bash
cd food-demand-predictor
```

### Step 2: Create Python Virtual Environment

**Windows (PowerShell)**:
```bash
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS/Linux**:
```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Python Dependencies

```bash
cd backend
pip install -r requirements.txt
```

This installs:
- FastAPI, Uvicorn
- SQLAlchemy, pg8000
- XGBoost, scikit-learn, pandas
- PyJWT, bcrypt
- Pydantic, email-validator

---

## Database Configuration

### Step 1: Install PostgreSQL

**Windows**:
- Download: https://www.postgresql.org/download/windows/
- Install with default settings
- Note the password for user `postgres`

**macOS**:
```bash
brew install postgresql@15
brew services start postgresql@15
```

**Linux (Ubuntu/Debian)**:
```bash
sudo apt-get install postgresql postgresql-contrib
sudo systemctl start postgresql
```

### Step 2: Create Database

**Using psql**:
```bash
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE food_predictor;

# Verify
\l

# Exit
\q
```

**Using pgAdmin** (GUI):
1. Open pgAdmin 4
2. Right-click Databases → Create → Database
3. Name: `food_predictor`
4. Click Save

### Step 3: Configure Connection

**Create `.env` file in `backend/` directory**:

```bash
cd backend
cp .env.example .env
```

**Edit `.env`**:
```env
# Database - REQUIRED
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/food_predictor

# JWT Secret - REQUIRED for production
JWT_SECRET=your-super-secret-key-change-in-production-min-32-chars

# Application Settings
APP_NAME=FoodFlowAI
ENVIRONMENT=development
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# ML Model
MODEL_PATH=ml_model.pkl

# Trial Settings
TRIAL_DAYS=14
```

Replace `YOUR_PASSWORD` with your PostgreSQL password.

---

## Backend Setup

### Step 1: Start Backend Server

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```

**Expected Output**:
```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete
```

### Step 2: Verify Backend

Open browser or use curl:

```bash
curl http://localhost:8000/
# Response: {"message":"FoodFlowAI API","version":"2.0.0","docs":"/docs"}

curl http://localhost:8000/health
# Response: {"status":"ok","environment":"development","app":"FoodFlowAI"}
```

### Step 3: Access API Documentation

Open browser:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

You can test all APIs directly from the browser!

---

## Frontend Setup

### Step 1: Install Node Dependencies

```bash
cd frontend
npm install
```

### Step 2: Create `.env.local` (Optional)

```bash
cp .env.example .env.local
```

Default API URL is `http://localhost:8000` but you can override:
```
REACT_APP_API_URL=http://localhost:8000
```

### Step 3: Start Frontend Development Server

```bash
npm start
```

**Expected Output**:
```
Compiled successfully!

You can now view the app in your browser.

  Local:            http://localhost:3000
```

### Step 4: Open Application

Navigate to: http://localhost:3000

---

## Testing the System

### Test 1: Signup Flow

1. Go to http://localhost:3000/signup
2. Fill in:
   - Email: `test@example.com`
   - Password: `SecurePass123`
   - Name: `Test User`
   - Business: `Test Kitchen`
   - Type: `restaurant`
3. Click Signup
4. Should redirect to dashboard

### Test 2: API Signup via Curl

```bash
curl -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "SecurePass123",
    "full_name": "John Doe",
    "business_name": "My Hotel",
    "business_type": "hotel"
  }'
```

**Expected Response**:
```json
{
  "user_id": 1,
  "email": "user@example.com",
  "full_name": "John Doe",
  "organization_id": 1,
  "access_token": "eyJ0eXAiOiJKV1QiLCJhbGc...",
  "token_type": "bearer"
}
```

### Test 3: Create Location

```bash
TOKEN="your_access_token_from_signup"

curl -X POST http://localhost:8000/organizations/1/locations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Main Kitchen",
    "address": "123 Main St",
    "avg_daily_meals": 500,
    "meal_periods": "breakfast,lunch,dinner"
  }'
```

### Test 4: Generate Prediction

```bash
TOKEN="your_access_token"

curl -X POST http://localhost:8000/predictions/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "location_id": 1,
    "date": "2026-10-09",
    "meal_type": "lunch",
    "weather": "clear"
  }'
```

### Test 5: Quick Entry

```bash
TOKEN="your_access_token"

curl -X POST http://localhost:8000/quick-entry/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "location_id": 1,
    "meal": "lunch",
    "expected_customers": 450,
    "actual_customers": 460,
    "special_event": "none",
    "weather": "clear"
  }'
```

---

## Production Deployment

### Option 1: Deploy to Heroku

#### Prerequisites
- Heroku account
- Heroku CLI installed

#### Steps

**1. Create Heroku App**:
```bash
heroku login
heroku create your-app-name
```

**2. Set Environment Variables**:
```bash
heroku config:set JWT_SECRET="your-secure-secret-key-min-32-chars"
heroku config:set ENVIRONMENT=production
heroku config:set DATABASE_URL="postgresql://..."
```

**3. Create Procfile** (`backend/Procfile`):
```
web: gunicorn app.main:app
```

**4. Deploy Backend**:
```bash
cd backend
pip install gunicorn
git push heroku main
```

**5. Deploy Frontend** (to Vercel):
```bash
cd frontend
npm install -g vercel
vercel --prod
```

During deployment, set:
- `REACT_APP_API_URL` = Your Heroku backend URL

### Option 2: Deploy to AWS

#### Using Elastic Beanstalk (Backend)

```bash
pip install awseb-cli

cd backend

# Initialize
eb init -p python-3.10 --region us-east-1

# Create environment
eb create foodflowai-env

# Deploy
eb deploy

# Set environment variables
eb setenv JWT_SECRET="your-secret" ENVIRONMENT=production
```

#### Using S3 + CloudFront (Frontend)

```bash
cd frontend

# Build
npm run build

# Upload to S3
aws s3 sync build/ s3://your-bucket-name --delete

# Invalidate CloudFront cache
aws cloudfront create-invalidation --distribution-id ID --paths "/*"
```

### Option 3: Docker Deployment

**Create Dockerfile (Backend)**:

```dockerfile
FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Create docker-compose.yml**:

```yaml
version: '3.8'
services:
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: food_predictor
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://postgres:password@db:5432/food_predictor
      JWT_SECRET: your-secret-key
      ENVIRONMENT: production
    depends_on:
      - db

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      REACT_APP_API_URL: http://localhost:8000

volumes:
  postgres_data:
```

**Run**:
```bash
docker-compose up
```

---

## Production Checklist

Before launching to production:

### Security
- [ ] Change JWT_SECRET to strong random string (32+ chars)
- [ ] Set ENVIRONMENT=production
- [ ] Enable HTTPS
- [ ] Configure proper CORS origins
- [ ] Set secure database password
- [ ] Enable database encryption
- [ ] Review security headers

### Database
- [ ] Use managed PostgreSQL (AWS RDS, Heroku Postgres, etc.)
- [ ] Enable automated backups
- [ ] Set up point-in-time recovery
- [ ] Configure proper indexes
- [ ] Monitor database size

### Monitoring
- [ ] Set up error tracking (Sentry, Rollbar)
- [ ] Configure uptime monitoring
- [ ] Set up performance monitoring
- [ ] Enable audit logging

### Performance
- [ ] Enable caching (Redis)
- [ ] Configure CDN for frontend
- [ ] Optimize database queries
- [ ] Set up load balancing
- [ ] Enable gzip compression

### Data & Compliance
- [ ] Implement data deletion
- [ ] Create privacy policy
- [ ] Create terms of service
- [ ] Set up GDPR compliance
- [ ] Document data retention

---

## Troubleshooting

### Backend Issues

**Issue**: `ModuleNotFoundError: No module named 'fastapi'`
```bash
# Solution: Install requirements
pip install -r requirements.txt
```

**Issue**: `psycopg2.OperationalError: could not connect to server`
```bash
# Solution: Check PostgreSQL is running and connection string is correct
# Windows: Check Services → PostgreSQL
# macOS: brew services list
# Linux: sudo systemctl status postgresql
```

**Issue**: `AttributeError: 'NoneType' object has no attribute 'predict'`
```bash
# Solution: ML model needs training data
# Uncomment in seed_and_train.py and run:
python seed_and_train.py
```

### Frontend Issues

**Issue**: `Failed to fetch from http://localhost:8000`
```bash
# Solution 1: Make sure backend is running
# Solution 2: Check CORS in backend config
# Solution 3: Verify API_URL in frontend .env
```

**Issue**: `npm ERR! ERR! 404`
```bash
# Solution: Update npm and clear cache
npm install -g npm@latest
npm cache clean --force
npm install
```

### Database Issues

**Issue**: `FATAL: remaining connection slots are reserved for non-replication superuser connections`
```bash
# Solution: Close other connections or restart PostgreSQL
# Linux: sudo systemctl restart postgresql
```

**Issue**: `relation "organizations" does not exist`
```bash
# Solution: Tables not created. Restart backend:
uvicorn app.main:app --reload
# Or manually create:
# python -c "from app.database import Base, engine; Base.metadata.create_all(bind=engine)"
```

---

## Performance Optimization

### Database Optimization

```sql
-- Create indexes
CREATE INDEX idx_meal_logs_org_id ON meal_logs(organization_id);
CREATE INDEX idx_meal_logs_created_at ON meal_logs(created_at);
CREATE INDEX idx_predictions_org_id ON predictions(organization_id);

-- Analyze query performance
EXPLAIN ANALYZE SELECT * FROM meal_logs WHERE organization_id = 1;
```

### API Optimization

Add caching to frequently accessed endpoints:

```python
from functools import lru_cache

@lru_cache(maxsize=100)
def get_plans():
    # Cache subscription plans
    pass
```

### Frontend Optimization

```bash
# Build optimized bundle
npm run build

# Analyze bundle size
npm run build -- --analyze
```

---

## Monitoring in Production

### Heroku Logs
```bash
heroku logs --tail
```

### AWS CloudWatch
```bash
aws logs tail /aws/elasticbeanstalk/foodflowai/var/log/eb-activity.log --follow
```

### Health Check
```bash
curl https://your-production-url.com/health
```

---

## Disaster Recovery

### Database Backup

**Heroku**:
```bash
heroku pg:backups:capture
heroku pg:backups:download
```

**AWS RDS**:
```bash
aws rds create-db-snapshot \
  --db-instance-identifier foodflowai-db \
  --db-snapshot-identifier foodflowai-backup-$(date +%Y%m%d)
```

### Restore from Backup

**PostgreSQL**:
```bash
pg_restore --clean --no-acl --if-exists -h localhost -U postgres -d food_predictor backup.dump
```

---

## Scaling Recommendations

### Small (< 100 customers)
- Single backend server
- Shared PostgreSQL
- No caching needed
- Simple monitoring

### Medium (100-1000 customers)
- Load-balanced backends (2-3 instances)
- Dedicated PostgreSQL RDS
- Redis caching for subscriptions
- Application performance monitoring

### Large (1000+ customers)
- Auto-scaling backend (5-10+ instances)
- Database replication
- Read replicas for analytics
- CDN for frontend
- Message queues for async jobs

---

## Getting Help

- **API Docs**: http://localhost:8000/docs
- **GitHub Issues**: Report bugs here
- **Email**: support@foodflowai.com
- **Status Page**: https://status.foodflowai.com

---

**Setup Complete!** 🎉

Your FoodFlowAI platform is now ready for development or deployment.

Start with the [API Documentation](./API_DOCUMENTATION.md) to begin building!
