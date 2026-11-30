# 🚀 FoodSavo - Quick Start Guide

## ✅ Already Running

Your demo is already set up! Here are the credentials:

### 📝 Demo Account (Ready to Use)
```
Email: demo@foodsavo.com
Password: Demo@123456
```

### 🔗 Access URLs
- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000
- **API Docs:** http://localhost:8000/docs

---

## 🎯 Getting Started in 3 Steps

### Step 1: Go to Login Page
Open browser and go to: **http://localhost:3000/login**

### Step 2: Enter Demo Credentials
```
Email: demo@foodsavo.com
Password: Demo@123456
```

### Step 3: Explore Dashboard
You'll be redirected to: **http://localhost:3000/dashboard**

---

## 📊 Features Available

### 🏠 Dashboard
- **View Stats:** Meals logged, waste reduction, estimated savings
- **Tomorrow's Prep Plan:** Forecasted demand for breakfast, lunch, dinner
- **Weekly Charts:** Food waste trends and lunch demand history
- **Live Data:** Real-time kitchen intelligence

**URL:** http://localhost:3000/dashboard

### 🔮 Predictions
- Make custom meal demand predictions
- View AI confidence scores
- See predicted quantities needed

**URL:** http://localhost:3000/predictions

### 📈 Analytics
- Detailed waste analysis
- Demand trends over time
- Performance metrics

**URL:** http://localhost:3000/analytics

### ⚡ Quick Entry
- Quickly log meals and waste data
- Track daily operations
- Update inventory

**URL:** http://localhost:3000/quick-entry

### 📋 History
- View all logged meals
- See waste records
- Track historical trends

**URL:** http://localhost:3000/history

### 💬 Feedback
- Provide feedback on predictions
- Help improve AI accuracy

**URL:** http://localhost:3000/feedback

---

## 📱 Signup (Create New Account)

If you want to create your own account instead:

1. Go to: **http://localhost:3000**
2. Click **"Get Started Free"** button
3. Fill in the form:
   - Full Name: Your name
   - Restaurant Name: Your kitchen name
   - Business Type: Select from dropdown
   - Email: Your email
   - Password: Min 8 characters
4. Click **"Create Account Free"**
5. You'll get 14-day free trial automatically
6. Access dashboard and start exploring!

---

## 🔧 Backend Status

### API Server
- **Status:** ✅ Running on http://localhost:8000
- **Auto-reload:** ✅ Enabled (changes auto-apply)
- **Port:** 8000

### Database
- **Type:** SQLite
- **Location:** `backend/food_predictor.db`
- **Status:** ✅ Active with demo data

### API Documentation
- **OpenAPI/Swagger:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

---

## 🎨 Frontend Status

### Development Server
- **Status:** ✅ Ready at http://localhost:3000
- **Port:** 3000
- **Font:** Inter (system-wide)
- **Features:** Hot-reload enabled

---

## 🐛 Troubleshooting

### "Cannot connect to backend"
```bash
# Check if backend is running
# Terminal should show: "Uvicorn running on http://0.0.0.0:8000"

# If not, start it manually:
cd backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### "Login fails"
- Make sure you're using exact credentials: `demo@foodsavo.com` / `Demo@123456`
- Check backend is running (see above)
- Clear browser cache and try again

### "Dashboard doesn't load"
```bash
# Clear frontend cache and restart
cd frontend
npm cache clean --force
npm start
```

### "No data showing"
- Demo account has sample data pre-populated
- If empty, check that backend is connected
- See "API Docs" at http://localhost:8000/docs

---

## 📂 Project Structure

```
food-demand-predictor/
├── backend/
│   ├── app/
│   │   ├── routers/        # API endpoints
│   │   ├── models/         # Database models
│   │   ├── schemas/        # Request/response schemas
│   │   └── ml/            # ML models
│   ├── requirements.txt     # Python dependencies
│   ├── create_demo_account.py  # Demo setup
│   └── food_predictor.db   # SQLite database
├── frontend/
│   ├── src/
│   │   ├── pages/          # React pages
│   │   ├── components/     # Reusable components
│   │   └── api/           # API client
│   ├── package.json        # npm dependencies
│   └── public/            # Static assets
└── DEMO_CREDENTIALS.md     # Full setup guide
```

---

## 🔑 API Endpoints (Reference)

### Authentication
- `POST /auth/signup` - Create new account
- `POST /auth/login` - Login and get token
- `GET /auth/me` - Get current user
- `POST /auth/logout` - Logout

### Dashboard
- `GET /dashboard/stats` - Get dashboard statistics
- `GET /dashboard/meal-history` - Get meal history
- `GET /dashboard/upcoming-predictions` - Tomorrow's predictions
- `GET /dashboard/accuracy` - Forecast accuracy

### Predictions
- `POST /predictions/` - Make new prediction
- `GET /predictions/` - Get all predictions
- `GET /predictions/{id}` - Get specific prediction

### Analytics
- `GET /analytics/waste` - Waste analysis
- `GET /analytics/trends` - Demand trends

---

## 💡 Tips

✅ **For Testing:** Use demo account  
✅ **For Development:** Create new accounts via signup  
✅ **For API Testing:** Use Swagger at http://localhost:8000/docs  
✅ **For Debugging:** Check browser console (F12) and backend logs  

---

## 📞 Support

If you encounter issues:

1. Check backend logs (terminal running Uvicorn)
2. Check frontend console (browser F12 → Console)
3. Check database: `backend/food_predictor.db`
4. Try clearing cache and restarting both servers

---

## 🎯 What's Next?

1. ✅ Login with demo account
2. 📊 Explore dashboard and data
3. 🔮 Make predictions
4. 📈 Check analytics
5. ⚡ Try quick entry
6. 💬 Provide feedback

**Enjoy FoodSavo! 🍽️**
