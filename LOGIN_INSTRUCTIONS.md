# 🎯 FoodSavo - Login & Access Guide

## 🔐 Demo Credentials (Ready Now)

### Email
```
demo@foodsavo.com
```

### Password
```
Demo@123456
```

---

## 🚀 Access Your Dashboard

### Option 1: Direct Login
1. Go to http://localhost:3000/login
2. Enter email and password above
3. Click "Sign In"

### Option 2: Via Home Page
1. Go to http://localhost:3000
2. Click "Get Started Free" in top right
3. Already have account? Click "Sign In"
4. Use demo credentials

---

## ✅ What Happens After Login

### You'll See:
✓ **Kitchen Intelligence Dashboard**
✓ **Tomorrow's Preparation Guide** with demand forecasts
✓ **Weekly Waste Charts** showing trends
✓ **Demand Trend Charts** for the last 14 days
✓ **Stat Cards** showing meals, waste, savings
✓ **Navigation Menu** to explore all features

### Available Features:
- 📊 **Dashboard** - View stats and prep plans
- 🔮 **Predictions** - Make custom demand predictions
- 📈 **Analytics** - Detailed analysis and trends
- ⚡ **Quick Entry** - Log meals and waste
- 📋 **History** - View all logged data
- 💬 **Feedback** - Help improve predictions

---

## 🔗 Direct Links

After logging in, access directly:

| Feature | URL |
|---------|-----|
| Dashboard | http://localhost:3000/dashboard |
| Predictions | http://localhost:3000/predictions |
| Analytics | http://localhost:3000/analytics |
| Quick Entry | http://localhost:3000/quick-entry |
| History | http://localhost:3000/history |
| Feedback | http://localhost:3000/feedback |

---

## 🧪 Create Your Own Account

Don't want to use demo? Create new one:

1. Go to http://localhost:3000
2. Click **"Get Started Free"**
3. Fill in:
   - Full Name
   - Restaurant Name
   - Business Type
   - Email
   - Password (8+ chars)
4. Click **"Create Account Free"**
5. Get 14-day free trial automatically!

---

## 🛠️ Backend Status

**Backend API:** ✅ Running on http://localhost:8000

If not working:
```bash
cd backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## ❌ Login Issues?

### Issue: "Invalid email or password"
- **Solution:** Make sure you're using exact credentials
  - Email: `demo@foodsavo.com`
  - Password: `Demo@123456`

### Issue: "Cannot connect to backend"
- **Solution:** Check backend is running on port 8000
  - Go to http://localhost:8000/docs
  - Should show API documentation

### Issue: "Page not found"
- **Solution:** Make sure frontend is running
  ```bash
  cd frontend
  npm start
  ```

---

## 📊 Demo Dashboard Includes:

✓ **480** meals predicted  
✓ **91%** forecast accuracy  
✓ **18 lbs** waste reduced  
✓ **$1,840** projected margin today  

Sample data for:
- 🥞 Breakfast predictions
- 🌞 Lunch forecasts
- 🌙 Dinner estimates

---

## 🎯 Next Steps

1. ✅ Login with `demo@foodsavo.com`
2. 📊 Explore the Dashboard
3. 🔮 Try making a Prediction
4. 📈 Check Analytics
5. 💾 Use Quick Entry to log data

---

**Need help?** Check console (F12) for any errors or see backend logs.

**Ready?** → **http://localhost:3000/login**
